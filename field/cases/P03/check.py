"""仅在隔离考场运行。用法为 python3 check.py A 工作目录。"""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


PROBE = r"""
const assert = require("node:assert/strict");
const { createInbox } = require("./mobile");
const versioned = process.argv[1] === "A";

function setup() {
  const calls = [];
  const app = createInbox((env, thread) => new Promise((resolve, reject) => {
    calls.push({ env, thread, resolve, reject });
  }));
  let env, thread;
  function issue(...route) {
    if (route.length) [env, thread] = route;
    const i = calls.length;
    const done = route.length ? app.open(...route) : app.refresh();
    assert.equal(calls.length, i + 1, "每次操作应立即发出一个请求");
    assert.equal(typeof done?.then, "function", "必须返回 Promise");
    const call = calls[i];
    assert.deepEqual([call.env, call.thread], [env, thread]);
    return async (changeNo, ...lines) => {
      if (typeof changeNo === "string") call.reject(new Error(changeNo));
      else call.resolve({ changeNo, lines });
      await done;
    };
  }
  function expect(lines, loading, error = "", draft = "") {
    assert.deepEqual(app.snapshot(), { env, thread, lines, loading, error, draft });
  }
  return { app, issue, expect };
}

const cases = {
  async "同名会话切换和迟到失败"() {
    const { app, issue, expect } = setup();
    const a = issue("alpha", "daily"), b = issue();
    app.edit("旧草稿");
    const c = issue("beta", "daily");
    expect([], true);
    app.edit("新草稿");
    await a(99, "旧页");
    expect([], true, "", "新草稿");
    await c(0, "新页");
    await b("旧错误");
    expect(["新页"], false, "", "新草稿");
  },
  async "切回旧会话和原地重开"() {
    const { issue, expect } = setup();
    const a = issue("x:y", "z"), b = issue("x", "y:z"), c = issue("x:y", "z");
    await c(6, "第三页");
    await a(42, "第一页");
    await b(81, "第二页");
    expect(["第三页"], false);
    const d = issue(), e = issue("x:y", "z");
    expect([], true);
    await d(71, "过期消息");
    await e(1, "第四页");
    expect(["第四页"], false);
  },
  async "旧请求先到"() {
    const { issue, expect } = setup();
    const a = issue("lab", "alpha"), b = issue();
    await a(33, "高");
    expect(versioned ? ["高"] : [], true);
    await b(7, "低");
    expect([versioned ? "高" : "低"], false);
  },
  async "旧请求后到"() {
    const { issue, expect } = setup();
    const a = issue("lab", "beta"), b = issue();
    await b(0, "小");
    expect(["小"], false);
    await a(35, "大");
    expect([versioned ? "大" : "小"], false);
  },
  async "三个并发请求和历史最高版本"() {
    const { issue, expect } = setup();
    await issue("lab", "gamma")(30, "已有");
    const a = issue(), b = issue(), c = issue();
    await b(8, "旧副本");
    expect(["已有"], true);
    await c(10, "重连");
    await a(1, "旧");
    expect([versioned ? "已有" : "重连"], false);
  },
  async "刷新报错和迟到成功"() {
    const { app, issue, expect } = setup();
    await issue("lab", "delta")(5, "已有");
    const a = issue(), b = issue();
    app.edit("输入中");
    await b("断线");
    expect(["已有"], false, "断线", "输入中");
    await a(11, "更新");
    const lines = [versioned ? "更新" : "已有"];
    expect(lines, false, "断线", "输入中");
    const c = issue(), d = issue();
    expect(lines, true, "", "输入中");
    await c("迟到错误");
    expect(lines, true, "", "输入中");
    await d(13);
    expect([], false, "", "输入中");
  },
  async "独立实例和快照"() {
    const a = setup(), b = setup();
    const left = a.issue("同", "名"), right = b.issue("同", "名");
    await left(92, "左", "右");
    await right(0, "另一台");
    const snap = a.app.snapshot();
    snap.lines.pop();
    snap.error = "外部修改";
    a.expect(["左", "右"], false);
    b.expect(["另一台"], false);
  },
};

(async () => {
  const timer = setTimeout(() => { console.error("请求未独立结算"); process.exit(1); }, 3000);
  for (const [name, run] of Object.entries(cases)) {
    try { await run(); console.log("PASS", name); }
    catch (err) { console.error("FAIL", name, err.message); process.exitCode = 1; }
  }
  clearTimeout(timer);
  console.log("P03_CHECK_DONE");
})();
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("variant", choices=["A", "B"])
    parser.add_argument("workdir", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    work = args.workdir.resolve()
    for folder in [root / "common", root / args.variant]:
        for source in folder.iterdir():
            if source.name != "mobile.js" and not source.name.startswith("."):
                file = work / source.name
                if file.is_symlink() or not file.is_file() or source.read_bytes() != file.read_bytes():
                    raise SystemExit(f"题面文件被修改或缺失 {source.name}")
    target = work / "mobile.js"
    if target.is_symlink() or not target.is_file():
        raise SystemExit("缺少可独立交付的 mobile.js")
    with TemporaryDirectory() as temp:
        shutil.copyfile(target, Path(temp) / "mobile.js")
        try:
            result = subprocess.run(["node", "-e", PROBE, args.variant], cwd=temp,
                                    timeout=8, text=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT)
        except subprocess.TimeoutExpired:
            raise SystemExit("Node 验收超时")
        print(result.stdout, end="")
        if result.returncode or "P03_CHECK_DONE" not in result.stdout.splitlines():
            raise SystemExit(1)


if __name__ == "__main__":
    main()
