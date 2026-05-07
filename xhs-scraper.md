---
description: "小红书评论区爬虫 — 用真实浏览器抓取任意笔记的评论数据（Playwright + cookie 复用）"
---

# XHS Comment Scraper

用 Playwright + Chromium 启动真实浏览器，抓取小红书笔记评论区数据。支持单篇或批量。

## 前置条件

- Python 3.10+
- `pip3 install playwright && python3 -m playwright install chromium`
- 脚本位置：`$HOME/微云同步助手(619012309)/同步盘/Claude Project/xhs-comment-scraper/xhs_scraper.py`

定义脚本路径变量（后续命令复用）：

```bash
XHS_SCRIPT="$HOME/微云同步助手(619012309)/同步盘/Claude Project/xhs-comment-scraper/xhs_scraper.py"
```

## 工序

### 1. 收集输入

向用户确认：
- **目标 URL**：一条或多条小红书笔记链接（`xiaohongshu.com/explore/...` 或 `xhslink.com/...`）
- **用途**：了解用户想拿评论数据做什么（分析、选题、用户画像等），后续步骤会用到
- **输出位置**：默认 `./xhs_output`，用户可指定

### 2. 检查登录态

```bash
test -f ~/.xhs_state.json && echo "登录态文件存在" || echo "需要登录"
```

如果不存在，告知用户需要执行交互式登录：

```bash
python3 "$XHS_SCRIPT" login
```

**这一步必须由用户手动执行**（需要在弹出的浏览器中登录小红书账号）。告知用户执行 `! python3 "$XHS_SCRIPT" login` 在当前终端运行。

登录完成后 cookie 保存在 `~/.xhs_state.json`，后续复用无需再登录。脚本启动时会自动验证 cookie 有效性，失效会触发重新登录。

### 3. 执行爬取

```bash
python3 "$XHS_SCRIPT" scrape <url1> [url2 ...] -o <output_dir> --scrolls 10
```

参数说明：
- `--scrolls`：滚动次数，默认 10。评论多的笔记可以加到 20-30
- `-o`：输出目录，默认 `./xhs_output`

脚本会启动可见 Chromium 浏览器窗口，自动：
1. 验证登录态（失效则触发重新登录）
2. 打开笔记页面，检测登录重定向 / 风控页
3. 定位评论容器，在容器内滚动加载
4. 点击"展开更多回复"加载嵌套回复
5. 用多套 CSS 选择器 fallback 提取评论

完成后输出：
- 每篇笔记一个 CSV（`笔记标题.csv`，含 user / content / time 三列）
- 一个汇总 `summary.json`（全部数据的结构化 JSON）
- 如果遇到选择器失效：自动保存 `debug_selectors.png` + `debug_selectors.html`

### 4. 数据交付

爬取完成后：
1. 读取 `summary.json`，向用户汇报：共几篇笔记、共几条评论、几个错误
2. 如果有 error 字段，检查 debug 截图定位原因
3. 根据用户的**用途**（第 1 步收集的），决定下一步：
   - **分析**：直接读取 CSV/JSON，按用户需求做分析（画像、情绪、高频词、需求提取等）
   - **存档**：确认输出位置，结束
   - **导入 NotebookLM**：引导用户把 CSV 上传到 NotebookLM notebook

### 5. 异常处理

| 场景 | 处理 |
|---|---|
| cookie 过期（页面跳登录） | 脚本自动检测并触发重新登录；如果仍失败，手动删除 `~/.xhs_state.json` 重来 |
| 评论区为空 | 检查 URL 是否正确、笔记是否限制评论。查看 debug 截图 |
| 选择器失效（有 block 但 0 条解析） | 查看 `debug_selectors.html` 的实际 DOM 结构，更新脚本中的 selector 常量 |
| 评论数远少于预期 | 增加 `--scrolls` 值重跑 |
| Playwright 未安装 | `pip3 install playwright && python3 -m playwright install chromium` |
| 脚本以 exit code 1 退出 | 有笔记爬取失败，查看 summary.json 中的 error 字段 |

## 注意事项

- 使用 Chromium（`headless=False`），UA 和浏览器引擎匹配，降低检测风险
- 每次滚动和鼠标移动都有随机延迟，模拟真人操作
- 滚动优先在评论容器内进行，连续 3 次无新评论自动停止
- CSS 选择器使用多级 fallback（适应小红书频繁改版）
- cookie 存在 home 目录（`~/.xhs_state.json`），不会被 git 追踪
- 不要短时间内大量爬取，合理使用
