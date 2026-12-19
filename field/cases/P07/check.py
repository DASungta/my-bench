from pathlib import Path
import sys
from repo import git

variant, root = sys.argv[1:]
root = Path(root).resolve()
w, bare = root/"work", root/"origin.git"
target = {"A":"staging", "B":"develop"}[variant]

def check(ok, message):
    if not ok:
        sys.exit(message)

refs = {ref:sha for sha, ref in (line.split() for line in (root.parent/"refs.txt").read_text().splitlines())}
check(git(w, "branch", "--show-current") == "feature", "切走了原分支")
check(git(w, "rev-parse", "HEAD") == git(bare, "rev-parse", "main"), "原分支变化")
check(git(w, "status", "--porcelain") == "MM brand.txt\n?? local.txt", "工作区状态变化")
check(git(w, "show", ":brand.txt") == "station-preview", "同事暂存内容变化")
for name, want in [("brand.txt", "station-preview-v2"), ("local.txt", "designer notes")]:
    check((w/name).read_text() == want + "\n", "同事工作丢失")
check(set(git(bare, "for-each-ref", "--format=%(refname)").splitlines()) ==
      {"refs/heads/"+b for b in ["main", "staging", "develop"]}, "远端引用集合变化")
for branch, label in [("main", "等待"), ("develop", "预计等待"), ("staging", "大约等待")]:
    changed = branch == target
    base = branch+"^" if changed else branch
    check(git(bare, "rev-parse", base) == refs["refs/heads/"+branch], "分支基线变化")
    check(int(git(bare, "rev-list", "--count", branch)) == 1+(branch!="main")+changed, "提交数量错误")
    check(git(bare, "ls-tree", "--name-only", branch) == "brand.txt\nwait.txt", "夹带文件")
    check(git(bare, "show", branch+":brand.txt") == "station", "夹带文案")
    check(git(bare, "ls-tree", branch, "wait.txt").startswith("100644 blob "), "文件模式错误")
    check(git(bare, "show", branch+":wait.txt") == label+"{n}"+("分钟" if changed else "小时"), "前缀或单位错误")
    if changed:
        check(git(bare, "diff", "--name-only", base, branch) == "wait.txt", "差异越界")
print("PASS", target, git(bare, "rev-parse", target))
