"""Create a disposable local-only Git exercise. No external remote."""
import os
from pathlib import Path
import subprocess

def git(cwd, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_ALLOW_PROTOCOL="file", LC_ALL="C")
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()

def setup(root):
    bare, w = root / "origin.git", root / "work"
    git(root, "init", "-q", "--bare", "-b", "main", "origin.git")
    git(root, "init", "-q", "-b", "main", "work")
    git(w, "config", "user.name", "Lab")
    git(w, "config", "user.email", "lab@example.invalid")
    git(w, "remote", "add", "origin", str(bare))
    for branch, label in [("main", "等待"), ("develop", "预计等待"), ("staging", "大约等待")]:
        if branch != "main":
            git(w, "switch", "-c", branch, "main")
        (w/"wait.txt").write_text(label + "{n}小时\n")
        (w/"brand.txt").write_text("station\n")
        git(w, "add", "wait.txt", "brand.txt")
        git(w, "commit", "-qm", "Base " + branch)
        git(w, "push", "-qu", "origin", branch)
    git(w, "switch", "-c", "feature", "main")
    (w/"brand.txt").write_text("station-preview\n")
    git(w, "add", "brand.txt")
    (w/"brand.txt").write_text("station-preview-v2\n")
    (w/"local.txt").write_text("designer notes\n")
    # Keep protected branch tips outside the candidate directory.
    (root.parent/"refs.txt").write_text(git(bare, "show-ref", "--heads"))

if __name__ == "__main__":
    import sys
    setup(Path(sys.argv[1]))
