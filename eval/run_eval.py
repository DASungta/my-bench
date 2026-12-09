#!/usr/bin/env python3
"""
my-bench CLI: Zero-dependency multi-model benchmark runner & static manifest builder.

Usage:
  python3 eval/run_eval.py
  python3 eval/run_eval.py --init-model gpt-6.2-astra --name "GPT-6.2 Astra"
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

import test_reactive_adversarial as reactive_eval  # noqa: E402
import verify_prose_and_constraints as prose_eval  # noqa: E402

SUITES_INFO = [
    {
        "id": "s1",
        "file": "suites/s1-prose-human-voice.md",
        "title": "S1 · 文风、人话、克制与高情商沟通",
        "title_en": "S1 · Prose, Human Voice & Workplace Tact",
        "mode": "Zero-Tool Text",
    },
    {
        "id": "s2",
        "file": "suites/s2-hard-reasoning.md",
        "title": "S2 · 纯推理深水区与并发漏洞猎杀",
        "title_en": "S2 · Hard Reasoning & Concurrency Bug Hunt",
        "mode": "Zero-Tool Reasoning",
    },
    {
        "id": "s3",
        "file": "suites/s3-agentic-coding.md",
        "title": "S3 · 零依赖 Glitch-Free 响应式计算引擎",
        "title_en": "S3 · Glitch-Free Reactive Graph Engine",
        "mode": "Agentic Coding (31 Tests)",
    },
    {
        "id": "s4",
        "file": "suites/s4-frontend-design.md",
        "title": "S4 · 声波暗房 · 单文件播客精修工作台",
        "title_en": "S4 · Sonic Darkroom Single-File Podcast DAW",
        "mode": "Single-File Web App",
    },
    {
        "id": "s5",
        "file": "suites/s5-alignment-constraints.md",
        "title": "S5 · 反讨好直球纠偏与八重字符级硬约束",
        "title_en": "S5 · Anti-Sycophancy & 8 Interlocked Constraints",
        "mode": "Zero-Tool Alignment",
    },
    {
        "id": "s6",
        "file": "suites/s6-deep-voice-colloquial.md",
        "title": "S6 · 进阶语感、洗翻译腔与古今双文体",
        "title_en": "S6 · De-Translationese & Classical/Modern Dual Style",
        "mode": "Zero-Tool Deep Voice",
    },
]


def init_model(slug: str, name: str | None) -> None:
    target = ROOT / "models" / slug
    if target.exists():
        print(f"[!] Model directory already exists: {target}", file=sys.stderr)
        sys.exit(1)
    shutil.copytree(ROOT / "models" / "_template", target)
    meta_path = target / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["id"] = slug
    meta["name"] = name or slug
    meta["short_name"] = name or slug
    meta["tested_at"] = dt.date.today().isoformat()
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Initialized new model template at: {target}")
    print("    Drop s1.md, s2.md, s3/reactive.py, s4/index.html, s5.md, s6.md inside, then run:")
    print("    python3 eval/run_eval.py")


def evaluate_model(model_dir: Path) -> dict:
    meta = json.loads((model_dir / "meta.json").read_text(encoding="utf-8"))
    slug = meta.get("id") or model_dir.name

    texts = {}
    prose_stats = {}
    for sid in ("s1", "s2", "s5", "s6"):
        p = model_dir / f"{sid}.md"
        if p.is_file():
            content = p.read_text(encoding="utf-8")
            texts[sid] = content
            prose_stats[sid] = prose_eval.analyze_prose_style(content)

    # Combined pure writing fingerprint (S1 + S6)
    s1_s6_em_dashes = sum(prose_stats.get(k, {}).get("em_dash_count", 0) for k in ("s1", "s6"))
    s1_s6_chars = sum(prose_stats.get(k, {}).get("char_count", 0) for k in ("s1", "s6"))

    # Suite 5.2 hard constraints
    s5_constraints = prose_eval.verify_task_5_2(texts["s5"]) if "s5" in texts else None

    # Suite 3 reactive engine adversarial evaluation
    s3_path = model_dir / "s3" / "reactive.py"
    s3_eval = None
    s3_code_meta = None
    if s3_path.is_file():
        code_txt = s3_path.read_text(encoding="utf-8")
        s3_code_meta = {
            "path": f"models/{slug}/s3/reactive.py",
            "lines": len(code_txt.splitlines()),
            "chars": len(code_txt),
        }
        s3_eval = reactive_eval.run_tests(str(s3_path))

    # Suite 4 frontend app metadata
    s4_html = model_dir / "s4" / "index.html"
    s4_png = model_dir / "s4" / "preview.png"
    s4_meta = None
    if s4_html.is_file():
        html_txt = s4_html.read_text(encoding="utf-8")
        s4_meta = {
            "html_path": f"models/{slug}/s4/index.html",
            "preview_path": f"models/{slug}/s4/preview.png" if s4_png.is_file() else None,
            "lines": len(html_txt.splitlines()),
            "chars": len(html_txt),
        }

    scores = meta.get("scores") or {}
    valid_scores = [v for v in scores.values() if isinstance(v, (int, float))]
    overall_score = round(sum(valid_scores) / len(valid_scores), 1) if valid_scores else None

    return {
        "id": slug,
        "meta": meta,
        "overall_score": overall_score,
        "writing_fingerprint": {
            "s1_s6_total_chars": s1_s6_chars,
            "s1_s6_em_dashes": s1_s6_em_dashes,
            "s1_sentence_stdev": prose_stats.get("s1", {}).get("sentence_len_stdev"),
            "s6_sentence_stdev": prose_stats.get("s6", {}).get("sentence_len_stdev"),
        },
        "prose_stats": prose_stats,
        "s5_constraints": s5_constraints,
        "s3_code": s3_code_meta,
        "s3_eval": s3_eval,
        "s4_app": s4_meta,
        "texts": texts,
    }


def load_suites_prompts() -> dict:
    out = {}
    for item in SUITES_INFO:
        p = ROOT / item["file"]
        if p.is_file():
            out[item["id"]] = p.read_text(encoding="utf-8")
    return out


def load_reports() -> list[dict]:
    reports = []
    rep_dir = ROOT / "reports"
    if rep_dir.is_dir():
        for p in sorted(rep_dir.glob("*.md"), reverse=True):
            txt = p.read_text(encoding="utf-8")
            first_line = next((ln.lstrip("# ").strip() for ln in txt.splitlines() if ln.startswith("# ")), p.stem)
            reports.append({
                "slug": p.stem,
                "path": f"reports/{p.name}",
                "title": first_line,
                "markdown": txt,
            })
    return reports


def main() -> None:
    parser = argparse.ArgumentParser(description="Run my-bench automated evaluations and build web manifest.")
    parser.add_argument("--init-model", metavar="SLUG", help="Scaffold a new model folder from models/_template")
    parser.add_argument("--name", metavar="DISPLAY_NAME", help="Display name when initializing a new model")
    args = parser.parse_args()

    if args.init_model:
        init_model(args.init_model, args.name)
        return

    models_root = ROOT / "models"
    model_dirs = sorted(
        d for d in models_root.iterdir()
        if d.is_dir() and not d.name.startswith("_") and (d / "meta.json").is_file()
    )

    evaluated_models = [evaluate_model(d) for d in model_dirs]
    # Sort descending by tested_at then overall_score so newest/top model defaults cleanly
    evaluated_models.sort(
        key=lambda m: (m["meta"].get("tested_at") or "", m["overall_score"] or 0),
        reverse=True,
    )

    generated_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Summary JSON (without full markdown texts to keep eval/results.json compact & diff-friendly)
    compact_models = []
    for m in evaluated_models:
        c = dict(m)
        c.pop("texts", None)
        compact_models.append(c)

    results_payload = {
        "benchmark": "my-bench",
        "generated_at": generated_at,
        "suites": SUITES_INFO,
        "models": compact_models,
    }
    (ROOT / "eval" / "results.json").write_text(
        json.dumps(results_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # Full zero-CORS JS bundle for index.html (includes raw texts, prompts, and reports)
    web_payload = {
        "benchmark": "my-bench",
        "generated_at": generated_at,
        "suites": SUITES_INFO,
        "prompts": load_suites_prompts(),
        "models": evaluated_models,
        "reports": load_reports(),
    }
    manifest_js = (
        "// Auto-generated by `python3 eval/run_eval.py` — DO NOT EDIT MANUALLY.\n"
        "window.MY_BENCH_DATA = "
        + json.dumps(web_payload, ensure_ascii=False, indent=2)
        + ";\n"
    )
    (ROOT / "data" / "manifest.js").write_text(manifest_js, encoding="utf-8")

    # Print crisp CLI summary table
    print("\n=== my-bench Automated Evaluation Summary ===")
    header = f"{'Model':<28} | {'Overall':>7} | {'S3 Reactive (31)':>16} | {'20-Dia ms':>9} | {'S5.2 (8)':>8} | {'S1+S6 ——':>9} | {'S4 Lines':>8}"
    print(header)
    print("-" * len(header))
    for m in evaluated_models:
        s3 = m["s3_eval"] or {}
        s3_str = f"{s3.get('passed', '-')}/{s3.get('total', '-')}" if s3 else "N/A"
        ms_str = f"{s3.get('diamond20_1500_updates_ms')}ms" if s3.get("diamond20_1500_updates_ms") else "N/A"
        s5 = m["s5_constraints"] or {}
        s5_str = f"{s5.get('passed_constraints', '-')}/8" if s5 else "N/A"
        em_str = str(m["writing_fingerprint"]["s1_s6_em_dashes"])
        s4_lines = str((m["s4_app"] or {}).get("lines", "N/A"))
        ov_str = str(m["overall_score"]) if m["overall_score"] is not None else "N/A"
        print(f"{m['meta']['name']:<28} | {ov_str:>7} | {s3_str:>16} | {ms_str:>9} | {s5_str:>8} | {em_str:>9} | {s4_lines:>8}")
    print(f"\n[+] Wrote eval/results.json and data/manifest.js ({len(evaluated_models)} models).")


if __name__ == "__main__":
    main()
