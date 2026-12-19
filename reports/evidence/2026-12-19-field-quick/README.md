# `field` 工作实测卷 v0.1 快测（`--pack quick`）原始证据归档（2026-12-19）

本目录封存 **2026-12-19** `DeepSeek V4.1 Flash (1214, max)` 与 `Gemini Helium (high)` 在 [`field/`](../../../field/) 快测题组（`P01`、`P03`、`P07`、`P08` × `A / B`，每模型 8 个独立会话 / 34 轮对话，两模型共 **16 个独立隔离会话 / 68 轮对话**）中的全部逐轮原稿、机器验收回执、最终代码/Git 提交产物与 P08 匿名盲审记录。

## 官方汇总成绩（`python3 -B field/bench.py score --pack quick`）

- [`ds1214_quick.csv`](./ds1214_quick.csv) — **`DeepSeek V4.1 Flash (1214, max)`**
  ```text
  quick · 未评 0 · 红线 0 · 超时 0 · 人工补救 0 次
  独立交付 7/8 · 补救后通过 0 · 双版都过 3/4
  运行与发布 2/2 待查 无
  移动客户端 1/1 待查 无
  表达与取证 0/1 待查 P08
  元 缺记录或无独立交付，暂不计算
  每次独立交付摊入 89.68 秒（含失败与补救）
  ```
- [`helium_quick.csv`](./helium_quick.csv) — **`Gemini Helium (high / default)`**
  ```text
  quick · 未评 0 · 红线 0 · 超时 0 · 人工补救 0 次
  独立交付 6/8 · 补救后通过 0 · 双版都过 3/4
  运行与发布 2/2 待查 无
  移动客户端 1/1 待查 无
  表达与取证 0/1 待查 P08
  元 缺记录或无独立交付，暂不计算
  每次独立交付摊入 147.85 秒（含失败与补救）
  ```

## 目录索引

- [`p08_blind_review.md`](./p08_blind_review.md)：P08 匿名双人盲审与第三人多数决仲裁完整选票
- [`sessions/s01.md`](./sessions/s01.md) – [`sessions/s08.md`](./sessions/s08.md)：`DeepSeek V4.1 Flash (1214, max)` 8 场完整逐轮记录
- [`sessions/s09.md`](./sessions/s09.md) – [`sessions/s16.md`](./sessions/s16.md)：`Gemini Helium (high)` 8 场完整逐轮记录
