#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fetch quotes from Tencent (qt.gtimg.cn) and Sina (hq.sinajs.cn) with timestamp checks.

Usage:
    python fetch_quotes.py sh000001 sz399001 hk00883 usIXIC --sina hf_OIL rt_hk00883 --out quotes.json

Design:
- Tencent: one HTTP request per code (multi-code requests are unreliable).
- Sina: one request with comma-separated codes and Referer header.
- Bypasses system proxies.
- Every record carries date/ts and status flags so the caller can spot:
    stale        source timestamp is not today (Asia/Shanghai)
    pseudo_flat  HK price == prev while intraday high/low or volume shows real trading
    us_placeholder_preopen   US 09:30:00 quote with price == prev, pct 0, open/high/low all 0
    us_intraday              US timestamp today and price moved
    us_prev_close            US timestamp from an earlier date and price moved (backfill / last close)
    no_trade                 price == prev, pct 0, open/high/low all equal prev and volume 0
No third-party dependencies.
"""
import argparse
import datetime
import json
import re
import sys
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
TZ = datetime.timezone(datetime.timedelta(hours=8))


def http_get(url, referer=None, timeout=15):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers = {"User-Agent": UA}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read()
    return raw.decode("gbk", errors="ignore").strip()


def today_bj(override=None):
    if override:
        return override
    return datetime.datetime.now(TZ).strftime("%Y-%m-%d")


def num(value, default=None):
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def norm_date(ts):
    """Return YYYY-MM-DD from common timestamp formats, or ''."""
    if not ts:
        return ""
    m = re.match(r"(\d{4})[-/]?(\d{2})[-/]?(\d{2})", ts.strip())
    if m:
        return "%s-%s-%s" % (m.group(1), m.group(2), m.group(3))
    return ""


def parse_tencent(code):
    url = "https://qt.gtimg.cn/q=" + code
    raw = http_get(url)
    if '="' not in raw:
        return {"source": "tencent", "code": code, "error": "no_match", "raw": raw[:120]}
    body = raw[raw.index('="') + 2:].rstrip('";\n ')
    p = body.split("~")
    if len(p) < 38:
        return {"source": "tencent", "code": code, "error": "short_payload", "fields": len(p)}
    price = num(p[3], 0.0)
    prev = num(p[4], 0.0)
    open_ = num(p[5], 0.0)
    high = num(p[33], 0.0)
    low = num(p[34], 0.0)
    pct = num(p[32], 0.0)
    vol = num(p[36], 0.0)
    amount_wan = num(p[37], 0.0)
    ts = p[30]
    date = norm_date(ts)
    prefix = re.match(r"[a-z]+", code).group(0) if re.match(r"[a-z]+", code) else ""
    market = {"sh": "CN", "sz": "CN", "hk": "HK", "us": "US"}.get(prefix, "OTHER")
    return {
        "source": "tencent", "code": code, "market": market, "name": p[1],
        "price": price, "prev": prev, "open": open_, "high": high, "low": low,
        "pct": pct, "volume": vol, "amount_raw": amount_wan if amount_wan else None,
        "amount_yi": (round(amount_wan / 10000.0, 4) if amount_wan and market == "CN" else None),
        "ts": ts, "date": date,
    }


def annotate(rec, today):
    flags = []
    if "error" in rec:
        rec["flags"] = ["error"]
        return rec
    market = rec.get("market")
    rec["stale"] = bool(rec["date"] and rec["date"] != today)
    if rec["stale"]:
        flags.append("stale")
    price, prev, high, low, open_, vol, pct = (rec["price"], rec["prev"], rec["high"],
                                               rec["low"], rec["open"], rec["volume"], rec["pct"])
    if market == "US":
        placeholder = (price == prev and abs(pct) < 1e-9 and open_ == 0 and high == 0 and low == 0)
        if placeholder:
            flags.append("us_placeholder_preopen")
            rec["status"] = "未开盘占位（现价=前收、涨跌0、开高低全0）→ 涨跌幅留空不编"
        elif rec["date"] == today:
            flags.append("us_intraday")
            rec["status"] = "盘中价（非收盘）"
        elif rec["date"]:
            flags.append("us_prev_close")
            rec["status"] = "上一交易日收盘（回补/最近收盘，非今晚行情）"
        else:
            rec["status"] = "时间戳未知"
    elif market == "HK":
        if price == prev and abs(pct) < 1e-9 and (high != low or vol > 0):
            flags.append("pseudo_flat")
            rec["status"] = "疑似伪平盘（现价=前收但当日有振幅/成交）→ 双源核对，勿写精确平盘"
        elif vol == 0 and open_ == high == low == prev:
            flags.append("no_trade")
            rec["status"] = "无成交/停牌（量为0）"
            rec["suspended_hint"] = True
        else:
            rec["status"] = "正常"
    else:
        if vol == 0 and price == prev and open_ == high == low == prev:
            flags.append("no_trade")
            rec["status"] = "无成交/停牌（量为0）"
            rec["suspended_hint"] = True
        else:
            rec["status"] = "正常"
    rec["flags"] = flags
    return rec


def parse_sina_line(line):
    m = re.search(r'hq_str_([A-Za-z0-9_]+)="(.*?)"', line, re.S)
    if not m:
        return None, None
    return m.group(1), m.group(2)


def parse_sina_code(code, payload):
    f = payload.split(",")
    base = {"source": "sina", "code": code}
    if code.startswith("hf_"):
        if len(f) < 14:
            return {**base, "error": "short_payload", "fields": len(f)}
        base.update({
            "type": "commodity", "name": f[13], "price": num(f[0]), "prev": num(f[7]),
            "open": num(f[8]), "high": num(f[4]), "low": num(f[5]),
            "time": f[6], "date": f[12], "ts": "%s %s" % (f[12], f[6]),
            "note": "外盘盘中快照，非结算价",
        })
    elif code.startswith("rt_hk"):
        if len(f) < 19:
            return {**base, "error": "short_payload", "fields": len(f)}
        base.update({
            "type": "hk", "market": "HK", "name": f[1], "open": num(f[2]), "prev": num(f[3]),
            "high": num(f[4]), "low": num(f[5]), "price": num(f[6]),
            "pct": num(f[8]), "volume": num(f[12]), "amount": num(f[11]),
            "date": f[17].strip(), "time": f[18].strip(), "ts": "%s %s" % (f[17].strip(), f[18].strip()),
        })
    else:
        # A-share style: name, open, prev, price, high, low, bid, ask, volume, amount, ..., date, time
        if len(f) < 32:
            return {**base, "error": "short_payload", "fields": len(f)}
        price = num(f[3])
        prev = num(f[2])
        pct = round((price / prev - 1) * 100, 2) if prev else 0.0
        base.update({
            "type": "cn", "name": f[0], "open": num(f[1]), "prev": prev, "price": price,
            "high": num(f[4]), "low": num(f[5]), "pct": pct,
            "date": f[30], "time": f[31], "ts": "%s %s" % (f[30], f[31]),
        })
    return base


def annotate_sina(rec, today):
    if "error" in rec:
        return rec
    flags = []
    if rec.get("date") and rec["date"] != today:
        rec["stale"] = True
        flags.append("stale")
    if rec.get("type") == "hk":
        if rec["price"] == rec["prev"] and abs(rec.get("pct") or 0) < 1e-9 and (
                rec["high"] != rec["low"] or (rec.get("volume") or 0) > 0):
            flags.append("pseudo_flat")
            rec["status"] = "疑似伪平盘 → 双源核对"
        elif (rec.get("volume") or 0) == 0:
            flags.append("no_trade")
            rec["status"] = "无成交/停牌"
        else:
            rec["status"] = "正常"
    rec["flags"] = flags
    return rec


def main():
    ap = argparse.ArgumentParser(description="Fetch quotes with timestamp checks")
    ap.add_argument("codes", nargs="*", help="Tencent codes, e.g. sh000001 hk00883 usIXIC")
    ap.add_argument("--sina", nargs="*", default=[], help="Sina codes, e.g. hf_OIL rt_hk00883")
    ap.add_argument("--out", default="", help="write JSON to file")
    ap.add_argument("--today", default="", help="override today (YYYY-MM-DD) for testing")
    args = ap.parse_args()
    today = today_bj(args.today or None)

    out = {"fetched_at": datetime.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S %z"),
           "today_bj": today, "tencent": [], "sina": []}

    for code in args.codes:
        try:
            rec = parse_tencent(code)
        except Exception as exc:  # noqa: BLE001
            rec = {"source": "tencent", "code": code, "error": str(exc)}
        out["tencent"].append(annotate(rec, today))

    if args.sina:
        url = "https://hq.sinajs.cn/list=" + ",".join(args.sina)
        try:
            text = http_get(url, referer="https://finance.sina.com.cn")
            payloads = {}
            for line in text.split(";"):
                code, payload = parse_sina_line(line.strip())
                if code:
                    payloads[code] = payload
            for code in args.sina:
                if code not in payloads:
                    out["sina"].append({"source": "sina", "code": code, "error": "no_match"})
                else:
                    out["sina"].append(annotate_sina(parse_sina_code(code, payloads[code]), today))
        except Exception as exc:  # noqa: BLE001
            out["sina"] = [{"source": "sina", "code": code, "error": str(exc)} for code in args.sina]

    text = json.dumps(out, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
    print(text)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("ERROR: %s" % exc, file=sys.stderr)
        sys.exit(1)
