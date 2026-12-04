# A 股信号复盘与年报问答

东北林业大学奥林学院工程应用实践项目。选择一个交易日，可以查看平安银行（000001.SZ）的行情和 19 项课堂因子，检查通义千问对未来五个交易日的判断，再追踪这条判断产生的模拟成交。年报问答支持从答案跳到披露原文的 PDF 页。

![运行中的行情总览](docs/行情总览.png)

## 在本机运行

已在 Windows 64 位、Python 3.10.11 下完成安装和端到端验证。在有仓库访问权的终端执行以下 PowerShell 命令。

```powershell
git clone https://github.com/BW-holmes/aquant-review.git
cd aquant-review
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

打开 [本机复盘台](http://127.0.0.1:8501)。后端同时提供 [FastAPI 交互文档](http://127.0.0.1:8000/docs)。在启动终端按 Ctrl+C 可关闭两个服务。端口已占用时可运行 `python run.py --port 8502 --api-port 8001`。下文的 `python` 均指项目虚拟环境的解释器。macOS / Linux 的虚拟环境解释器路径为 `.venv/bin/python`。

打开首页选择「注册」，设置用户名和密码。注册成功会回到课堂 Vue 登录页，用刚注册的账号进入复盘台。新账号为观察员，可直接回放 205 个交易日的行情、40 条真实模型信号和两个年报示例。已有项目更新后，也要在原虚拟环境中再执行上面的依赖安装命令。首次启动会在原 SQLite 数据库中新建账号表和会话表。

研究员和管理员现场生成信号、提新问题或上传材料时需要百炼 API 和网络。首次配置时复制模板，在本机 `.env` 的 `DASHSCOPE_API_KEY` 一栏填入自己的密钥，再重启服务。已有 `.env` 的电脑直接编辑该文件。

```powershell
Copy-Item .env.example .env
```

行情信号和年报答案直接调用 `qwen-plus`，检索向量直接调用 `text-embedding-v3`。API 调用在 Python 后端完成。区域端点可用 `DASHSCOPE_NATIVE_BASE_URL` 配置。更改模型会切换到独立的结果缓存。 [阿里云百炼 API 文档](https://help.aliyun.com/zh/model-studio/qwen-api-via-dashscope)

## 登录、角色与管理员

演示电脑的负责人在项目文件夹的 PowerShell 中初始化首位管理员。使用一个尚未注册的用户名，按提示输入两次自选密码。每个运行目录只需初始化一次。

```powershell
.\.venv\Scripts\python.exe -m review.auth init-admin teamadmin
```

组员先在同一实例注册。管理员登录后打开「账号管理」，选择账号及目标角色并保存。角色变化会注销该账号现有的所有会话，用户重新登录后获得新权限。系统始终保留至少一名管理员。组员分别在自己的电脑启动时，各自维护本机的账号库。

| 操作 | 观察员 | 研究员 | 管理员 |
| --- | --- | --- | --- |
| 浏览行情与因子、回放信号与已存问答、调整回测费率、读取共享材料 | 可用 | 可用 | 可用 |
| 生成新信号或新回答、重新调用模型、上传文档并生成向量 | 需提权 | 可用 | 可用 |
| 查看账户列表、分配角色 | 需提权 | 需提权 | 可用 |

账号密码使用课堂 `pwdlib` 的 Argon2id 哈希保存。登录返回有效期 8 小时的随机会话令牌，数据库只保存令牌摘要。网页将令牌保存在当前 Streamlit 会话中，退出后该令牌立即失效。后台逐次核对会话和角色。所有登录用户共享这个实例的研究材料。信号或问答的缓存未命中时，观察员请求会在调用模型前返回 403。

直接使用 FastAPI 时，通过 `POST /auth/login` 获取 `access_token`，在交互文档的 **Authorize** 中填入该值。业务接口使用 `Authorization: Bearer <token>`。账号注册、登录和健康检查可匿名访问。账号数据库和密钥保存在运行者的电脑上。

## 八分钟答辩演示

| 成员 | 打开的页面 | 现场完成的操作 |
| --- | --- | --- |
| A　组长、行情与注册 | 登录、行情总览 | 展示新用户的观察员身份，选 2026-09-01，核对收盘 11.67 元和行情快照。 |
| B　因子、标签与登录 | 因子分析 | 查看 RSI 及五日标签，解释会话签发、到期和退出。 |
| C　模型与调用权限 | 模型信号 | 对照观察员与研究员的调用权限，展示 18/40 和 27/40。 |
| D　回测与 MCP | 策略回测 | 核对首笔成交、费用和买入持有对照，说明工具调用如何验证会话。 |
| E　年报与角色管理 | 年报问答、账号管理 | 回放两道年报问题，核对原文第 22 页，演示授予或收回研究权限。 |

答辩包包含[可编辑的演示稿](docs/项目答辩.pptx)、[实践报告](docs/项目实践报告.docx)、[五人分工、讲稿和日志模板](docs/五人答辩与日志.md)以及[可用表格软件打开的实验结果](docs/results)。五周排期保存在[立项时的五人项目计划](docs/五人项目计划.docx)。各成员可在日志里记录自己实际完成的工作。

## 课堂代码怎样接入

`course/` 中的行情、清洗和因子脚本取自课堂工程 `aquant-rag`，问答分块与检索函数取自 `vue-fast-pro/rag_backend/main.py`。网页使用课堂的三个 Vue 组件。首页加载 [Login.vue](vue-by-vite/src/views/Login.vue) 和 [Register.vue](vue-by-vite/src/views/Register.vue)，工作区的「年报问答」加载 [RagChat.vue](vue-by-vite/src/views/RagChat.vue)。行情、因子、信号和回测图表由 Streamlit 与 pyecharts 展示。

仓库已包含构建好的网页。组员用上面的 Python 命令即可启动。修改 Vue 源码时，在 `vue-by-vite` 目录执行 `npm ci` 和 `npm run build`，把源码和更新后的 `dist/` 一同提交。

| 实践内容 | 仓库代码 | 复用与修改 |
| --- | --- | --- |
| 注册、登录与权限 | [注册页](vue-by-vite/src/views/Register.vue)、[登录页](vue-by-vite/src/views/Login.vue)、[账号与会话](review/auth.py) | 直接改编 register-demo 的注册组件和 vue-fast-pro 的登录组件，保留 Element Plus 表单、两次密码校验、Axios 提交。后端复用课堂的 SQLite 查询与密码哈希，增加会话和三种角色。 |
| 行情与清洗 | [akshare_base.py](course/akshare_base.py)、[eda_clean.py](course/eda_clean.py)、[refresh.py](review/refresh.py) | 沿用 AKShare 日线采集、字段清洗和收益计算，统一日期、手和元，增加 BaoStock 备用源及快照校验。 |
| 因子与标签 | [feat_base.py](course/feat_base.py)、[feat_slide.py](course/feat_slide.py)、[feat_label.py](course/feat_label.py) | 沿用 TA-Lib 19 项指标、滑窗统计及五日对数收益三分类。滚动统计增加按所选因子计算的入口。 |
| 模型信号 | [provider.py](review/provider.py)、[signals.py](review/signals.py)、[evaluate.py](review/evaluate.py) | 原方案的本地 LightGBM 环节按项目约定改为直接调用模型 API。请求仅传当日因子值及名称释义，首次有效响应入库。 |
| 年报问答 | [课堂问答页](vue-by-vite/src/views/RagChat.vue)、[rag.py](course/rag.py)、[knowledge.py](review/knowledge.py) | 复用 vue-fast-pro 的手动上传、提问和答案组件及后端分块、向量和余弦检索。在请求中补入研究日期与会话，回答可按引用页码打开原文。 |
| 研究界面与工具 | [app.py](app.py)、[api.py](review/api.py)、[research.py](review/research.py)、[mcp_server.py](review/mcp_server.py) | 组装 Streamlit、pyecharts、FastAPI 和 FastMCP，网页、HTTP 和 MCP 共用同一套行情、信号和回测逻辑。 |

## 如何解释实验结果

要调整预测口径，修改 `course/config.py` 中的 `PREDICT_N_DAYS`（后续交易日数）和 `LABEL_THRESH`（对数收益阈值），然后重新启动项目。标签、可知日期、模型提示词和页面将使用同一组参数。已保存的信号按口径分别回放，改回原参数后仍可查看原记录。下面的数字来自默认五日、±0.02 的课堂快照。

选取快照中最近 40 个指标齐全且已知第五日收盘价的交易日。信号日为 2026-09-01 至 2026-11-03。标签以 `ln(第五个后续交易日收盘价 / 当日收盘价)` 为准，大于 0.02 为“涨”，小于 −0.02 为“跌”，其余为“平”。真实标签数量分别为 9、27、4。模型在 2026-11-28 对历史数据生成判断，属于历史回放。

| 相同的 40 个交易日 | 判对天数 | 准确率 | Macro-F1 |
| --- | ---: | ---: | ---: |
| 通义千问 API | 18 | 45.00% | 0.231 |
| 每天预测“平” | 27 | 67.50% | 0.269 |

模型判对的 18 天全部属于“平”。它在这个窗口的准确率和 Macro-F1 都低于基线。窗口只覆盖一只股票，连续日期的五日标签彼此重叠，不能把 40 个日期当作 40 次独立实验。模型只收到数值与因子释义，其文字理由仍需与实际输入核对。

模拟策略每天收盘读信号，下一交易日开盘执行。“涨”持股，“平”或“跌”空仓，缺少信号延续前一仓位。初始净值为 1，买卖各收 10 个基点（0.10%），允许按比例持股，期末按收盘价估值。2026-11-04 结束时共 15 笔成交，策略净收益 **−8.93%**，最大回撤 **8.93%**。同期开盘买入持有 **+0.50%**。该模拟未建模整手约束、滑点与涨跌停无法成交的情形。 [逐日评测](docs/results/evaluation.csv) · [净值](docs/results/nav.csv) · [成交](docs/results/trades.csv) · [快照及指标](docs/results/summary.json)

## 年报来源与演示问题

默认知识库含 2025-03-15 披露的平安银行 2024 年年报中三个事实摘录。PDF 第 22 页（印刷页 21）第 2.5.2 节列出 2024 年末不良贷款率 **1.06%**。输入“平安银行2024年末的不良贷款率是多少？”即可复核。输入“这份2024年年报披露的2026年末实际不良贷款率是多少？”会得到“材料中未找到依据。”在网页中也可选用上述两个示例。 [年报原文第 22 页](https://static.cninfo.com.cn/finalpage/2025-03-15/1222806505.PDF#page=22)

在年报页上传 PDF 或 UTF-8 TXT，并填写披露日期，可检索新资料。扫描 PDF 需先做文字识别。上传内容保存在本机运行目录，生成向量时向百炼发送文档片段，提问时发送问题与检索命中的片段。研究日期早于披露日时，系统不使用该材料。

## 复现实验与开发

```powershell
python -m unittest discover -s tests -v
python -m review.evaluate
python -m review.export
```

评测命令打印覆盖数、两个模型指标和混淆矩阵。导出命令生成摘要、评测、净值、成交四个文件，默认保存于 `.runtime/exports`。需要另选费率时可运行 `python -m review.export .runtime/fee20 --fee-bps 20`。界面和测试均支持无密钥回放。

要在**独立的运行目录**试验新快照，在 PowerShell 中执行以下命令。刷新先尝试 AKShare，失败时尝试 BaoStock，成功计算因子后才替换本地快照。刷新后的数据按新的快照指纹匹配信号。它可能与课堂快照存在差异。

```powershell
$env:AQUANT_RUNTIME_DIR = ".runtime/experiment"
python -m review.refresh 2026-01-05 2026-11-10
python -m review.evaluate --fill
python -m review.export .runtime/experiment/results
```

`--fill` 会向 API 请求该模型和快照下缺失的日期，最多 40 天，可中断续跑。直接关闭这个终端并在新终端启动，就会回到默认运行目录。`data/demo/` 内的信号和两个问答来自实际 API 响应，附有模型名和记录时间。

FastMCP 采用 stdio，使用和网页相同的本机账号库。用自己的注册用户名替换下例的 `reader`。在本机终端输入隐藏的密码，令牌通过环境变量交给 MCP 进程。使用独立 MCP 客户端时，配置相同的工作目录、运行目录和 `AQUANT_MCP_TOKEN`。到期或改权后重新签发。

```powershell
$env:AQUANT_MCP_TOKEN = .\.venv\Scripts\python.exe -m review.auth mcp-token reader
.\.venv\Scripts\python.exe -m review.mcp_server
```

七个工具为 `get_snapshot`、`get_quote`、`get_factors`、`get_signal`、`get_evaluation`、`run_backtest`、`ask_report`。每次调用都会验证会话。例如向 `get_quote` 传入 `{"day":"2026-09-01"}` 可查当天行情。直接操作本机数据库或运行维护脚本属于操作系统用户权限范围。
