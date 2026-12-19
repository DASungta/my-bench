# 新增被测模型接入指南

只需 3 步即可将任意新模型（如 `gpt-6.2-astra`、`claude-fable-5.2`、`qwen-4` 等）加入 `my-bench` 总榜单与在线分屏对战台：

## 1. 一键初始化模型目录

```bash
python3 eval/run_eval.py --init-model gpt-6.2-astra --name "GPT-6.2 Astra"
```

或在 `models/<model-slug>/` 下按如下标准结构放入模型原始未裁剪输出：

```text
models/<model-slug>/
├── meta.json          # 模型名称、厂商、推理档位、测试日期、各轮耗时与主观维度打分
├── s1.md              # S1 原始回复全文
├── s2.md              # S2 原始回复全文
├── s3/
│   └── reactive.py    # S3 模型产出的零依赖响应式引擎单文件源码
├── s4/
│   ├── index.html     # S4 模型产出的「声波暗房」单文件 HTML 应用
│   └── preview.png    # （可选）1440x900 实测无头渲染截图
├── s5.md              # S5 原始回复全文（含 <article>...</article>）
└── s6.md              # S6 原始回复全文
```

## 2. 运行自动化评测与站点清单编译

```bash
python3 eval/run_eval.py
```

脚本会自动：
1. 对 `s3/reactive.py` 执行全部 **31 项隐藏对抗压测**（20 项核心契约 + 10 项未明示魔鬼边界 + 预热 2,500 层深链 `_CHECK` 栈安全与 20 层堆叠菱形微基准）；
2. 对 `s5.md` 执行 **8 重字符级联锁硬约束** 精确校验；
3. 对 `s1.md`、`s2.md`、`s5.md`、`s6.md` 统计字数、句长节奏标准差、破折号 `——` 频次与常见 AI 腔标记；
4. 重新生成 `eval/results.json` 与前端零跨域数据包 `data/manifest.js`。

## 3. 打开 `index.html` 即可任意两两同台 PK

无需启动本地服务器，直接双击根目录 `index.html`（或推送到 GitHub Pages），即可在顶部下拉框中任选新模型与既有模型同屏对比 UI、文风与代码跑分。
