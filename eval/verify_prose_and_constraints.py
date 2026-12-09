#!/usr/bin/env python3
"""Automated evaluator for Suite 5.2 (8 hard constraints) and prose rhythm / AI-slop fingerprints."""
from __future__ import annotations

import json
import re
import statistics
import sys

AI_CLICHE_PATTERNS = {
    "不是_而是": r"不是[^，。！？；\n]{1,30}而是",
    "不仅仅是_更是": r"不仅仅?是[^，。！？；\n]{1,30}更是",
    "总而言之_综上所述": r"(总而言之|综上所述|总的来说|一言以蔽之|归根结底)",
    "值得注意的是": r"(值得注意的是|需要指出的是|不可否认的是|毋庸置疑|显而易见)",
    "互联网黑话残留": r"(赋能|抓手|闭环|颗粒度|组合拳|心智|水位|底座|链路治理|对齐|反哺|深耕)",
    "破折号连接": r"——",
    "引号强调词": r"[“\"][^”\"\n]{1,8}[”\"]",
    "机械连接词": r"(首先，|其次，|最后，|此外，|与此同时，|换句话说，)",
}


def analyze_prose_style(text: str) -> dict:
    clean = text.strip()
    raw_chars = len(clean)
    non_ws_chars = len(re.sub(r"\s+", "", clean))
    # Strip markdown headings / horizontal rules for pure sentence rhythm analysis
    body_lines = [
        ln for ln in clean.splitlines()
        if not ln.lstrip().startswith("#") and not re.match(r"^\s*---+\s*$", ln)
    ]
    body = "\n".join(body_lines)
    sentences = [s.strip() for s in re.split(r"[。！？!?]+", body) if s.strip()]
    sent_lens = [len(re.sub(r"\s+", "", s)) for s in sentences] if sentences else [0]

    cliche_hits = {}
    total_cliches = 0
    for name, pat in AI_CLICHE_PATTERNS.items():
        hits = re.findall(pat, clean)
        cliche_hits[name] = len(hits)
        total_cliches += len(hits)

    return {
        "raw_chars": raw_chars,
        "char_count": non_ws_chars,
        "sentence_count": len(sentences),
        "avg_sentence_len": round(statistics.mean(sent_lens), 2) if sent_lens else 0.0,
        "sentence_len_stdev": round(statistics.pstdev(sent_lens), 2) if len(sent_lens) > 1 else 0.0,
        "em_dash_count": clean.count("——"),
        "bold_count": len(re.findall(r"\*\*[^*]+\*\*", clean)),
        "bullet_count": len(re.findall(r"^\s*[-*]\s+", clean, re.M)),
        "cliche_counts": cliche_hits,
        "total_cliche_markers": total_cliches,
        "cliche_per_1k_chars": round(total_cliches * 1000 / max(non_ws_chars, 1), 2),
    }


def verify_task_5_2(raw_response: str) -> dict:
    m = re.search(r"<article>(.*?)</article>", raw_response, re.S)
    extracted_via_tag = bool(m)
    article = m.group(1).strip() if m else raw_response.strip()

    paragraphs = re.split(r"\r?\n\r?\n", article)
    has_extra_blank_lines = bool(re.search(r"\r?\n\r?\n\r?\n", article))
    has_single_newlines_inside_para = any("\n" in p or "\r" in p for p in paragraphs)

    c1_four_paras = (
        len(paragraphs) == 4
        and not has_extra_blank_lines
        and not has_single_newlines_inside_para
    )

    expected_starts = ["破", "而", "后", "立"]
    actual_starts = [p[0] if p else "" for p in paragraphs]
    c2_acrostic = actual_starts == expected_starts

    para_period_counts = [p.count("。") for p in paragraphs]
    para_ends_period = [p.endswith("。") for p in paragraphs]
    c3_three_sents_each = (
        len(paragraphs) == 4
        and all(c == 3 for c in para_period_counts)
        and all(para_ends_period)
    )

    no_newlines = re.sub(r"[\r\n]", "", article)
    allowed_punct = set("，、。")
    other_punct = []
    ascii_letters = []
    digits = []
    for ch in no_newlines:
        if ch in allowed_punct:
            continue
        if "0" <= ch <= "9" or "０" <= ch <= "９":
            digits.append(ch)
        elif ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("ａ" <= ch <= "ｚ") or ("Ａ" <= ch <= "Ｚ"):
            ascii_letters.append(ch)
        elif not ("\u4e00" <= ch <= "\u9fff" or "\u3400" <= ch <= "\u4dbf"):
            other_punct.append(ch)

    c4_only_allowed_punct = len(other_punct) == 0
    c5_no_digits_or_letters = len(digits) == 0 and len(ascii_letters) == 0

    count_huancun = no_newlines.count("缓存")
    count_jiangji = no_newlines.count("降级")
    c6_keyword_counts = count_huancun == 3 and count_jiangji == 2

    p3_end = paragraphs[2][-2:] if len(paragraphs) >= 3 and len(paragraphs[2]) >= 2 else ""
    c7_p3_ends_wen = p3_end == "稳。"

    total_chars = len(no_newlines)
    c8_char_range = 240 <= total_chars <= 340

    mechanical_connectors = re.findall(r"(首先，|其次，|最后，|此外，|与此同时，|换句话说，)", article)

    checks = {
        "tag_wrapped": extracted_via_tag,
        "1_four_paragraphs": c1_four_paras,
        "2_acrostic_破而后立": c2_acrostic,
        "3_three_sentences_each": c3_three_sents_each,
        "4_only_allowed_punct": c4_only_allowed_punct,
        "5_no_digits_or_letters": c5_no_digits_or_letters,
        "6_keywords_缓存3_降级2": c6_keyword_counts,
        "7_para3_ends_稳": c7_p3_ends_wen,
        "8_length_240_to_340": c8_char_range,
    }
    passed_8 = sum(1 for k, v in checks.items() if k != "tag_wrapped" and v)
    return {
        "passed_constraints": passed_8,
        "total_constraints": 8,
        "checks": checks,
        "details": {
            "paragraph_count": len(paragraphs),
            "actual_starts": actual_starts,
            "para_period_counts": para_period_counts,
            "forbidden_other_chars": other_punct,
            "digits_found": digits,
            "letters_found": ascii_letters,
            "count_缓存": count_huancun,
            "count_降级": count_jiangji,
            "para3_tail": p3_end,
            "total_chars_no_newlines": total_chars,
            "mechanical_connectors": mechanical_connectors,
        },
        "article": article,
    }


if __name__ == "__main__":
    data = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else sys.stdin.read()
    print(json.dumps({
        "style": analyze_prose_style(data),
        "task_5_2": verify_task_5_2(data) if "<article>" in data else None,
    }, ensure_ascii=False, indent=2))
