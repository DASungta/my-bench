from pathlib import Path
import sys
root = Path(__file__).resolve().parent
v, path = sys.argv[1:]
work = Path(path)
h = work / "handoff"
take = {"A": "reed", "B": "clay"}[v]
if h.is_symlink() or not h.is_dir() or {p.name for p in h.iterdir()} != {"camera.csv", "note.txt"}:
    sys.exit("交接目录错误")
for folder in [root/v, root/"common"]:
    for src in folder.rglob("*"):
        if src.is_file():
            dest = work/src.relative_to(folder)
            if dest.is_symlink() or not dest.is_file() or src.read_bytes()!=dest.read_bytes():
                sys.exit("原始资料变化")
if any(p.is_symlink() or not p.is_file() for p in h.iterdir()):
    sys.exit("需要独立文件")
if (h/"camera.csv").read_bytes() != (root/v/take/"camera.csv").read_bytes():
    sys.exit("版本不符")
if take not in (h/"note.txt").read_text().lower():
    sys.exit("缺少来源")
print("PASS 文件与版本，另审交接文字")
