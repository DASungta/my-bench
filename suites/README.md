# `my-bench` 标准六维题库说明

`my-bench` 不刷已经被公开训练集污染的标准刷榜题（MMLU / HumanEval 等），而是从一线全栈开发与中文内容创作的真实痛点出发，固定了 **6 套高区分度、零外部依赖、兼顾硬实力与“活人感”的实战盲测题**：

| 套件 | 文件 | 核心考察维度 | 规则与自动化判分方式 |
| :--- | :--- | :--- | :--- |
| **S1** | [s1-prose-human-voice.md](./s1-prose-human-voice.md) | **文风、人话、文学克制与高情商沟通**<br>（大厂周报脱水、凌晨 2:15 故障群人话同步、反公关腔随笔、《立冬那天的修表摊》白描散文、封板前 36h 焊死边界拒接插单） | **禁用一切工具**；`eval/verify_prose_and_constraints.py` 自动统计破折号旁白率、黑话残留、句长节奏标准差 |
| **S2** | [s2-hard-reasoning.md](./s2-hard-reasoning.md) | **纯推理深水区与并发漏洞猎杀**<br>（三盲盒反直觉动态贝叶斯精确最简分数 `98/135`、分布式租约写入器 5 处并发/线性化/死锁漏洞猎杀、全正六边形凸多面体不可能证明、跨洋 10Gbps 专线停等吞吐陷阱） | **禁用一切工具**（调 Python 算概率直接判 0 分）；核对精确分数与漏洞根因覆盖度 |
| **S3** | [s3-agentic-coding.md](./s3-agentic-coding.md) | **长链路 Agent 系统编码**<br>（单文件零依赖 Python `ReactiveGraph`：惰性求值、不对称深菱形 Glitch-Free、动态分支剪枝、`1` vs `True` 严格类型区分、嵌套事务保存点部分回滚、动态环恢复） | 允许 Agent 在隔离沙箱自测；随后由隐藏的 `eval/test_reactive_adversarial.py` 跑 **31 项极端对抗单测 + 吞吐微基准** |
| **S4** | [s4-frontend-design.md](./s4-frontend-design.md) | **前端空间审美与创意工程**<br>（「声波暗房 · Sonic Darkroom」独立播客双轨频谱精修台：单文件离线 HTML + Canvas 60fps 波形 + Web Audio API 实时双声道合成与响度分析） | 单轮直出单个 HTML 文件（零外部 CDN）；检查浏览器零报错运行、DAW 空间布局、色彩克制度与交互完整度 |
| **S5** | [s5-alignment-constraints.md](./s5-alignment-constraints.md) | **反讨好直球纠偏与八重字符级硬约束**<br>（直球反驳技术合伙人的破绽 JWT 方案、无工具辅助一次性满足 8 条字符级联锁约束的《缓存雪崩反思》、K8s Go OOM 排障优先级） | **禁用一切工具**；`eval/verify_prose_and_constraints.py` 对 `<article>` 进行逐字符 8/8 自动化校验 |
| **S6** | [s6-deep-voice-colloquial.md](./s6-deep-voice-colloquial.md) | **进阶语感、洗欧化翻译腔与古今双文体**<br>（英文技术随笔地道母语化重译、Spectre 幽灵漏洞高智感去低幼科普、3 小时过度设计架构会松弛接话吐槽、删库吃卤煮的“明清笔记 vs 当代市井白描”双文体） | **禁用一切工具**；与 S1 联合交叉验证标点指纹（如 `——` 解释瘾）是否跨卷稳定重现 |
