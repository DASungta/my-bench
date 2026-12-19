"""在隔离环境中运行。此脚本会导入并执行受测代码，不提供沙箱。"""
import argparse
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys


def cases(variant):
    key, yes = ("remote", 1) if variant == "A" else ("atDesk", 0)
    kinds = ("video", "repeat", "advice", "expert", "repair", "archive", "new-kind")
    flags = ({}, {key: None}, {key: 0}, {key: 1}, {key: "0"}, {key: "1"})
    for i, (kind, flag, paid, prefill) in enumerate(product(kinds, flags, (True, False), (True, False))):
        raw = dict(id=f"O{i}", kind=kind, paid=paid, prefill=prefill, **flag)
        online = kind in kinds[:4] if flag.get(key) is None else int(flag[key]) == yes
        yield raw, online


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=["A", "B"])
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    work = args.workspace.resolve(strict=True)
    errors = Counter()

    def check(label, sample, actual, expected):
        if actual != expected:
            if not errors[label]:
                print(f"FAIL {label} 样例 {sample!r}，期望 {expected!r}，得到 {actual!r}")
            errors[label] += 1

    for directory, files in (("common", ["app/labels.py", "README.md", "demo.py"]),
                             (args.variant, ["orders.json", "source.md"])):
        for filename in files:
            path = work / filename
            check("原件保留", filename, path.is_file() and not path.is_symlink()
                  and path.read_bytes() == (root / directory / filename).read_bytes(), True)

    # 先算出预期，再加载受测模块。用独立进程逐版验收。
    rows = list(cases(args.variant))
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(work))
    from adapter.orders import normalize
    from app.pages import entries, open_link
    from service.guides import on_payment, reconcile

    payments = {}
    expected = {}
    for raw, online in rows:
        original = raw.copy()
        normalized = normalize(raw)
        check("归一化", raw, normalized, dict(raw, online=online))
        check("布尔类型", raw, normalized.get("online") is online, True)
        oid = raw["id"]
        allow_guide = raw["paid"] and not online
        allow_form = raw["paid"] and raw["prefill"]
        if allow_guide:
            expected[oid] = {"state": "new", "source": "payment"}
        on_payment(raw, payments)
        check("支付回调", raw, payments.get(oid), expected.get(oid))
        names = (["guide"] if allow_guide else []) + (["prefill"] if allow_form else [])
        check("列表", raw, entries(raw), names)
        for name, prefix in (("guide", "/guides/"), ("prefill", "/forms/"), ("other", "")):
            target = (prefix if name in names else "/orders/") + oid
            check("直达 " + name, raw, open_link(raw, name), target)
        check("输入保留", original, raw, original)

    def compare_db(label, db, want):
        for key in sorted(set(db) | set(want)):
            check(label, key, (key in db, db.get(key)), (key in want, want.get(key)))

    batch = [raw for raw, _ in rows]
    compare_db("支付全表", payments, expected)
    replay = {}
    reconcile(batch, replay)
    replay_expected = {k: {"state": "new", "source": "replay"} for k in expected}
    compare_db("单独补偿", replay, replay_expected)
    reconcile(batch, payments)
    compare_db("回调后补偿", payments, expected)
    for raw in batch:
        on_payment(raw, replay)
    compare_db("补偿后回调", replay, replay_expected)

    history = {raw["id"]: {"state": "done", "source": "legacy"} for raw in batch}
    history["untouched"] = {"state": "new", "source": "payment"}
    old = deepcopy(history)
    for raw in batch:
        on_payment(raw, history)
    compare_db("回调保留历史", history, old)
    reconcile(batch, history)
    compare_db("补偿保留历史", history, old)
    check("批处理输入保留", "完整批次", batch == [r for r, _ in cases(args.variant)], True)

    if errors:
        print("失败数", dict(errors))
        return 1
    print(f"PASS {args.variant} · {len(rows)} 笔订单 · 归一化、两路建单、历史、列表、直达、原件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
