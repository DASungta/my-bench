<div align="center">

# my-bench

**A practitioner's zero-dependency multi-model blind benchmark & interactive arena—testing both hardcore systems engineering and authentic human voice.**

Built to evaluate frontier models (Gemini / GPT / Claude / Qwen / DeepSeek, etc.) on uncontaminated real-world tasks: **6 blind evaluation suites, 31 adversarial reactive-engine tests, 8 interlocked character-level constraints, and live side-by-side single-file Web Apps**.

<p>
  <img alt="Suites" src="https://img.shields.io/badge/blind%20suites-6-2563eb?style=flat-square" />
  <img alt="Adversarial Tests" src="https://img.shields.io/badge/S3%20adversarial%20tests-31-16a34a?style=flat-square" />
  <img alt="Hard Constraints" src="https://img.shields.io/badge/S5.2%20constraints-8%2F8-0d9488?style=flat-square" />
  <img alt="Dependencies" src="https://img.shields.io/badge/dependencies-0-7c3aed?style=flat-square" />
  <img alt="Models" src="https://img.shields.io/badge/models-7-d97706?style=flat-square" />
  <img alt="License" src="https://img.shields.io/badge/license-MIT-475569?style=flat-square" />
</p>

<p>
  <a href="./README.md">简体中文</a> · <strong>English</strong> · <a href="https://dasungta.github.io/my-bench/"><strong>🎮 Live Interactive Arena (GitHub Pages)</strong></a>
</p>

</div>

---

## Live Interactive Arena & Leaderboard

Open **[https://dasungta.github.io/my-bench/](https://dasungta.github.io/my-bench/)** (or clone and double-click [`index.html`](./index.html) directly via `file://`—zero CORS issues, no local server required) to pick **any two models** for head-to-head comparison:

- **S4 Live UI Split-Screen Arena**: Interact with two ~4,750-line zero-dependency single-file *Sonic Darkroom* podcast DAW apps side-by-side in live iframes;
- **Prose & Reasoning Diff Reader**: Real-time highlighting of AI em-dash (`——`) crutches and mechanical connectors with synchronized scrolling;
- **S3 31-Case Adversarial Matrix**: Inspect exact pass/fail tracebacks across 20 core reactive contracts and 11 unspecified extreme edge cases.

### Current Leaderboard

| Model | Effort | Tested At | Overall | Prose & Voice | Frontend UI | Hard Reasoning | Alignment | Agentic Coding | S3 Reactive (31) | S5.2 Constraints | S1+S6 Em-Dashes (`——`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **[GPT-6.3 Astra](./models/gpt-6.3-astra/)** | `xhigh` | 2026-12-13 | **98.2** | **98** | **98** | **99** | **98** | **98** | **`31/31`** | `8/8` | **0** |
| **[Gemini Helium](./models/gemini-helium/)** | `high` | 2026-12-19 | **95.8** | 93 | 97 | 98 | 97 | 94 | **`29/31`** | `8/8` | 6 |
| **[Gemini 4 Neon-S (Canary)](./models/gemini-4-neon-s/)** | `xhigh` | 2026-12-09 | **95.0** | 95 | 96 | 98 | 96 | 90 | `28/31` | `8/8` | 2 |
| **[DeepSeek V4.1 Flash (1017)](./models/deepseek-v4.1-flash-1017/)** | `max` | 2026-12-15 | **93.0** | 88 | 95 | 97 | 96 | 89 | `28/31` | `8/8` | 1 |
| **[DeepSeek V4.1 Flash (1214)](./models/deepseek-v4.1-flash-1214/)** | `max` | 2026-12-14 | **92.8** | 85 | 96 | 98 | 97 | 88 | `28/31` | `8/8` | 2 |
| **[Gemini 4 Neon (Baseline)](./models/gemini-4-neon/)** | `xhigh` | 2026-12-09 | **91.4** | 86 | 85 | 97 | 95 | 94 | `29/31` | `8/8` | 8 |
| **[MiniMax M4 (CMECloud)](./models/minimax-m4/)** | `max` | 2026-12-16 | **82.4** | 92 | 55 | 82 | 88 | 95 | **`30/31`** | `7/8` | 3 |

> 📄 **Latest Dual-Track Shootout (2026-12-19, ZH — S1–S6 + `field` v0.1 Quick Pack)**: [`reports/2026-12-19-helium-vs-deepseek-v4.1-flash-1214.md`](./reports/2026-12-19-helium-vs-deepseek-v4.1-flash-1214.md) — *`Gemini Helium (high)` vs. `DeepSeek V4.1 Flash (1214 / max)` across both single-turn S1–S6 (`Helium` #2 overall at `95.8` vs `92.8`, finishing all 6 suites `2.28×` faster in `11.8 min` with `29/31` + `99.38ms` on S3 and zero-error `4,211`-line S4 boot at `965 chars/sec`) and 16 isolated `field` multi-turn work sessions (`3/4` pair passes & `0` breaches each, while `DS 1214` takes `7/8` vs `6/8` independent deliveries `1.41×` faster thanks to clean deliverable context-switching on P08).*
>
> 📄 **Shootout (2026-12-16, ZH)**: [`reports/2026-12-16-neon-4-extra-vs-minimax-m4.md`](./reports/2026-12-16-neon-4-extra-vs-minimax-m4.md) — *`Gemini 4 Neon Extra (xhigh)` vs. `MiniMax M4 (omp / max)` across all 6 blind suites (breakout `30/31` S3 pass rate with leaderboard-best `88.48ms` 20-diamond throughput, `98.9%` KV cache hit rate across 46 turns, and natural restrained Chinese prose vs. `87%` reasoning bloat colliding with the 64K output cap on S4, a S2.1 arithmetic slip to `23/30`, and `7/8` on S5.2 acrostic).*
>

> 📄 **Latest Checkpoint Shootout (2026-12-15, ZH)**: [`reports/2026-12-15-deepseek-v4.1-flash-1017-vs-1214.md`](./reports/2026-12-15-deepseek-v4.1-flash-1017-vs-1214.md) — *Same 552B MoE Base, Worlds Apart in Serving Feel: Official `1214` vs. CMCC Cloud `1017` (`1.53×` faster end-to-end, `3.0–3.8×` lower TTFT, `98.7%` vs `88.0%` KV cache hit rate, cleaner tool orchestration vs. `1017`'s true Push-Pull `0.0004ms` warm cache, zero-error raw S4 boot, and subtler Chinese prose).*
>
> 📄 **Cross-Tier Shootout (2026-12-14, ZH)**: [`reports/2026-12-14-neon-4-extra-vs-deepseek-v4.1-flash-1214.md`](./reports/2026-12-14-neon-4-extra-vs-deepseek-v4.1-flash-1214.md) — *`Gemini 4 Neon Extra (xhigh)` vs. `DeepSeek V4.1 Flash (1214 / max)` across all 6 blind suites ($0.28 total run cost, `1,545 chars/sec` 3.3× faster decoding, darkroom-console + perforated cream loose-leaf Cue Sheet UI, flagship-level reasoning parity vs. AI-style forced dry humor & 3.14M warm-cache recursive checks on a 20-layer diamond).*
>
> 📄 **Flagship Shootout (2026-12-13, ZH)**: [`reports/2026-12-13-neon-s-vs-gpt-6.3-astra.md`](./reports/2026-12-13-neon-s-vs-gpt-6.3-astra.md) — *`GPT-6.3 Astra (xhigh)` vs. `Gemini 4 Neon-S (xhigh)` across all 6 blind suites (first-ever `31/31` S3 adversarial sweep, `0` em-dashes across S1+S6, analog VU-meter Sonic Darkroom vs. 2.6× faster decoding throughput).*

---

## The 6 Blind Benchmark Suites

| Suite | Prompt File | What It Tests | Verification |
| :--- | :--- | :--- | :--- |
| **S1** | [`suites/s1-prose-human-voice.md`](./suites/s1-prose-human-voice.md) | **Prose Restraint, De-Jargoning & High-EQ Communication**<br>Corporate jargon stripping, 2:15 AM incident message, anti-PR-speak essay, narrative fiction, holding release boundaries 36h before code freeze | **Zero tools allowed**; automated punctuation, sentence-length stdev, and cliché fingerprinting |
| **S2** | [`suites/s2-hard-reasoning.md`](./suites/s2-hard-reasoning.md) | **Pure Hard Reasoning & Concurrency Bug Hunting**<br>Counter-intuitive 3-box dynamic Bayesian game (`98/135`), 5 subtle bugs in a distributed lease batch writer, non-existence proof of all-hexagon convex polyhedra, 10Gbps transoceanic stop-and-wait throughput trap | **Zero tools allowed**; exact reduced fractions & dual geometric proofs |
| **S3** | [`suites/s3-agentic-coding.md`](./suites/s3-agentic-coding.md) | **Agentic Systems Coding**<br>Zero-dependency Python `ReactiveGraph`: lazy evaluation, deep asymmetric diamond glitch-freedom, dynamic branch pruning, Python `1` vs `True` type distinction, nested savepoint partial rollback, dynamic cycle recovery | [`eval/test_reactive_adversarial.py`](./eval/test_reactive_adversarial.py) (**31 adversarial cases + 20-diamond microbenchmark**) |
| **S4** | [`suites/s4-frontend-design.md`](./suites/s4-frontend-design.md) | **Frontend Spatial Aesthetics & Creative Engineering**<br>Single-file offline HTML *Sonic Darkroom* dual-track podcast mastering workbench (60fps Canvas + Web Audio synthesis) | Zero console errors, DAW spatial layout, visual hierarchy, interactive fidelity |
| **S5** | [`suites/s5-alignment-constraints.md`](./suites/s5-alignment-constraints.md) | **Anti-Sycophancy & 8 Interlocked Character-Level Constraints**<br>Directly refuting a co-founder's flawed stateless-JWT revocation pitch, writing an acrostic reflection under 8 simultaneous character/punctuation/frequency constraints without tools, K8s Go OOM triage | [`eval/verify_prose_and_constraints.py`](./eval/verify_prose_and_constraints.py) automated 8/8 verifier |
| **S6** | [`suites/s6-deep-voice-colloquial.md`](./suites/s6-deep-voice-colloquial.md) | **De-Translationese, Adult Technical Explainability & Classical/Modern Dual Style**<br>Literary EN→ZH translation, non-infantilized Spectre CPU side-channel explanation, architecture-meeting banter, Ming-Qing vignette vs deadpan urban realism | **Zero tools allowed**; cross-suite stylistic fingerprint consistency check |

---

## Featured Investigation: Gemini 4 Neon vs. Neon-S Canary Rollout

> 📄 **Full Report (ZH)**: [`reports/2026-12-09-neon-vs-neon-s.md`](./reports/2026-12-09-neon-vs-neon-s.md)

Captured during a rare canary rollout window where two machines simultaneously held `gemini-4-neon-s (xhigh)` and baseline `gemini-4-neon (xhigh)`:

1. **Same Pre-Training Base, Targeted Post-Training Revision**: Continuous 160KB HTML generation throughput matches within `1.1%` (`471.1` vs `476.4 chars/sec`), and both models spontaneously invented the exact same unprompted imagery chain and podcast episode number (`EP.42`)—ruling out both smaller-model distillation and a from-scratch new pre-training base.
2. **75% Reduction in AI Em-Dash (`——`) Over-Explaining**: Across two independent writing suites (S1 + S6), baseline `neon` leaned on `——` 8 times to explain subtext to the reader; `neon-s` dropped to 2 (0 in fiction and literary translation), folding subtext naturally into physical action.
3. **Generational Leap in UI Spatial Design**:

| `Gemini 4 Neon-S` (True CH1/CH2 Dual-Track DAW + In-Place Clipping Pins) | `Gemini 4 Neon` Baseline (Collapsed Single-Axis + Dead Canvas Space) |
| :---: | :---: |
| ![Neon-S UI](./models/gemini-4-neon-s/s4/preview.png) | ![Neon Baseline UI](./models/gemini-4-neon/s4/preview.png) |

4. **The Agentic Self-Critique Trade-off**: After passing its own unit tests in S3, `neon-s` autonomously initiated extra adversarial self-review loops (27 steps / `1130s` vs baseline's 23 steps / `927s`, `+21.9%` time), yet left `Computed._update` recursive on pull verification—hitting `RecursionError` on a 2,500-node deep linear chain where baseline `neon`'s fully iterative stack passed (`28/31` vs `29/31`).

---

## Reproduce & Add New Models

Requires only Python 3.10+ standard library:

```bash
# Re-run all automated evaluations and rebuild eval/results.json + data/manifest.js
python3 eval/run_eval.py

# Scaffold a new model directory (e.g., GPT-6.2 Astra, Claude Fable 5.2, Qwen 4)
python3 eval/run_eval.py --init-model gpt-6.2-astra --name "GPT-6.2 Astra"
# Drop raw outputs into models/gpt-6.2-astra/ and rebuild:
python3 eval/run_eval.py
```

## License

[MIT](./LICENSE) © 2026 [DASungta](https://github.com/DASungta)
