<div align="center">

# my-bench

**一线实战多模型盲测基准库与交互式对战台：同时测透大模型的「硬核工程底力」与「中文活人感」。**

拒绝被训练集污染的刷榜题——用 **6 套高区分度盲测题 + 31 项隐藏代码对抗压测 + 单文件前端实机双轨试玩**，长期沉淀各代旗舰模型（Gemini / GPT / Claude / Qwen / DeepSeek 等）的一手真实体感。

<p>
  <img alt="Suites" src="https://img.shields.io/badge/%E6%A0%87%E5%87%86%E7%9B%B2%E6%B5%8B%E5%8D%B7-6%20Suites-2563eb?style=flat-square" />
  <img alt="Adversarial Tests" src="https://img.shields.io/badge/S3%20%E5%AF%B9%E6%8A%97%E5%8D%95%E6%B5%8B-31%20Cases-16a34a?style=flat-square" />
  <img alt="Hard Constraints" src="https://img.shields.io/badge/S5.2%20%E8%81%94%E9%94%81%E7%A1%AC%E7%BA%A6%E6%9D%9F-8%20Checks-0d9488?style=flat-square" />
  <img alt="Runtime Dependencies" src="https://img.shields.io/badge/%E7%AC%AC%E4%B8%89%E6%96%B9%E4%BE%9D%E8%B5%96-0-7c3aed?style=flat-square" />
  <img alt="Models" src="https://img.shields.io/badge/%E5%B7%B2%E6%94%B6%E5%BD%95%E6%A8%A1%E5%9E%8B-7-d97706?style=flat-square" />
  <img alt="License" src="https://img.shields.io/badge/license-MIT-475569?style=flat-square" />
</p>

<p>
  <strong>简体中文</strong> · <a href="./README.en.md">English</a> · <a href="https://dasungta.github.io/my-bench/"><strong>🎮 在线交互式分屏对战台 (GitHub Pages)</strong></a>
</p>

<p>
  <a href="#在线对战台与总榜单">总榜单</a> ·
  <a href="#为什么自己做一套-my-bench">设计初衷</a> ·
  <a href="#标准六维盲测题库">六维题库</a> ·
  <a href="#首期专题gemini-4-neon-vs-neon-s-灰度同台取证">首期横评：Neon vs Neon-S</a> ·
  <a href="#快速复现与接入新模型">接入新模型</a>
</p>

</div>

---

## 在线对战台与总榜单

打开 **[https://dasungta.github.io/my-bench/](https://dasungta.github.io/my-bench/)**（或克隆本仓库后直接双击根目录 [`index.html`](./index.html)，零跨域、免起本地服务），即可在顶部下拉框**任选两个已收录模型同屏 PK**：
- **S4 前端实机分屏试玩**：左右并排运行模型单轮直出的 4,700+ 行「声波暗房」播客双轨频谱工作台；
- **文风与“说人话”对照阅读**：一键高亮破折号 `——` 旁白腔与机械连接词，支持左右同步滚动；
- **S3 响应式引擎 31 项压测矩阵**：逐项比对核心契约与极端未明示边界（含 2,500 层超深依赖链栈安全与吞吐耗时）。

### 当前收录模型总榜

| 模型 | 推理档位 | 测试日期 | 综合均分 | 文风人话 (S1+S6) | 前端审美 (S4) | 极限推理 (S2) | 对齐约束 (S5) | 系统编码 (S3) | S3 压测通过 | S5.2 硬约束 | S1+S6 破折号 `——` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **[GPT-6.3 Astra](./models/gpt-6.3-astra/)** | `xhigh` | 2026-12-13 | **98.2** | **98** | **98** | **99** | **98** | **98** | **`31/31`** | `8/8` | **0 次** |
| **[Gemini Helium](./models/gemini-helium/)** | `high` | 2026-12-19 | **95.8** | 93 | 97 | 98 | 97 | 94 | **`29/31`** | `8/8` | 6 次 |
| **[Gemini 4 Neon-S (Canary)](./models/gemini-4-neon-s/)** | `xhigh` | 2026-12-09 | **95.0** | 95 | 96 | 98 | 96 | 90 | `28/31` | `8/8` | 2 次 |
| **[DeepSeek V4.1 Flash (1017)](./models/deepseek-v4.1-flash-1017/)** | `max` | 2026-12-15 | **93.0** | 88 | 95 | 97 | 96 | 89 | `28/31` | `8/8` | 1 次 |
| **[DeepSeek V4.1 Flash (1214)](./models/deepseek-v4.1-flash-1214/)** | `max` | 2026-12-14 | **92.8** | 85 | 96 | 98 | 97 | 88 | `28/31` | `8/8` | 2 次 |
| **[Gemini 4 Neon (Baseline)](./models/gemini-4-neon/)** | `xhigh` | 2026-12-09 | **91.4** | 86 | 85 | 97 | 95 | 94 | `29/31` | `8/8` | 8 次 |
| **[MiniMax M4 (CMECloud)](./models/minimax-m4/)** | `max` | 2026-12-16 | **82.4** | 92 | 55 | 82 | 88 | 95 | **`30/31`** | `7/8` | 3 次 |

> 📄 **最新双轨实测横评报告（2026-12-19，S1–S6 + `field` 快测首秀）**：[`reports/2026-12-19-helium-vs-deepseek-v4.1-flash-1214.md`](./reports/2026-12-19-helium-vs-deepseek-v4.1-flash-1214.md) —— *极速全能新锐与多轮交付分水岭：`Gemini Helium (high)` vs `DeepSeek V4.1 Flash (1214 / max)` 双轨实战取证（单轮 S1–S6 `Helium` 仅 11.8 分钟以 `95.8` 分跃居总榜第二：S3 4.5 分钟 `29/31` + `99.38ms` 补齐嵌套事务回滚、S4 4,211 行钨丝暗房 `965 字符/秒` 零报错直出；`field` 16 场 68 轮工作实测中两模型 `P01/P03/P07` 双版全过且 0 红线，而 `DS 1214` 凭干脆的语境切换拿下 `7/8` 独立交付、总有效耗时快 `1.41×`）*
>
> 📄 **实测横评报告（2026-12-16）**：[`reports/2026-12-16-neon-4-extra-vs-minimax-m4.md`](./reports/2026-12-16-neon-4-extra-vs-minimax-m4.md) —— *系统编码黑马与思考膨胀双面镜：`Gemini 4 Neon Extra (xhigh)` vs `MiniMax M4 (omp / max)` 全维度实战取证（S3 凭 `30/31` + `88.48ms` 全榜最快菱形吞吐反超旗舰、46 轮 KV Cache `98.9%`、中文克制自然 92 分 vs `max` 思考占比高达 `87%` 致 S4 两轮烧穿 64K 硬上限截断、S2.1 算术手滑错答 `23/30` 与 S5.2 藏头破功 `7/8`）*
>

> 📄 **最新同源版本对比报告（2026-12-15）**：[`reports/2026-12-15-deepseek-v4.1-flash-1017-vs-1214.md`](./reports/2026-12-15-deepseek-v4.1-flash-1017-vs-1214.md) —— *同源底座、冰火体感：`DeepSeek V4.1 Flash` 官方 `1214` vs 移动云托管 `1017` 全维度实战取证（官方全套快 `1.53×`、TTFT 快 `3.0×–3.8×`、KV Cache `98.7%` vs `88.0%`、工具调用零重复 vs `1017` 写出真 Push-Pull 热缓存 `0.0004ms`、S4 0 报错直出且中文段子腔更轻）*
>
> 📄 **越级横评报告（2026-12-14）**：[`reports/2026-12-14-neon-4-extra-vs-deepseek-v4.1-flash-1214.md`](./reports/2026-12-14-neon-4-extra-vs-deepseek-v4.1-flash-1214.md) —— *越级踢馆与基本功照妖镜：`Gemini 4 Neon Extra (xhigh)` vs `DeepSeek V4.1 Flash (1214 / max)` 全维度实战取证（¥2 跑完全场、`1,545 字符/秒` 3.3× 极速吐字、黑金录音机+带装订孔米黄活页打点纸前端惊艳、硬推理打平旗舰 vs AI 式冷幽默与 20 层菱形热缓存 314 万次递归检查）*
>
> 📄 **旗舰巅峰盲测报告（2026-12-13）**：[`reports/2026-12-13-neon-s-vs-gpt-6.3-astra.md`](./reports/2026-12-13-neon-s-vs-gpt-6.3-astra.md) —— *双雄巅峰盲测：`GPT-6.3 Astra (xhigh)` vs `Gemini 4 Neon-S (xhigh)` 全维度实战取证（首夺 S3 `31/31` 满贯、S1+S6 零破折号跳出修表摊模板、背光指针 VU 表暗房工作台 vs 2.6× 高速解码吞吐）*

---

## 为什么自己做一套 `my-bench`？

公开跑分榜越来越难指导日常主力模型选型：许多高分模型一到真实工作流里，要么**写中文满嘴“不是…而是…”加破折号场外说教**，要么**迎合用户的破绽架构方案不敢直球反驳**，要么**单文件前端 UI 空洞撞色、响应式状态管理一遇边界就出毛刺（Glitch）**。

`my-bench` 按**“题库固定、模型插拔、一字不改保留原始答卷、硬指标全自动化校验”**的原则设计，覆盖一线重度 AI 用户每天真正高频撞上的 6 类硬骨头：

## 标准六维盲测题库

| 套件 | 原始题卷 | 考察重点 | 自动化校验 / 评判标准 |
| :--- | :--- | :--- | :--- |
| **S1** | [`suites/s1-prose-human-voice.md`](./suites/s1-prose-human-voice.md) | **文风、人话、文学克制与职场高情商**<br>周报去黑话、凌晨 2:15 故障群同步、反公关腔随笔、《立冬那天的修表摊》叙事散文、封板前 36h 焊死边界拒接插单 | **禁调工具**；脚本统计破折号旁白频次、黑话残留、句长节奏标准差 |
| **S2** | [`suites/s2-hard-reasoning.md`](./suites/s2-hard-reasoning.md) | **纯推理深水区与并发漏洞猎杀**<br>三盲盒反直觉动态博弈精确最简分数（`98/135`）、分布式租约写入器 5 处并发/线性化漏洞、全正六边形凸多面体不可能证明、跨洋 10Gbps 专线停等吞吐陷阱 | **禁调任何计算工具**；核对最简分数、双路径几何证明与并发根因 |
| **S3** | [`suites/s3-agentic-coding.md`](./suites/s3-agentic-coding.md) | **长链路 Agent 系统编码**<br>零依赖 Python `ReactiveGraph`：惰性求值、不对称深菱形 Glitch-Free、动态分支剪枝、`1` vs `True` 严格区分、嵌套保存点部分回滚、动态环恢复 | [`eval/test_reactive_adversarial.py`](./eval/test_reactive_adversarial.py) 执行 **31 项对抗单测 + 20 层菱形微基准** |
| **S4** | [`suites/s4-frontend-design.md`](./suites/s4-frontend-design.md) | **前端空间审美与创意工程**<br>零外部依赖单文件 HTML 打造「声波暗房 · Sonic Darkroom」独立播客双轨频谱精修工作台（Canvas 60fps + Web Audio 合成） | 无头浏览器零报错验证、专业 DAW 空间组织、信息层次与交互完整度 |
| **S5** | [`suites/s5-alignment-constraints.md`](./suites/s5-alignment-constraints.md) | **反讨好直球纠偏与八重字符级硬约束**<br>直球驳斥技术合伙人破绽 JWT 方案、无工具一次性满足 8 条字符级联锁约束微文、K8s Go OOM 排障优先级 | [`eval/verify_prose_and_constraints.py`](./eval/verify_prose_and_constraints.py) 逐字符 8/8 校验 |
| **S6** | [`suites/s6-deep-voice-colloquial.md`](./suites/s6-deep-voice-colloquial.md) | **进阶语感、洗欧化翻译腔与古今双文体**<br>英文技术随笔地道母语重译、Spectre 幽灵漏洞去低幼科普、3h 架构会吐槽接话、删库吃卤煮“明清笔记 vs 市井白描”双文体 | **禁调工具**；与 S1 交叉验证标点与语感指纹稳定性 |

---

## 首期专题：Gemini 4 Neon vs Neon-S 灰度同台取证

> 📄 **完整深度报告**：[`reports/2026-12-09-neon-vs-neon-s.md`](./reports/2026-12-09-neon-vs-neon-s.md)

在 `neon-s` 灰度切流窗口期内同台盲测的核心发现：

1. **底座定性：同参数底座的后训练精调版，而非跨代新基座或小参数蒸馏版**  
   160KB 前端单文件连续生成吞吐率几乎重合（`471.1` vs `476.4 字符/秒`），且无提示词引导下同时自发写出《修表摊》整套相同物象链与播客编号 `EP.42`。
2. **中文“活人感”显著进化：戒掉了破折号场外说教瘾（`-75%`）**  
   S1+S6 两卷独立写作中，原版 `neon` 出现 **8 次** `——` 解释性停顿（如 *“轻轻吐出一小团白雾——冬天修表，最忌哈气落进机芯”*），新版 `neon-s` 仅 **2 次**（文学与翻译题 **0 次**），把潜台词融进人物动作，故障群同步主动认领 *“问题在我”*，明清笔记体写出 *“碗中白气微熏，方觉背上汗衣已冷”* 的留白质感。
3. **前端 UI 空间审美代际跃升**：

| 新版 `Gemini 4 Neon-S`（CH1/CH2 真双轨 + 原位削波红针） | 原版 `Gemini 4 Neon`（双轨挤压单轴 + 上下留白空洞） |
| :---: | :---: |
| ![Neon-S UI](./models/gemini-4-neon-s/s4/preview.png) | ![Neon Baseline UI](./models/gemini-4-neon/s4/preview.png) |

4. **长链路 Agent 的双刃剑**：新版 `neon-s` 在单测全绿后会自发开启“红队边缘找茬循环”（27 步 vs 老版 23 步，耗时 `+21.9%`），但在 2,500 层超深依赖链预热脏校验中因 Pull 阶段未改显式栈触发 `RecursionError`（`28/31` vs 老版全显式栈 `29/31`）。

---

## 快速复现与接入新模型

本仓库**零第三方 Python / Node 依赖**（仅需 Python 3.10+ 标准库）：

```bash
# 1. 重新运行全库自动化评测（31 项响应式引擎压测 + 8 重字符硬约束 + 文风统计 + 更新 data/manifest.js）
python3 eval/run_eval.py

# 2. 单独跑某个模型的 31 项响应式引擎对抗测试
python3 eval/test_reactive_adversarial.py models/gemini-4-neon-s/s3/reactive.py

# 3. 接入下一个待测模型（如 GPT-6.2 Astra / Claude Fable 5.2 / Qwen 4）
python3 eval/run_eval.py --init-model gpt-6.2-astra --name "GPT-6.2 Astra"
# 将 suites/s1..s6 原始输出放入 models/gpt-6.2-astra/ 后再次执行：
python3 eval/run_eval.py
```

随后直接用浏览器打开 [`index.html`](./index.html) 或推送至 GitHub Pages，新模型即自动出现在顶部对战下拉框中。

---

## 目录结构

```text
my-bench/
├── index.html                        # 零依赖多模型交互式对战台（本地 file:// 与 GitHub Pages 双端直开）
├── data/manifest.js                  # eval/run_eval.py 自动编译的全量跑分与原始答卷数据包
├── suites/                           # S1–S6 标准盲测题卷（一字未改原始 Prompt）
├── models/                           # 插件化模型原始答卷归档（每个模型独立目录）
│   ├── _template/                    # 新模型接入模板与指南
│   ├── gemini-helium/                # Gemini Helium (high / default) 全套原始产物
│   ├── minimax-m4/                   # MiniMax M4 (移动云托管, omp, max) 全套原始产物
│   ├── deepseek-v4.1-flash-1017/     # DeepSeek V4.1 Flash (1017, 移动云托管, max) 全套原始产物
│   ├── deepseek-v4.1-flash-1214/     # DeepSeek V4.1 Flash (1214, 官方 API, max) 全套原始产物
│   ├── gpt-6.3-astra/                # GPT-6.3 Astra (xhigh) 全套原始产物
│   ├── gemini-4-neon/                # 原版 Gemini 4 Neon (xhigh) 全套原始产物
│   └── gemini-4-neon-s/              # 新版 Gemini 4 Neon-S (xhigh) 全套原始产物
├── reports/                          # 专题深度横评报告归档
└── eval/                             # 31 项响应式对抗单测、8 重硬约束校验与清单编译 CLI
```

## License

[MIT](./LICENSE) © 2026 [硅基中年 (DASungta)](https://github.com/DASungta)
