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

首次启动即可演示仓库内的 205 条课堂行情、40 条真实模型信号和两条年报问题。生成新信号、提新问题或为上传的材料生成向量时，需要百炼 API 和网络。复制配置模板，在本机 `.env` 的 `DASHSCOPE_API_KEY` 一栏填入自己的密钥，重启服务即可。

```powershell
Copy-Item .env.example .env
```

行情信号和年报答案直接调用 `qwen-plus`，检索向量直接调用 `text-embedding-v3`。API 调用在 Python 后端完成。区域端点可用 `DASHSCOPE_NATIVE_BASE_URL` 配置。更改模型会切换到独立的结果缓存。 [阿里云百炼 API 文档](https://help.aliyun.com/zh/model-studio/qwen-api-via-dashscope)

## 八分钟答辩演示

| 成员 | 打开的页面 | 现场完成的操作 |
| --- | --- | --- |
| 1　行情与采集 | 行情总览 | 将研究日期调到 2026-09-01，读出当日行情，说明日期排序、停牌和成交量单位。 |
| 2　因子与标签 | 因子分析 | 选择 RSI，检查 5、10、20 日窗口，解释为什么最后五个交易日暂时无法打标签。 |
| 3　模型与评测 | 模型信号 | 回看 9 月 1 日判“涨”的依据和后来实际为“平”的标签，展开 40 天评测和混淆矩阵。 |
| 4　交易与回测 | 策略回测 | 找到 9 月 2 日的首笔买入，调整单边费率，对照策略净值与买入持有。 |
| 5　年报与集成 | 年报问答 | 查询 2024 年末不良贷款率，打开第 22 页，再切换到询问 2026 年实际值的示例。 |

答辩包包含[可编辑的演示稿](docs/项目答辩.pptx)、[实践报告](docs/项目实践报告.docx)、[五人分工、讲稿和日志模板](docs/五人答辩与日志.md)以及[可用表格软件打开的实验结果](docs/results)。五周排期保存在[立项时的五人项目计划](docs/五人项目计划.docx)。各成员可在日志里记录自己实际完成的工作。

## 课堂代码怎样接入

`course/` 中的行情、清洗和因子脚本取自课堂工程 `aquant-rag`，问答分块与检索函数取自 `vue-fast-pro/rag_backend/main.py`。这两部分已经随仓库一起打包，运行系统只需克隆本仓库。

| 实践内容 | 仓库代码 | 复用与修改 |
| --- | --- | --- |
| 行情与清洗 | [akshare_base.py](course/akshare_base.py)、[eda_clean.py](course/eda_clean.py)、[refresh.py](review/refresh.py) | 沿用 AKShare 日线采集、字段清洗和收益计算，统一日期、手和元，增加 BaoStock 备用源及快照校验。 |
| 因子与标签 | [feat_base.py](course/feat_base.py)、[feat_slide.py](course/feat_slide.py)、[feat_label.py](course/feat_label.py) | 沿用 TA-Lib 19 项指标、滑窗统计及五日对数收益三分类。滚动统计增加按所选因子计算的入口。 |
| 模型信号 | [provider.py](review/provider.py)、[signals.py](review/signals.py)、[evaluate.py](review/evaluate.py) | 原方案的本地 LightGBM 环节按项目约定改为直接调用模型 API。请求仅传当日因子值及名称释义，首次有效响应入库。 |
| 年报问答 | [rag.py](course/rag.py)、[knowledge.py](review/knowledge.py) | 复用课堂 RAG 的文本切分、向量表示和余弦 Top-K 检索，按 PDF 页切分，加入披露日过滤、引用校验、可恢复入库。 |
| 研究界面与工具 | [app.py](app.py)、[api.py](review/api.py)、[research.py](review/research.py)、[mcp_server.py](review/mcp_server.py) | 组装 Streamlit、pyecharts、FastAPI 和 FastMCP，网页、HTTP 和 MCP 共用同一套行情、信号和回测逻辑。 |

## 如何解释实验结果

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

FastMCP 采用 stdio。在仓库根目录用项目虚拟环境执行 `python -m review.mcp_server`，或将该解释器、参数和项目工作目录填入 MCP 客户端。七个工具为 `get_snapshot`、`get_quote`、`get_factors`、`get_signal`、`get_evaluation`、`run_backtest`、`ask_report`。例如向 `get_quote` 传入 `{"day":"2026-09-01"}` 可查当天行情。
