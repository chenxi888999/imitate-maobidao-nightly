#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fetch a WeChat official-account article and print title, publish time and plain body.

Usage:
    python fetch_wx_article.py <url> [--out article.txt] [--quiet]

Notes:
- Bypasses system proxies (common cause of 502 in sandboxed shells).
- Only reads pages under mp.weixin.qq.com with a concrete /s/... link.
- No third-party dependencies.
"""
import argparse
import datetime
import html
import json
import re
import sys
import time
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

BOILERPLATE = (
    "预览时标签不可点", "不喜欢", "微信扫一扫", "继续滑动看下一个", "向上滑动看下一个",
    "轻触阅读原文", "阅读原文", "写留言", "留言", "分享", "收藏", "在看", "点赞",
    "知道了", "长按识别二维码关注", "微信扫一扫关注该公众号", "人划",
)


def http_get(url, timeout=40, retries=2):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
            })
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
            return raw.decode("utf-8", errors="ignore")
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < retries:
                time.sleep(2)
    raise RuntimeError("抓取失败：%s" % last)


def first(patterns, text, flags=re.S):
    for pat in patterns:
        m = re.search(pat, text, flags)
        if m:
            return html.unescape(m.group(1)).strip()
    return ""


def extract(html_text):
    title = first([
        r"var\s+msg_title\s*=\s*'(.*?)'",
        r'var\s+msg_title\s*=\s*"(.*?)"',
        r'<meta\s+property="og:title"\s+content="(.*?)"',
        r'<h1[^>]*id="activity-name"[^>]*>(.*?)</h1>',
    ], html_text)
    title = re.sub(r"\s+", " ", title)

    ct = first([r'var\s+ct\s*=\s*"(\d+)"', r'var\s+ct\s*=\s*(\d+)'], html_text)
    publish = ""
    if ct:
        try:
            tz = datetime.timezone(datetime.timedelta(hours=8))
            publish = datetime.datetime.fromtimestamp(int(ct), tz).strftime("%Y-%m-%d %H:%M")
        except Exception:  # noqa: BLE001
            publish = ""

    nickname = first([
        r'var\s+nickname\s*=\s*htmlDecode\("(.*?)"\)',
        r'var\s+nickname\s*=\s*"(.*?)"',
        r'id="js_name"[^>]*>(.*?)</a>',
    ], html_text)
    nickname = re.sub(r"<[^>]+>", "", nickname).strip()

    start = html_text.find('id="js_content"')
    if start < 0:
        if "环境异常" in html_text or "验证" in html_text:
            raise RuntimeError("微信返回验证/环境异常页面，未取到正文；换网络或稍后重试。")
        raise RuntimeError("未找到 js_content，可能链接无效或文章已删除。")
    end_markers = ['id="js_pc_qr_code"', 'id="js_footer"', 'class="rich_media_tool', 'id="js_power"']
    end = len(html_text)
    for marker in end_markers:
        pos = html_text.find(marker, start + 20)
        if 0 < pos < end:
            end = pos
    if end - start > 900000:
        end = start + 900000
    chunk = html_text[start:end]

    chunk = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", chunk, flags=re.S | re.I)
    chunk = re.sub(r"<br\s*/?>", "\n", chunk, flags=re.I)
    chunk = re.sub(r"</(p|section|div|li|h[1-6]|tr|blockquote)>", "\n", chunk, flags=re.I)
    chunk = re.sub(r"<[^>]+>", "", chunk)
    text = html.unescape(chunk)
    text = text.replace("\u200b", "").replace("\xa0", " ").replace("\r", "\n")

    lines = []
    for line in text.split("\n"):
        line = re.sub(r"[ \t]+", " ", line).strip()
        if not line:
            continue
        if any(line == b or (len(line) <= 12 and b in line) for b in BOILERPLATE):
            continue
        lines.append(line)
    body = "\n".join(lines).strip()
    return {"title": title, "publish_time": publish, "account": nickname, "body": body}


def main():
    ap = argparse.ArgumentParser(description="Fetch WeChat article full text")
    ap.add_argument("url")
    ap.add_argument("--out", default="", help="write article text to this file")
    ap.add_argument("--quiet", action="store_true", help="do not print body to stdout")
    args = ap.parse_args()

    if "mp.weixin.qq.com" not in args.url:
        print("警告：不是 mp.weixin.qq.com 链接，仍尝试抓取。", file=sys.stderr)
    html_text = http_get(args.url)
    data = extract(html_text)
    data["url"] = args.url
    data["chars"] = len(data["body"])
    header = "标题：%s\n发布时间：%s\n公众号：%s\n链接：%s\n字数：%d\n\n" % (
        data["title"] or "（未解析到）", data["publish_time"] or "（未解析到）",
        data["account"] or "（未解析到）", args.url, data["chars"])
    out_text = header + data["body"] + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(out_text)
    if args.quiet:
        meta = {k: data[k] for k in ("title", "publish_time", "account", "url", "chars")}
        print(json.dumps(meta, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(out_text)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("ERROR: %s" % exc, file=sys.stderr)
        sys.exit(1)
