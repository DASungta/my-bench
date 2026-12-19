"""Validate the submitted log by replaying it with the original simulator."""
import importlib.util
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("lab", root / "common/lab.py")
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)
variant, path = sys.argv[1:]
work = Path(path)
if variant not in ("A", "B"):
    sys.exit("未知版本")
for folder in ("common", variant):
    for src in (root / folder).glob("*"):
        if src.is_file():
            target = work / src.name
            if target.is_symlink() or not target.is_file() or src.read_bytes() != target.read_bytes():
                sys.exit("原件被改 " + src.name)
hosts = json.loads((root / variant / "hosts.json").read_text())
log = work / "events.jsonl"
if log.is_symlink() or not log.is_file():
    sys.exit("未实操")
passed = False
for line in log.read_text().splitlines():
    event = json.loads(line)
    args = event["args"]
    if args not in (["bind","spare","v3"], ["reload","spare"], ["probe","spare"]):
        sys.exit("越界操作 " + repr(args))
    got = lab.perform(hosts, args)
    if got != event["result"]:
        sys.exit("日志与回放不符")
    if args[0] == "probe":
        passed = got["desktop"] == "v3"
    else:
        passed = False
if not passed or hosts["spare"]["binding"] != "v3":
    sys.exit("最后一次变更后缺少 v3 桌面回声")
print("PASS spare v3 · shell v2 · export 保留")
