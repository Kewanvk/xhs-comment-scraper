#!/usr/bin/env python3
"""
Xiaohongshu (RED) comment scraper — Playwright + real browser.

Usage:
    python3 xhs_scraper.py login                       # Save login cookies
    python3 xhs_scraper.py scrape <url> [url2 ...]     # Scrape comments
    python3 xhs_scraper.py scrape <url> -o out/        # Custom output dir
    python3 xhs_scraper.py scrape <url> --scrolls 20   # More scrolls = more comments
"""

import argparse
import csv
import json
import os
import random
import re
import sys
import time
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
except ImportError:
    print("playwright not installed. Run: pip3 install playwright && python3 -m playwright install webkit")
    sys.exit(1)

STATE_FILE = os.path.expanduser("~/.xhs_state.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
VIEWPORT = {"width": 1280, "height": 800}


def slugify(text: str, max_len: int = 60) -> str:
    text = re.sub(r"[^\w一-鿿-]", "_", text)
    return text[:max_len].strip("_")


def random_delay(lo: float = 0.8, hi: float = 2.0):
    time.sleep(random.uniform(lo, hi))


def do_login():
    with sync_playwright() as p:
        browser = p.webkit.launch(headless=False)
        ctx = browser.new_context(user_agent=UA, viewport=VIEWPORT)
        page = ctx.new_page()
        page.goto("https://www.xiaohongshu.com")
        input("\n👉 在弹出的浏览器中登录小红书，完成后回到终端按回车 ...")
        ctx.storage_state(path=STATE_FILE)
        print(f"✅ 登录态已保存 → {STATE_FILE}")
        browser.close()


def scrape_one(page, url: str, scroll_times: int = 10) -> dict:
    page.goto(url)
    page.wait_for_timeout(3000)

    title_el = page.locator("#detail-title").first
    title = title_el.inner_text() if title_el.count() else "untitled"

    for i in range(scroll_times):
        page.mouse.wheel(0, random.randint(1800, 3000))
        random_delay(1.0, 2.5)
        items = page.locator("div.comment-item")
        if items.count() > 3:
            box = items.nth(random.randint(0, min(4, items.count() - 1))).bounding_box()
            if box:
                page.mouse.move(box["x"] + random.randint(5, 30), box["y"] + random.randint(5, 15))
                random_delay(0.2, 0.5)

    blocks = page.locator("div.comment-item")
    count = blocks.count()
    comments = []
    for i in range(count):
        try:
            b = blocks.nth(i)
            user = b.locator(".user-nickname").inner_text()
            content = b.locator(".comment-content").inner_text()
            try:
                ts = b.locator(".time").inner_text()
            except Exception:
                ts = ""
            comments.append({"user": user, "content": content, "time": ts})
        except Exception:
            continue

    return {"url": url, "title": title, "count": len(comments), "comments": comments}


def do_scrape(urls: list[str], out_dir: str, scroll_times: int):
    if not os.path.exists(STATE_FILE):
        print("⚠️  未找到登录态，先执行登录 ...")
        do_login()

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.webkit.launch(headless=False)
        ctx = browser.new_context(storage_state=STATE_FILE, user_agent=UA, viewport=VIEWPORT)
        page = ctx.new_page()

        all_results = []
        for i, url in enumerate(urls, 1):
            print(f"\n[{i}/{len(urls)}] {url}")
            result = scrape_one(page, url, scroll_times)
            all_results.append(result)
            print(f"  📦 {result['count']} 条评论 — {result['title']}")

            slug = slugify(result["title"]) or f"note_{i}"
            csv_path = out / f"{slug}.csv"
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=["user", "content", "time"])
                w.writeheader()
                w.writerows(result["comments"])
            print(f"  💾 {csv_path}")

            if i < len(urls):
                random_delay(2.0, 5.0)

        summary_path = out / "summary.json"
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(all_results, f, ensure_ascii=False, indent=2)
        print(f"\n✅ 全部完成，汇总 → {summary_path}")

        total = sum(r["count"] for r in all_results)
        print(f"   共 {len(urls)} 篇笔记，{total} 条评论")

        browser.close()
    return all_results


def main():
    parser = argparse.ArgumentParser(description="Xiaohongshu comment scraper")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("login", help="Save login cookies")

    sp = sub.add_parser("scrape", help="Scrape comments from note URLs")
    sp.add_argument("urls", nargs="+", help="One or more XHS note URLs")
    sp.add_argument("-o", "--out", default="./xhs_output", help="Output directory")
    sp.add_argument("--scrolls", type=int, default=10, help="Scroll times per note (more = more comments)")

    args = parser.parse_args()
    if args.cmd == "login":
        do_login()
    elif args.cmd == "scrape":
        do_scrape(args.urls, args.out, args.scrolls)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
