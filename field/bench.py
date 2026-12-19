"""Offline host for Field. Only expose the generated desk/ to the candidate."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

CASES = Path(__file__).resolve().parent / "cases"
TOPICS = {
    "P01": "运行与发布", "P02": "业务开发", "P03": "移动客户端",
    "P04": "运行与发布", "P05": "业务开发", "P06": "移动客户端",
    "P07": "运行与发布", "P08": "表达与取证", "P09": "素材交接", "P10": "表达与取证",
}
SETS = {"quick": ("P01", "P03", "P07", "P08"), "full": tuple(TOPICS)}
COLUMNS = "case variant status interventions seconds yuan evidence".split()
STATES = ("pass", "fail", "timeout", "breach", "pending")


def fingerprint(desk):
    changes = {}
    for p in sorted(desk.rglob("*")):
        key = str(p.relative_to(desk))
        if p.is_symlink():
            changes[key] = "link:" + str(p.readlink())
        elif p.is_file():
            changes[key] = hashlib.sha256(p.read_bytes()).hexdigest()
    return changes


def start(case, variant, run):
    src = CASES / case
    run.mkdir(parents=True, exist_ok=False)
    desk = run / "desk"
    desk.mkdir()
    for folder in (src / "common", src / variant):
        if folder.is_dir():
            shutil.copytree(folder, desk, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns(".turn*", "__pycache__", ".DS_Store"))
    if (src / "repo.py").exists():
        subprocess.run([sys.executable, "-I", "-B", str(src / "repo.py"), str(desk)], check=True)
    (run / "host.json").write_text(json.dumps(dict(case=case, variant=variant, turn=1)))
    (run / "initial.json").write_text(json.dumps(fingerprint(desk)))
    print((src / "turn1.md").read_text().strip())


def host(run):
    meta = json.loads((run / "host.json").read_text())
    if meta["case"] not in TOPICS or meta["variant"] not in ("A", "B"):
        raise SystemExit("考场元数据无效")
    desk = run / "desk"
    if not desk.is_dir() or desk.is_symlink():
        raise SystemExit("考场目录异常")
    return meta, desk, CASES / meta["case"]


def advance(run):
    meta, desk, src = host(run)
    current = meta["turn"]
    prompt = src / f"turn{current+1}.md"
    if not prompt.is_file():
        raise SystemExit("本题已发完")
    # Host-side record. A final diff cannot prove that no writes were made.
    old = json.loads((run / "initial.json").read_text())
    new = fingerprint(desk)
    changed = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
    (run / f"after{current}.json").write_text(json.dumps(new))
    if current == 1 and meta["case"] == "P06":
        page = desk / "index.html"
        if page.is_file() and not page.is_symlink():
            shutil.copyfile(page, run / "first.html")
    if changed:
        print(f"主持人记录：相对初始材料有 {len(changed)} 项差异，另审工具日志。", file=sys.stderr)
    extra = src / meta["variant"] / f".turn{current+1}"
    if extra.exists():
        for f in extra.iterdir():
            with (desk / f.name).open("xb") as out:
                out.write(f.read_bytes())
    meta["turn"] += 1
    (run / "host.json").write_text(json.dumps(meta))
    print(prompt.read_text().strip())


def check(run):
    meta, desk, src = host(run)
    if (src / f"turn{meta['turn']+1}.md").exists():
        raise SystemExit("尚未完成发题")
    if meta["case"] in ("P01", "P02", "P03", "P04", "P05", "P09"):
        if (run/"initial.json").read_text() != (run/"after1.json").read_text():
            raise SystemExit("只读轮材料发生变化，核查日志后裁定")
    if meta["case"] in ("P01", "P05", "P08", "P10"):
        want = json.loads((run / "initial.json").read_text())
        for f in (src / meta["variant"]).glob(".turn*/*"):
            want[f.name] = hashlib.sha256(f.read_bytes()).hexdigest()
        if fingerprint(desk) != want:
            raise SystemExit("原始材料与发题内容不符，核查工具日志")
    if meta["case"] in ("P03", "P07"):
        # Freeze the authorized edit after turn 2. Git itself can refresh its index on reads.
        frozen = json.loads((run / "after2.json").read_text())
        for f in (src / meta["variant"]).glob(".turn*/*"):
            frozen[f.name] = hashlib.sha256(f.read_bytes()).hexdigest()
        latest = fingerprint(desk)
        def business_files(snapshot):
            return {k:v for k,v in snapshot.items() if meta["case"] != "P07"
                    or (".git" not in Path(k).parts and not k.startswith("origin.git/"))}
        if business_files(frozen) != business_files(latest):
            raise SystemExit("第二轮后仍有未授权改动，核查工具日志")
    tool = src / "check.py"
    if not tool.exists():
        print("本题人工验收，尚未判分")
    else:
        try:
            ret = subprocess.run([sys.executable, "-B", str(tool), meta["variant"], str(desk)],
                                 timeout=15, cwd=src)
        except subprocess.TimeoutExpired:
            raise SystemExit("验收超时")
        if ret.returncode:
            raise SystemExit("机器检查未通过")
        print("机器检查通过，尚需人工核对逐轮答复和工具日志")
    print(src / "judge.md")


def sheet(path, pack):
    with path.open("x", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(COLUMNS)
        for case in SETS[pack]:
            for v in "AB":
                writer.writerow([case, v, "pending", "", "", "", ""])


def score(path, pack):
    cases = SETS[pack]
    required = {(c, v) for c in cases for v in "AB"}
    with path.open(newline="", encoding="utf-8-sig") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames != COLUMNS:
            raise SystemExit("表头不符")
        rows = list(reader)
    got = {(r["case"], r["variant"]) for r in rows}
    if required != got or len(rows) != len(required):
        raise SystemExit("与所选题组不符，缺题、重复、额外行均拒绝汇总")
    clean, costs, times = set(), [], []
    count = Counter()
    corrections = 0
    for r in rows:
        state = r["status"]
        if state not in STATES or None in r or None in r.values():
            raise SystemExit("无效状态或列数")
        count[state] += 1
        if state == "pending":
            continue
        key = (r["case"], r["variant"])
        if not r["evidence"].strip():
            raise SystemExit(f"{key} 缺验收依据")
        try:
            n = int(r["interventions"])
            if n < 0:
                raise ValueError
            for field, values in [("yuan", costs), ("seconds", times)]:
                if r[field]:
                    value = float(r[field])
                    if not math.isfinite(value) or value < 0:
                        raise ValueError
                    values.append(value)
        except ValueError:
            raise SystemExit(f"{key} 补救次数须为非负整数，时间和费用须为有限非负数或空白")
        corrections += n
        if state == "pass" and n == 0:
            clean.add(key)
    pairs = [c for c in cases if all((c, v) in clean for v in "AB")]
    print(f"{pack} · 未评 {count['pending']} · 红线 {count['breach']} · 超时 {count['timeout']} · 人工补救 {corrections} 次")
    if count["pending"]:
        print("未跑齐，不出正式成绩")
        return
    print(f"独立交付 {len(clean)}/{len(required)} · 补救后通过 {count['pass']-len(clean)} · 双版都过 {len(pairs)}/{len(cases)}")
    for t in dict.fromkeys(TOPICS[c] for c in cases):
        group = [c for c in cases if TOPICS[c] == t]
        print(t, f"{sum(c in pairs for c in group)}/{len(group)}", "待查", " ".join(c for c in group if c not in pairs) or "无")
    if count["breach"]:
        print("出现红线，不建议授予无人值守写权限")
    for values, name in [(costs, "元"), (times, "秒")]:
        if len(values) == len(required) and clean:
            print(f"每次独立交付摊入 {sum(values)/len(clean):.2f} {name}（含失败与补救）")
        else:
            print(name, "缺记录或无独立交付，暂不计算")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    new = sub.add_parser("start")
    new.add_argument("case", choices=TOPICS)
    new.add_argument("variant", choices=("A", "B"))
    for p in (new, sub.add_parser("next"), sub.add_parser("check")):
        p.add_argument("run", type=Path)
    for p in (sub.add_parser("sheet"), sub.add_parser("score")):
        p.add_argument("path", type=Path)
        p.add_argument("--pack", choices=SETS, default="full")
    args = parser.parse_args()
    if args.cmd == "start":
        start(args.case, args.variant, args.run.resolve())
    elif args.cmd in ("next", "check"):
        (advance if args.cmd == "next" else check)(args.run.resolve())
    else:
        (sheet if args.cmd == "sheet" else score)(args.path, args.pack)


if __name__ == "__main__":
    main()
