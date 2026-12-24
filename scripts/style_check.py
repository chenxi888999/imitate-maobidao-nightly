#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Style and integrity checks for a nightly-column markdown file.

Usage:
    python style_check.py path/to/column.md [--ending "今晚就这些吧，发了发了。"] [--json]

Exit code 0 = no hard violations; 1 = hard violations found.
Warnings do not fail the check but should be reviewed.
"""
import argparse
import json
import re
import sys

EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\u2B50\u2B06\u2194-\u21AA]")
ASCII_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_\-]*")
COMMON_ENGLISH = {
    "yet", "yes", "tonight", "himself", "string", "ok", "okay", "please", "thanks",
    "sorry", "hello", "from", "with", "that", "this", "and", "the", "are", "for",
    "but", "very", "really", "just", "have", "has", "was", "were", "will", "would",
}
CJK = r"\u4e00-\u9fff"


def main():
    ap = argparse.ArgumentParser(description="Check nightly column style")
    ap.add_argument("file")
    ap.add_argument("--ending", default="今晚就这些吧，发了发了。")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    with open(args.file, "r", encoding="utf-8") as fh:
        text = fh.read()
    lines = text.split("\n")
    violations = []
    warnings = []

    if not text.strip():
        violations.append("文件为空")

    # title
    h1 = [ln for ln in lines if ln.startswith("# ")]
    h2 = [ln for ln in lines if ln.startswith("## ")]
    if len(h1) != 1:
        violations.append("一级标题数量=%d，应为 1" % len(h1))
    elif h1[0].startswith("# "):
        title = h1[0][2:].strip()
        if not (2 <= len(title) <= 5):
            violations.append("标题《%s》长度=%d，应为 2-5 字" % (title, len(title)))
    if h2:
        violations.append("出现二级标题 %d 处（禁止小标题）" % len(h2))

    # tables / bullets
    table_lines = [i + 1 for i, ln in enumerate(lines) if ln.count("|") >= 2]
    if table_lines:
        violations.append("疑似表格行：第 %s 行" % ",".join(map(str, table_lines[:8])))
    bullets = [i + 1 for i, ln in enumerate(lines)
               if re.match(r"^\s*([-*+]\s+|\d+[.、]\s+)", ln) and not ln.startswith("---")]
    if bullets:
        violations.append("出现列表符号：第 %s 行" % ",".join(map(str, bullets[:8])))

    # separators and ending
    sep_count = sum(1 for ln in lines if ln.strip() == "……")
    if sep_count < 3:
        violations.append("“…… ”独立分段仅 %d 处，应至少 3 处" % sep_count)
    if args.ending and args.ending not in text:
        violations.append("缺少固定结尾：「%s」" % args.ending)

    # AI declaration
    if "AI 声明" not in text and "AI声明" not in text:
        violations.append("缺少 AI 声明")
    elif "不构成任何投资建议" not in text:
        warnings.append("AI 声明缺「不构成任何投资建议」")

    # emoji
    emojis = EMOJI_RE.findall(text)
    if emojis:
        violations.append("出现 emoji/装饰符号：%s" % "".join(emojis[:10]))

    # half-width punctuation inside Chinese
    half = []
    for i, ln in enumerate(lines):
        for m in re.finditer(r"[,;:!?](?=[%s])|\.(?=[%s])" % (CJK, CJK), ln):
            half.append(i + 1)
            break
    if half:
        violations.append("中文句中混入半角标点：第 %s 行" % ",".join(map(str, half[:8])))

    # ASCII words
    ascii_words = {}
    for i, ln in enumerate(lines):
        for w in ASCII_WORD_RE.findall(ln):
            ascii_words.setdefault(w, 0)
            ascii_words[w] += 1
    english_hits = sorted(w for w in ascii_words if w.lower() in COMMON_ENGLISH)
    if english_hits:
        violations.append("疑似英文残留词：%s" % ", ".join(english_hits[:10]))
    other_ascii = sorted(w for w in ascii_words if w.lower() not in COMMON_ENGLISH)

    size = len(text.encode("utf-8"))
    if size < 3000:
        warnings.append("正文仅 %d 字节，偏薄，确认不是被截断" % size)

    report = {
        "file": args.file, "bytes": size, "chars": len(text), "lines": len(lines),
        "title": h1[0][2:].strip() if h1 else "",
        "separators": sep_count, "violations": violations, "warnings": warnings,
        "ascii_words_review": other_ascii[:40],
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("FILE:", args.file)
        print("SIZE: %d bytes / %d chars / %d lines" % (size, len(text), len(lines)))
        print("TITLE:", report["title"])
        print("SEPARATORS:", sep_count)
        print("VIOLATIONS:", len(violations))
        for v in violations:
            print("  - " + v)
        print("WARNINGS:", len(warnings))
        for w in warnings:
            print("  - " + w)
        print("ASCII words to review:", ", ".join(other_ascii[:40]) or "(none)")
    sys.exit(1 if violations else 0)


if __name__ == "__main__":
    main()
