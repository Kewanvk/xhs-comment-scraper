# XHS Comment Scraper

Playwright-based Xiaohongshu (RED) comment scraper. Uses a real Chromium browser with cookie persistence to bypass anti-scraping measures.

## Features

- Real browser with visible window (not headless)
- Cookie persistence — login once, reuse across sessions
- Batch scraping — multiple note URLs in one run
- Multi-fallback CSS selectors (survives XHS UI changes)
- Login validation + captcha/risk-page detection
- Smart scrolling targeting comment container
- Auto-expand nested replies
- Debug diagnostics on failure (screenshot + HTML dump)

## Setup

```bash
pip3 install playwright
python3 -m playwright install chromium
```

## Usage

```bash
# First time: login and save cookies
python3 xhs_scraper.py login

# Scrape comments from one or more notes
python3 xhs_scraper.py scrape "https://www.xiaohongshu.com/explore/..." -o ./output

# More scrolls for notes with many comments
python3 xhs_scraper.py scrape "https://..." --scrolls 20

# Batch
python3 xhs_scraper.py scrape "https://..." "https://..." "https://..."
```

## Output

- Per-note CSV files (`title.csv`) with user / content / time columns
- `summary.json` with all data in structured JSON
- Debug files on failure (`debug_*.png` + `debug_*.html`)

## As a Claude Code / Codex Skill

Copy `xhs-scraper.md` to `~/.claude/commands/` to use as `/xhs-scraper`.

## Notes

- Cookies are stored at `~/.xhs_state.json` (not tracked by git)
- Random delays between actions to mimic human behavior
- Don't scrape aggressively — respect rate limits
