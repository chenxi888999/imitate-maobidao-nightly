# 模仿喵比叨写作

> Maobidao-Style Finance Nightly · v1.0.0

抓取大V公众号原文全文并核验当日行情，按猫笔刀式悬念标题、生活开场、`……` 分段、AI 声明与固定收尾写成财经夜报，附数据留档和推荐跟踪档案。

WorkBuddy 技能市场页：https://www.workbuddy.cn/share/asset?shareCode=kuV5cWqCGLRIlhGgXasRC7&sig=7brac3CnC7jDUn_6

![icon](https://openplatform-cdn.codebuddy.cn/open/static/images/1786973212056_10qf4g.png)

## 安装

方式一：直接把本仓库复制到 WorkBuddy 用户技能目录。

```bash
git clone <本仓库地址> ~/.workbuddy/skills/imitate-maobidao-nightly
```

方式二：下载发布包 `模仿喵比叨写作-v1.0.0（wb）.zip`，解压到 `~/.workbuddy/skills/imitate-maobidao-nightly/`。

## 目录

| 路径 | 用途 |
|---|---|
| `SKILL.md` | 技能入口、硬规矩与执行流程 |
| `references/style-guide.md` | 文风细则、禁用项、语气校准 |
| `references/echo-playbook.md` | 呼应大V当晚原文的优先级与手法 |
| `references/data-verification.md` | 行情接口、双源质控、占位与伪平盘识别 |
| `scripts/fetch_wx_article.py` | 微信原文抓取（绕代理、提取标题与正文） |
| `scripts/fetch_quotes.py` | 腾讯/新浪逐码实取行情 |
| `scripts/append_archive.py` | CRLF 感知插入推荐跟踪档案 |
| `scripts/style_check.py` | 成稿文风自动检查 |
| `templates/` | 配置、夜报、数据留档、跟踪行四套模板 |
| 图标见上方外链 | WorkBuddy 市场官方 512×512 技能图标 |

## 快速开始

1. 复制 `templates/config.template.md` 为项目内的 `夜报配置.md`，填公众号署名、持仓纪律、档案目录。
2. 抓原文全文：`python scripts/fetch_wx_article.py "<微信文章直链>" --out article.txt`
3. 实取行情：`python scripts/fetch_quotes.py sh000001 sz399001 hk00883 --sina hf_OIL rt_hk00883 --out quotes.json`
4. 按 `SKILL.md` 成稿，用 `scripts/style_check.py` 检查，交付 md。
5. 用 `scripts/append_archive.py` 将当日 4 行写入 `推荐跟踪档案.md`。

## 硬规矩

1. 先读原文全文再动笔，读不到就如实降级标注。
2. 数字必须实取，禁止搜索摘要充当行情；取不到留空不编。
3. 2–5 字悬念标题、生活/童年开场、`……` 分段、无小标题/表格/emoji、结尾「今晚就这些吧，发了发了。」+ AI 声明。
4. 化用不搬运，持仓如实，两源分歧全列。
5. 只交付 md，不默认部署网页。

## 免责声明

本技能用于个人公众号写作辅助，模仿文风不搬运原文；生成内容含 AI 声明，不构成任何投资建议。
