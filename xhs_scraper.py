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
    print("playwright not installed. Run: pip3 install playwright && python3 -m playwright install chromium")
    sys.exit(1)

STATE_FILE = os.path.expanduser("~/.xhs_state.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
VIEWPORT = {"width": 1280, "height": 800}

TITLE_SELECTORS = ["#detail-title", ".note-content .title", ".title"]
COMMENT_BLOCK_SELECTORS = ["div.comment-item", ".comment-item-inner", "[class*='commentItem']"]
USER_SELECTORS = [".author-wrapper .name", ".user-nickname", ".author a"]
CONTENT_SELECTORS = [".comment-content", ".content", "[class*='content']"]
TIME_SELECTORS = [".time", ".date", "[class*='time']"]
COMMENT_CONTAINER_SELECTORS = [".comments-container", ".comment-list", "[class*='commentContainer']", "[class*='comment-list']"]


def slugify(text: str, max_len: int = 60) -> str:
    text = re.sub(r"[^\w一-鿿-]", "_", text)
    return text[:max_len].strip("_")


def random_delay(lo: float = 0.8, hi: float = 2.0):
    time.sleep(random.uniform(lo, hi))


def try_selectors(locator_parent, selectors: list[str]) -> str:
    for sel in selectors:
        try:
            el = locator_parent.locator(sel).first
            if el.count():
                text = el.inner_text().strip()
                if text:
                    return text
        except Exception:
            continue
    return ""


def find_comment_blocks(page, selectors: list[str]):
    for sel in selectors:
        blocks = page.locator(sel)
        if blocks.count() > 0:
            return blocks, sel
    return None, None


def is_logged_in(page) -> bool:
    login_indicators = page.locator("[class*='login-btn'], .login-container, [class*='LoginModal'], [class*='sign-in'], [class*='login-modal']")
    if login_indicators.count() > 0:
        return False
    positive_indicators = page.locator("[class*='user-info'], [class*='avatar'], [class*='sidebar-user'], [class*='user-name']")
    return positive_indicators.count() > 0


def normalize_url(url: str) -> str:
    url = url.strip()
    if not url.startswith("http"):
        url = "https://" + url
    return url


def do_login():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(user_agent=UA, viewport=VIEWPORT)
        page = ctx.new_page()
        page.goto("https://www.xiaohongshu.com")
        input("\n  在弹出的浏览器中登录小红书，完成后回到终端按回车 ...")
        ctx.storage_state(path=STATE_FILE)
        print(f"  登录态已保存 -> {STATE_FILE}")
        browser.close()


def validate_login(page) -> bool:
    page.goto("https://www.xiaohongshu.com")
    page.wait_for_timeout(3000)
    if not is_logged_in(page):
        print("  登录态已失效，需要重新登录")
        return False
    return True


def try_expand_replies(page):
    expand_selectors = [
        "[class*='expand']",
        "[class*='more-reply']",
        "text=展开更多",
        "text=查看更多回复",
        "text=展开",
    ]
    for sel in expand_selectors:
        try:
            btns = page.locator(sel)
            for i in range(min(btns.count(), 20)):
                try:
                    btn = btns.nth(i)
                    if btn.is_visible():
                        btn.click()
                        random_delay(0.5, 1.0)
                except Exception:
                    continue
        except Exception:
            continue


def scroll_comments(page, scroll_times: int):
    container = None
    for sel in COMMENT_CONTAINER_SELECTORS:
        try:
            el = page.locator(sel).first
            if el.count() and el.is_visible():
                container = el
                break
        except Exception:
            continue

    prev_count = 0
    stale_rounds = 0

    for i in range(scroll_times):
        if container:
            try:
                container.evaluate("el => el.scrollTop += 800")
            except Exception:
                page.mouse.wheel(0, random.randint(1800, 3000))
        else:
            page.mouse.wheel(0, random.randint(1800, 3000))

        random_delay(1.0, 2.5)

        blocks, _ = find_comment_blocks(page, COMMENT_BLOCK_SELECTORS)
        curr_count = blocks.count() if blocks else 0

        if curr_count == prev_count:
            stale_rounds += 1
            if stale_rounds >= 3:
                print(f"    连续 {stale_rounds} 次滚动无新评论，停止")
                break
        else:
            stale_rounds = 0
        prev_count = curr_count

        if blocks and blocks.count() > 3:
            try:
                idx = random.randint(0, min(4, blocks.count() - 1))
                box = blocks.nth(idx).bounding_box()
                if box:
                    page.mouse.move(box["x"] + random.randint(5, 30), box["y"] + random.randint(5, 15))
                    random_delay(0.2, 0.5)
            except Exception:
                pass


def scrape_one(page, url: str, out_dir: Path, scroll_times: int = 10) -> dict:
    url = normalize_url(url)
    page.goto(url)
    page.wait_for_timeout(3000)

    current_url = page.url
    if "login" in current_url or "passport" in current_url:
        return {"url": url, "title": "LOGIN_REDIRECT", "count": 0, "comments": [], "error": "redirected to login page — cookie expired"}

    risk_indicators = page.locator("[class*='captcha'], [class*='verify'], [class*='risk'], [class*='slider'], [class*='blocked'], [class*='anti-spam']")
    if risk_indicators.count() > 0:
        debug_path = out_dir / "debug_risk_page.png"
        page.screenshot(path=str(debug_path))
        return {"url": url, "title": "RISK_PAGE", "count": 0, "comments": [], "error": f"captcha/risk-control page detected. Debug: {debug_path}"}

    title = try_selectors(page, TITLE_SELECTORS) or "untitled"

    scroll_comments(page, scroll_times)
    try_expand_replies(page)

    blocks, matched_sel = find_comment_blocks(page, COMMENT_BLOCK_SELECTORS)
    if not blocks or blocks.count() == 0:
        debug_path = out_dir / "debug_no_comments.png"
        page.screenshot(path=str(debug_path))
        html_path = out_dir / "debug_no_comments.html"
        html_path.write_text(page.content(), encoding="utf-8")
        return {"url": url, "title": title, "count": 0, "comments": [], "error": f"no comment blocks found (tried {COMMENT_BLOCK_SELECTORS}). Debug saved: {debug_path}"}

    count = blocks.count()
    comments = []
    parse_failures = 0

    for i in range(count):
        b = blocks.nth(i)
        user = try_selectors(b, USER_SELECTORS)
        content = try_selectors(b, CONTENT_SELECTORS)

        if not user and not content:
            parse_failures += 1
            continue

        ts = try_selectors(b, TIME_SELECTORS)
        comments.append({"user": user or "(unknown)", "content": content or "(empty)", "time": ts})

    if len(comments) == 0 and count > 0:
        debug_path = out_dir / "debug_selectors.png"
        page.screenshot(path=str(debug_path))
        html_path = out_dir / "debug_selectors.html"
        html_path.write_text(page.content(), encoding="utf-8")
        return {"url": url, "title": title, "count": 0, "comments": [],
                "error": f"found {count} comment blocks via '{matched_sel}' but parsed 0 comments — selectors likely stale. Debug saved: {debug_path}"}

    if parse_failures > 0:
        print(f"    {parse_failures}/{count} comment blocks failed to parse")

    return {"url": url, "title": title, "count": len(comments), "comments": comments}


def do_scrape(urls: list[str], out_dir: str, scroll_times: int):
    if not os.path.exists(STATE_FILE):
        print("  未找到登录态，先执行登录 ...")
        do_login()

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(storage_state=STATE_FILE, user_agent=UA, viewport=VIEWPORT)
        page = ctx.new_page()

        if not validate_login(page):
            browser.close()
            if os.path.exists(STATE_FILE):
                os.remove(STATE_FILE)
            do_login()
            browser = p.chromium.launch(headless=False)
            ctx = browser.new_context(storage_state=STATE_FILE, user_agent=UA, viewport=VIEWPORT)
            page = ctx.new_page()

        all_results = []
        for i, url in enumerate(urls, 1):
            print(f"\n[{i}/{len(urls)}] {url}")
            result = scrape_one(page, url, out, scroll_times)

            if result.get("error"):
                print(f"  ERROR: {result['error']}")
                if result["title"] == "LOGIN_REDIRECT":
                    print("  login redirect detected — stopping")
                    break
            else:
                print(f"  {result['count']} comments — {result['title']}")

            all_results.append(result)

            if result["count"] > 0:
                slug = slugify(result["title"]) or f"note_{i}"
                csv_path = out / f"{slug}.csv"
                with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.DictWriter(f, fieldnames=["user", "content", "time"])
                    w.writeheader()
                    w.writerows(result["comments"])
                print(f"  -> {csv_path}")

            if i < len(urls):
                random_delay(2.0, 5.0)

        summary_path = out / "summary.json"
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(all_results, f, ensure_ascii=False, indent=2)

        total = sum(r["count"] for r in all_results)
        errors = sum(1 for r in all_results if r.get("error"))
        print(f"\n  Done: {len(urls)} notes, {total} comments, {errors} errors")
        print(f"  Summary -> {summary_path}")

        browser.close()

    if errors > 0:
        sys.exit(1)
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
