# MiniMax M4 (CMECloud, `omp v19.6.1`, `reasoning_effort=max`)

- **接入方式**：`omp v19.6.1`（`~/.omp/agent/models.yml` 自定义 `cmecloud` OpenAI 兼容端点 `https://moma.cmecloud.cn/v1`，模型 `minimax/minimax-m4`，开启 `replayReasoningContent: true` 与 `requiresReasoningContentForToolCalls: true`）
- **思考档位**：`--thinking max`（已通过本地抓包验证线上传参为 `reasoning_effort: "max"`，对应服务端枚举 `low / medium / high / xhigh / max` 中的最高档）
- **测试日期**：2026-12-16
- **工具审计**：S1、S2、S4、S5、S6 全程 **0 次工具调用**；S3 严格隔离于全新清空的 `/tmp/my_bench_reactive` 沙箱，共 46 轮 / 44 次工具调用，0 次触碰外部目录。

## 产物清单

- `s1.md` / `s2.md` / `s5.md` / `s6.md`：一字未改原始盲测输出。
- `s3/reactive.py`：436 行零依赖 Python 响应式引擎，对抗测试 **`30 / 31`**（20 菱形 1,500 次更新 **`88.48 ms`** 全榜最快）。
- `s4/index.html` & `s4/preview.png`：**主卷 `max` 原始截断产物**（Turn 1 纯思考耗尽移动云单轮 64,000 token 硬上限输出 0 字节；`omp` 自动续跑 Turn 2 仍消耗 52,398 思考 token，在第 443 行 `function pop(...)` 处再次撞 64K 墙截断，实机停在加载遮罩）。
- `s4/index-xhigh-control.html` & `s4/preview-xhigh-control.png`：**补充对照实验（`--thinking xhigh`）**，Turn 1 同样撞 64K，Turn 2 完整输出 713 行（零溢出、零报错，但第 400 行 `b < BLK` 笔误导致 1.37 秒后波形拉平）。
- `s4/index-high-control.html` & `s4/preview-high-control.png`：**补充对照实验（`--thinking high`）**，Turn 1 同样撞 64K，Turn 2 完整输出 743 行（完整双人波形+响度曲线，但存在 `1707px` 横向溢出、头部时间码遮挡标题及标记旗标重叠）。
