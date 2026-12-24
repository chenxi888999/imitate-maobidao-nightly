#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Insert daily rows into 推荐跟踪档案.md before the '## 重大判断修正记录' anchor.

Usage:
    python append_archive.py --archive 推荐跟踪档案.md --rows rows.json --expect-date 2026-12-22
    python append_archive.py --archive 推荐跟踪档案.md --rows rows.json --dry-run

rows.json: a JSON array of row strings (each one markdown table row, no trailing newline).
Preserves LF or CRLF style of the target file. Verifies rows and anchor after writing.
"""
import argparse
import json
import os
import re
import sys

ANCHOR_RE = re.compile(r"(?m)^## 重大判断修正记录[ \t]*$")


def main():
    ap = argparse.ArgumentParser(description="Insert rows before archive anchor")
    ap.add_argument("--archive", required=True)
    ap.add_argument("--rows", required=True, help="JSON file path, or - for stdin")
    ap.add_argument("--expect-date", default="", help="every row must start with this date")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not os.path.isfile(args.archive):
        print("ERROR: archive not found: %s" % args.archive, file=sys.stderr)
        sys.exit(1)
    if args.rows == "-":
        rows = json.load(sys.stdin)
    else:
        with open(args.rows, "r", encoding="utf-8") as fh:
            rows = json.load(fh)
    if not isinstance(rows, list) or not rows:
        print("ERROR: rows must be a non-empty JSON array of strings", file=sys.stderr)
        sys.exit(1)
    cleaned = []
    for i, row in enumerate(rows):
        if not isinstance(row, str) or "\n" in row or "\r" in row:
            print("ERROR: row %d must be a single-line string" % i, file=sys.stderr)
            sys.exit(1)
        row = row.strip()
        if "|" not in row:
            print("ERROR: row %d does not look like a markdown table row" % i, file=sys.stderr)
            sys.exit(1)
        if args.expect_date and row.split("|")[0].strip() != args.expect_date:
            print("ERROR: row %d does not start with date %s" % (i, args.expect_date), file=sys.stderr)
            sys.exit(1)
        cleaned.append(row)

    with open(args.archive, "rb") as fh:
        raw = fh.read()
    crlf = raw.count(b"\r\n")
    lf_only = raw.count(b"\n") - crlf
    nl = "\r\n" if crlf > lf_only else "\n"
    s = raw.decode("utf-8")

    matches = list(ANCHOR_RE.finditer(s))
    if len(matches) != 1:
        print("ERROR: anchor '## 重大判断修正记录' found %d times, expected 1" % len(matches),
              file=sys.stderr)
        sys.exit(1)
    anchor_start = matches[0].start()

    before = s[:anchor_start].rstrip("\r\n")
    after = s[anchor_start:]
    new_s = before + nl + nl.join(cleaned) + nl + nl + after

    date_before = s.count("%s |" % args.expect_date) if args.expect_date else 0
    date_after = new_s.count("%s |" % args.expect_date) if args.expect_date else 0

    if len(ANCHOR_RE.findall(new_s)) != 1:
        print("ERROR: anchor integrity check failed", file=sys.stderr)
        sys.exit(1)
    for row in cleaned:
        if row not in new_s:
            print("ERROR: inserted row missing after edit", file=sys.stderr)
            sys.exit(1)

    summary = {
        "archive": args.archive, "newline": "CRLF" if nl == "\r\n" else "LF",
        "rows_inserted": len(cleaned),
        "date_rows_before": date_before, "date_rows_after": date_after,
        "bytes_before": len(raw), "bytes_after": len(new_s.encode("utf-8")),
        "dry_run": args.dry_run,
    }
    if not args.dry_run:
        tmp = args.archive + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(new_s.encode("utf-8"))
        os.replace(tmp, args.archive)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
