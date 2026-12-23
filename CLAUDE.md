<!-- ryantey2003 · project rules for Claude Code -->
# Ryanzzy 成本库 · 加密网站（项目规则）

本仓库是**公开**的 GitHub Pages 网站：https://ryanzy21.github.io/ryanzzy-cost/ 。页面是单文件 `index.html`，打开时要输入密码，数据在浏览器里解密。网站主人 Ryan 不熟悉终端和 git，**跟他说话用中文，一次只给一个命令，说明做什么、看到什么算成功**。

三个库各一个网址：知识库 `ryanzzy-research`、贸易库 `ryanzzy-trade`、成本库（本仓库）。完整架构、同步流程和交接说明在私有仓库 `RyanZY21/smm-library_ryantey2003` 的 `CLAUDE.md`。

## 文件

| 路径 | 内容 |
|---|---|
| `index.html` | 整个网站：样式、解密、左侧目录（环节 → 产品）、总览、环节页、产品页、模型价格页、导出 Excel |
| `data/key_ryantey2003.json` | 用密码包好的数据钥匙和访客槽位，**和知识库同一份**（同一个密码、同一个 `kid`）；没有原始钥匙 |
| `data/cost_ryantey2003.enc` | 成本库全部数据：JSON → gzip → AES-GCM，由私有仓库 `tools/build_cost_lib_ryantey2003.py` 生成。**线上页面先读知识库仓库里的那份** `/ryanzzy-research/data/cost_ryantey2003.enc` 和 `/ryanzzy-research/data/key_ryantey2003.json`（每小时同步只推得了知识库仓库），读不到才用本仓库 `data/`（本地测试、首次同步前） |
| `tests/test_site_ryantey2003.py` | 浏览器测试，自带测试密码和测试数据，不碰 `data/` |
| `.github/workflows/site-test_ryantey2003.yml` | 每次推送自动跑测试 |

`data/` 由云端定时任务（工作日 18:07 那一轮同步）写入，**不要手改**。开工前先 `git pull`。

## 必须遵守

1. **这个仓库是公开的。** 只能放网页代码和加密后的数据。原始钥匙 `k`、明文、模型 xlsx、mirror.json 都不能提交到这里。提交前用 `git diff --cached` 看一眼。
2. **水印**：文件名和代码里带 `ryantey2003`，页面上看得见的文字里不出现（测试 `test_watermark`）。
3. **Ryan 让改的，直接上线**：测试全部 ok、确认没有钥匙和明文，就推送 `main`，然后告诉他改了什么。
4. **改完先跑测试**：`python3 -m unittest discover -s tests -v`。
5. **配色是蓝色**：浅色 + 午夜蓝两套，强调色深蓝 #1F4FA3 / 钢蓝 #8DB6FF，和知识库同一套变量；主题存在 `rz2003-theme`（三个库共用）。

## 页面

- 登录：和知识库同一个密码和访客密码。解锁后钥匙存进 `sessionStorage` 的 `rz2003-session-key`（本标签页有效），勾「记住」再存 `localStorage` 的 `rz2003-research-key`（和知识库共用）。三个库都在 ryanzy21.github.io 下，同一标签页里从一个库点到另一个库不用重输密码；`kid` 变了、访客槽位没了或过期就作废。
- 左侧：标志（副标题「光储 · 成本库」）、三个库的切换（知识库 / 贸易库 / 成本库，同一标签页打开）、目录（总览、模型用的 SMM 价格，光伏 / 储能各环节，点 › 展开该环节的产品）。
- 网址：`#/` 总览；`#/i` 模型用的 SMM 价格；`#/p/<环节>` 环节页（环节 id 用三个库共用的产品编号，见私有仓库 `dims/products_ryantey2003.json`）；`#/p/<环节>/<产品>` 产品页；`#/p/<环节>/<ISO3>` 是某产品到某国（到岸成本还没做，先显示环节页并链到贸易库同一产品 × 国家）。没有成本数据的产品（如 inverter）显示提示和知识库链接。
- 产品页由数据里的 `blocks` 拼成：`kpi`（数字卡，`live` 标「估算」）、`line`（走势图，日度 / 周度有 3 个月 / 6 个月 / 1 年 / 全部）、`break`（成本拆分表：价格、单耗、成本、来源，`a` = SMM 自动更新 / 否则「持稳」，`b` 小计，`k` 参数行，`bars` 时画占比条，多张 `tabs`）、`fall`（从硅料到组件售价的瀑布）、`table`（`link` 指向知识库财报 `#/f/c/<代码>`）。每块有「导出 Excel」，产品页有「整页导出 Excel」（`XL2003`，复制自知识库 index.html，两边一起改）。

### 改单耗（只在 Ryan 自己的密码登录时出现）

- 产品页「改单耗」：第一次输 MCP 管理页（`/admin`）的密码，换一个 180 天令牌存在本机 localStorage `rz2003-cost-edit`；结构表和硅片表里带 `ed` 的行，单耗（`ed.f = "q"`）或硅耗 g/片（`ed.f = "c"`，在成本列）变成输入框。
- 改完按回车或点别处：先记在本机 `rz2003-cost-queue`，再 POST 到 `https://ryanzzy-mcp.rtrtayj.workers.dev/cost/edits`（私有仓库 `mcp-server/src/cost.js`），存好就从本机队列删掉；没存上下次打开再存。
- 当场重算：Δ成本 = `ed.yv × ((新值 / ed.x0)^ed.e − 1)`，`ed.dp` 里每个格子（`id`，行、合计、本周估算）加 Δ × 系数；硅片利润率按 `mg` 重算。改过的格子标黄、写原值、可撤销（改回 `x0`），跟着变的数字带虚线。
- 已写进模型的改动（文档 `applied[地址]` ≥ 改动时间）不再显示为待写入。BC 主栅银、副栅银下面有提示：一般主栅约 30%、副栅约 70%，以及现在的合计和占比。
- 访客看不到按钮，也不取改动。

## 改动记录

- 2026-12-16：建站（Ryan：「我想分为好几个线上网址的」「成本库……建议用环节区分开，里面点开再是子项看具体产品」「要链接 SMM MCP，自动更新每个内容的价格，SMM 没有的，就先持稳也 OK」）。
- 2026-12-16：涨跌标颜色（Ryan：「涨价，跌价的内容，可以用点颜色标注一下，特别是那个联动的，以及底表模型」）：成本拆分表多一列「较 <上一交易日>」（行里的 `d`，块的 `dl`），涨的行左边红条、成本红字、▲ 红，跌的绿；表格块可带 `chg`（变化列号），周度编辑栏表是「本周 / 上周定稿 / 变化」；「模型用的 SMM 价格」加较上一日、较一周前。红涨绿跌和知识库一致。
- 2026-12-17：数据改从知识库仓库读：定时同步对本仓库没有推送权限（12-16 补跑时被拒），所以同步把成本数据写到 `ryanzzy-research/data/cost_ryantey2003.enc`，页面先读 `/ryanzzy-research/data/`（同源），失败才用本仓库 `data/`；钥匙也用知识库那份，访客密码一改就同步。测试 `test_reads_data_from_the_knowledge_repository`。
- 2026-12-23：单耗可以在页面上改（Ryan 自己登录时），存到 Cloudflare，页面当场重算，每个工作日 12:30 写进成本模型；测试 `test_edit_consumption`。
- 2026-12-23：现金成本放在完全成本旁边：数字卡 `cash`（本周估算下面一行），拆分表里的现金成本行带 `aid`（跟着它的完全成本一起随单耗改动变）。
