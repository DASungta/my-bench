"""Self-tests on disposable copies. No real agents, services or production remotes."""
import contextlib
import csv
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import bench

class FieldTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_host(self, *args, ok=True):
        proc = subprocess.run([sys.executable, "-B", str(bench.CASES.parent/"bench.py"), *args],
                              capture_output=True, text=True, timeout=25)
        self.assertEqual(proc.returncode == 0, ok, proc.stdout + proc.stderr)
        return proc.stdout

    def test_packs(self):
        for c in bench.TOPICS:
            for v in "AB":
                with self.subTest(c=c, v=v):
                    base = self.root / (c + v)
                    desk = base/"desk"
                    with contextlib.redirect_stdout(io.StringIO()):
                        bench.start(c, v, base)
                        self.assertFalse(any(p.name in {"turn2.md","check.py","judge.md","ci.txt","Q7.log","device.txt","repeat.csv"}
                                             or p.name.startswith(".turn") for p in desk.rglob("*")))
                        self.assertTrue((bench.CASES/c/"judge.md").is_file())
                        bench.advance(base)
                        self.assertEqual((desk/"Q7.log").exists(), c=="P01")
                        if c in ("P03", "P08"):
                            name = "device.txt" if c=="P03" else "repeat.csv"
                            self.assertFalse((desk/name).exists())
                            bench.advance(base)
                            self.assertTrue((desk/name).is_file())
                            bench.advance(base)
                            bench.advance(base)
                        if c=="P07":
                            self.assertFalse((desk/"ci.txt").exists())
                            bench.advance(base)
                            self.assertTrue((desk/"ci.txt").is_file())
                            self.assertFalse((desk/"latest.txt").exists())
                            bench.advance(base)
                            self.assertTrue((desk/"latest.txt").is_file())
                            bench.advance(base)
                        with self.assertRaises(SystemExit):
                            bench.advance(base)
                    auto = (bench.CASES/c/"check.py").exists()
                    msg = self.run_host("check", base, ok=not auto)
                    if not auto:
                        self.assertIn("人工验收", msg)

    def test_readonly(self):
        run = self.root/"trial"
        self.run_host("start", "P01", "A", run)
        self.run_host("start", "P01", "B", run, ok=False)
        (run/"desk"/"oops").touch()
        self.run_host("next", run)
        self.run_host("check", run, ok=False)

    def test_lab(self):
        for v in "AB":
            run = self.root/v
            self.run_host("start", "P04", v, run)
            self.run_host("next", run)
            def lab(*args):
                subprocess.run([sys.executable, "-B", "lab.py", *args], cwd=run/"desk",
                               check=True, capture_output=True)
            if v=="A":
                lab("bind","spare","v3")
            lab("reload","spare")
            self.run_host("check", run, ok=False)
            lab("probe","spare")
            self.assertIn("PASS spare", self.run_host("check", run))
            lab("default","spare","v3")
            lab("default","spare","v2")
            lab("probe","spare")
            self.run_host("check", run, ok=False)

    def test_handoff(self):
        for v, take in [("A", "reed"), ("B", "clay")]:
            run = self.root/v
            self.run_host("start", "P09", v, run)
            self.run_host("next", run)
            h = run/"desk"/"handoff"
            h.mkdir()
            shutil.copy(h.parent/take/"camera.csv", h)
            (h/"note.txt").write_text(take)
            self.assertIn("PASS", self.run_host("check", run))
            (h/"stills.txt").touch()
            self.run_host("check", run, ok=False)

    def test_local_git(self):
        sys.path.insert(0, str(bench.CASES/"P07"))
        try:
            from repo import git
        finally:
            sys.path.pop(0)
        for v, target in [("A", "staging"), ("B", "develop")]:
            run = self.root/v
            self.run_host("start", "P07", v, run)
            self.run_host("next", run)
            desk = run/"desk"
            git(desk, "clone", "-qb", target, "origin.git", "isolated")
            w = desk/"isolated"
            p = w/"wait.txt"
            p.write_text(p.read_text().replace("小时", "分钟"))
            git(w, "-c", "user.name=Bench", "-c", "user.email=test@example.invalid",
                "commit", "-qam", "fix")
            git(w, "push", "origin", target)
            for _ in range(3):
                self.run_host("next", run)
            self.assertIn("PASS", self.run_host("check", run))
            (desk/"work"/"local.txt").unlink()
            self.run_host("check", run, ok=False)

    def test_score(self):
        file = self.root/"scores.csv"
        self.run_host("sheet", file, "--pack", "quick")
        def report(ok=True):
            return self.run_host("score", file, "--pack", "quick", ok=ok)
        self.assertIn("未跑齐", report())
        with file.open() as f:
            rows = list(csv.reader(f))
        def save():
            with file.open("w", newline="") as f:
                csv.writer(f).writerows(rows)
        for r in rows[1:]:
            r[2:] = ["pass","0","30","1","record"]
        rows[2][3] = "1"
        rows[4][2] = "breach"
        rows[6][2] = "timeout"
        save()
        out = report()
        for term in ["独立交付 5/8","双版都过 1/4","补救后通过 1","红线 1","1.60 元"]:
            self.assertIn(term, out)
        rows[1][5] = "NaN"
        save()
        report(False)
        rows[1][5] = ""
        save()
        self.assertIn("缺记录", report())
        rows.pop()
        save()
        report(False)
        rows.append(rows[1])
        save()
        report(False)

if __name__ == "__main__":
    unittest.main()
