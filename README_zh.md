# zero-to-trade

**不靠平台流量，按采购信号找客户：对的事件 + 对的人，数据只在你本地。**

[![CI](https://github.com/Lukus6/zero-to-trade/actions/workflows/ci.yml/badge.svg)](https://github.com/Lukus6/zero-to-trade/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

**[打开信号找客工具箱](https://lukus6.github.io/zero-to-trade/signal.html)**——按信号找客人、背调分级、生成首触话术、关税雷达、报价防亏。免安装，手机点开就玩，不上传任何数据。

**[打开 AI 外贸工作台](https://lukus6.github.io/zero-to-trade/)**——报价、装柜、询盘检查、客户跟进。客户数据只存在你自己浏览器的 localStorage 里。

![信号找客工具箱](docs/screenshots/signal-mobile.png)

平台卖的是流量：等询盘，或者花钱买曝光，客户数据还留在平台服务器上。这个仓库反过来干：谁刚开了新店、扩了仓、招了采购，谁就在采购窗口里——找到事件、验明决策人，赶在平台竞价开始前先触达。再用同一套本地工具报价、装柜、跟进。

我在做卡车胎出口，这个仓库是我把日常活做成的工具。

里面有什么：

- **信号找客工具箱（网页）**——信号排序客户卡（事件+日期+证据、决策人、匹配分、首触渠道），点进去就是 A/B/C/D 背调分级卡，首触话术引用事件、绝不第一条报价，外加关税雷达和报价防亏。
- **工作台（网页）**——EXW 到 CIF 报价、装柜、规格对照、HS 编码、询盘检查、买家排序，带轻量客户跟进（今日待跟进、销售漏斗），还有一张看各国客户分布的世界地图。
- **命令行（Python，只用标准库）**——同样的活做成命令：`signal`、`match`、`inquiry`、`quote`、`load`、`hs`、`pi`、`size`，外加一层按客户阶段排下一步的 Agent，护栏写死。
- **行业洞察**——[轮胎外贸判断记录](insights/README.md)，每期带日期，过期结论标注失效。最新一期 **2026-12-19 第一期**：量增价跌、门在关、钱被谁赚走，出海五阶与 AI 时代，系统战代替价格战。

## 这个仓库能证明什么

给用人方快速扫的：下面每条都指向仓库里的代码、测试或能真跑的评测，
不是指向一段自我描述。

| 能力 | 证据 |
|---|---|
| 带硬护栏的 AI Agent | [`tradekit/agent.py`](tradekit/agent.py)：模型提案先过六条业务硬规则才执行，被拦的提案带字段级判定差；[`eval/agent_exam.py`](eval/agent_exam.py) 16 个场景打分（纯规则 16/16，脚本 mock 单独 11/16，加护栏 15/16） |
| 会真失败的评测 | [`eval/run_eval.py --check`](eval/run_eval.py) 给买家匹配（规则版 P@5 1.00、nDCG@10 0.964，对照 BM25 0.70/0.708）和询盘抽取（precision 1.00、recall 0.99）设了下限，低于下限直接报错；局限写在数字旁边 |
| 可解释评分、双实现对拍 | [`tradekit/signals.py`](tradekit/signals.py) 与 [`docs/signal.html`](docs/signal.html) 里的 JS 移植版，在 146 个生成用例上逐项一致（[`tests/test_signal_parity.py`](tests/test_signal_parity.py)）；[`eval/signal_eval.py`](eval/signal_eval.py) 查确定性、衰减单调性、消融和权重敏感性 |
| MCP / 接口设计 | [`tradekit/mcp.py`](tradekit/mcp.py)：只读工具、参数内联 JSON 不给文件路径（服务器读不了磁盘）、参数校验、`--self-check` 自检 |
| 从真业务长出来的领域建模 | 证书硬门槛、CIF 按 110% 投保的除法、装柜几何用历史装柜校准、首触绝不报价（每条判断和代价写在 [`ARCHITECTURE.md`](ARCHITECTURE.md)） |
| 工程习惯 | 197 项测试、CI 跑 Python 3.10-3.13、只用标准库的导入检查、真实邮箱/手机号隐私扫描、每条命令都有 `--json` 和退出码约定 |

架构与设计取舍：[ARCHITECTURE.md](ARCHITECTURE.md)。
开发说明：[CONTRIBUTING.md](CONTRIBUTING.md)。

代码是 AI 写的，我负责定规则和验收——证书是硬门槛、保险按 110% 投保、金额现算不抄数，这些判断来自业务，不来自模型。评测数字的局限都写在下面。

`data/` 里的示例数据都是编的，公司名是虚构的，所有地址都以 `.example` 结尾。截图用的也是虚构数据。

需要 Python 3.10+，只用标准库，不联网。克隆下来就能跑。

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

也可以安装，装完多一个 `tradekit` 命令：

    pip install .
    tradekit --help

## signal：按采购信号找客人

两件事同时成立才值得首触：近 90 天有打开采购窗口的事件（新店、扩仓、招采购、代理变动、车队扩张，带证据和日期），并且决策人具名、身份验明。评分是写死的规则，每一分都能说清来历；证书不齐直接排除，价格再低也没用。

    $ python -m tradekit signal data/signals.example.json --draft
     1.  97  Sahel Truck Parts Ltd (Nigeria) via WhatsApp
          new branch 17d ago (+27); decision maker named: Purchasing
          Manager (+25); identity verified (+10); category fit (+20);
          target market (+15)
    ...
    filtered out: Desert Route Trading (needs SASO)

首触草稿引用事件、只确认品类、要 WhatsApp，第一条绝不报价——没规格的价只会被拿去比价。网页版把找客人→背调→话术串成一条链：[lukus6.github.io/zero-to-trade/signal.html](https://lukus6.github.io/zero-to-trade/signal.html)。

## match：按你的公司给买家排序

用一个 JSON 文件描述你的公司（品类、规格、已有认证、目标市场、起订量、月产能、价格档），再给它一份买家名单。

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

认证是硬门槛。买家要 SONCAP 或 INMETRO 而你没有，就直接排除并打印原因，这种情况价格再低也没用。结尾还会按原因汇总排除数（`category mismatch x5, needs SASO x1, ...`）：十家都卡在同一张证上，和十家品类不对，是两个问题，解法也不同。

联系方式只有带来源（公司官网、展商名录）时才显示。标记为个人信息的、没有来源的、从 GitHub 拿来的，一律丢掉。工具本身不爬数据，买家名单要你自己准备。

`--mode rules`（默认）用结构化字段。另外还有 `--mode bm25` 和 `--mode hybrid`；下面的评测说明纯文本搜索更差，所以它们只是对照组，不是推荐用法。

软分权重（目标市场 25、规格重合 30、起订量 10、产能 10、价格档 15、客户类型 10）是手定的默认值。如果你留了标好成交/没成交的历史客户，`--history history.json` 会先用这份记录重拟合权重再排序：一个往默认值拉的小型逻辑回归，历史太薄时摆不动名单。硬门槛不动，被门槛排除的行不参与训练；可用行少于 20 时保留默认值并说明原因。运行会打印默认与学出权重的 5 折交叉验证 AUC，测的是拟合没见过的行；`--weights-out` 保存学出的权重，`--weights` 以后复用。`data/history.example.json` 是一份虚构的 60 行历史，可以先拿它试；`eval/weights_eval.py` 在合成人群上验这个机制（细节和边界见 eval/RESULTS.md）。

## dedupe：同一家客户，不同写法

从展会、名录、邮箱里攒的客户名单，同一家公司常出现两三次：一处带公司后缀，一处标点不同，还有商号和注册名并排。拿这种名单排序会重复计数，建联还可能给同一家发两次。

    $ python -m tradekit dedupe buyers.json --out buyers.clean.json
    30 records in, 30 buyers out, 0 duplicate group(s) merged

合并条件卡得很死：邮箱域名相同、电话相同、去掉法律后缀和标点后名字完全一致、或同国家名字高度相似。同名不同国家不只凭名字合并，+000 0000 0000 这类占位号码不算身份，同一个电话被三家以上不同名字的记录共用时算总机、不算一家。合并时列表字段取并集，其他写法留作 `aliases`，国家、类型、价格带对不上的地方打印出来让人定，不悄悄覆盖。`eval/dedup_eval.py` 用 24 对手工标注的合成样本打分（2026-12-21 精确率 1.00、召回率 1.00）；样本是编的，只能说明规则按写的那样跑，不是真实名单上的准确率。

## inquiry：买家问了什么，还缺什么

    $ echo "hi, price for 12R22.5 one container to Lagos" | python -m tradekit inquiry
    score 70/100
      sizes      12R22.5
      quantity   1x container
      port       Lagos
    missing: incoterm, payment, lead_time

    Hi there,

    Thanks for the inquiry. To get you an exact price I need a few details:
    1. Do you want the price FOB China or CIF/CFR to your port?
    2. What payment terms do you normally use (for example 30% T/T deposit, balance against B/L copy)?
    3. When do you need the goods shipped?

规格、数量、目的港三件套不全就报价，报了也是白报，还容易被拿去比价。所以工具先查这三样，缺什么就把要问的话写好。

它能看懂买家平时的写法：`3 x 40 HC`、`CNF`、`LC at sight`、`TT 30/70`、`315/80 r22.5`、规格后面的载重指数（`152/148M`、`160K`），还有买家点名的认证（SONCAP、INMETRO、GCC、SASO、ECE/E-mark、DOT 等），认证名和 `match` 硬门槛用的是同一套写法。"22.5 tires" 不会被当成数量。

加 `--profile data/profile.example.json` 还会把买家点名的认证和你 profile 里有的认证对一遍，缺哪个在报价前就打印出来，免得给进不去的市场白报价；`--json` 里对应字段是 `certificate_gap`。

## quote：从 EXW 算到 CIF，以及还价后还剩多少利润

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

内陆运费、港杂和海运费是整票钱，要按数量分摊到每条。CIF 按货值的 110% 投保，因为这是 CIF 下卖方最少要保的数，多出的一成是买家的预期利润：`CIF = CFR / (1 - 1.1 * rate)`。这是除法不是加法，算错了保险就不够。

买家还价到 CIF 135，单位成本 104，这单还值不值得做？

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

反过来问也行：CIF 120 这个价，至少卖多少条才不亏？

    $ python -m tradekit quote --offer 120 --term CIF --cost 100 --breakeven --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    breakeven 254 pcs at 120.0 CIF: fixed 4970.0, contribution 19.6/pc, profit at that qty 9.42

如果还价低于单位成本加保险，它会直接说多少条都回不了本，因为卖得
越多亏得越多。三种模式都支持 `--json`，和其它命令一样，脚本可以直接
读阶梯价、还价利润或盈亏平衡量，不用解析打印出来的那一行。

## load：一个柜装多少条

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

这里分两步。先按轮胎的断面宽和外径做几何计算：平放叠摞或者竖排，哪种装得多取哪种。实际装柜时轮胎会互相套着装，比几何数多不少，所以如果给它一份历史装柜记录，它会取实际数和几何数之比的中位数（优先同规格，没有就用同柜型）乘上去。没有历史记录时会明确提示。最后再按集装箱载重核对重量；
重量是卡点时，会同时报体积能装多少条、载重最多多少条、要减掉多少条，
不只给减完的数。

公制规格直接从规格字符串算。`12R22.5`、`12.00R20` 这类英制规格查 `tradekit/sizes.py` 里的一张小表，缺的自己加。

## pi：形式发票

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

生成一个独立的 HTML 文件，任何浏览器都能打开，也能直接打印成干净的 PDF。每行金额和定金都按数量和单价重新算，不照抄输入里的数。

## hs：报关填哪个 HS 编码

    $ python -m tradekit hs "new truck tyre 315/80R22.5"
      401120  new pneumatic tyres, of a kind used on buses or lorries  [high]

按一句话描述给 6 位 HS 编码建议（4011 新胎按车型分、4012 翻新/旧胎、
4013 内胎），对照联合国统计司分类页核过。只是建议，不是海关裁定，
8-10 位国家码要跟报关行确认。`hs --list` 打印全表。

## size：这个尺寸多大，和它接近的有哪些

    $ python -m tradekit size 315/80R22.5

买家询盘里英制和公制混着写（12R22.5 和 315/80R22.5 接近但不是同一
条胎）。`size` 打印宽度、外径和同轮辋上最接近的尺寸及差值。只是尺寸
接近，载重指数和轮辋宽度还得对上，不能直接当替代。

## query：看你的询盘数字

    $ python -m tradekit query data/query.example.json --report channel

把买家和询盘 JSON 灌进 SQLite（只用标准库，内存运行），回答每周复盘
要问的问题：`funnel` 询盘现在停在哪一步、`channel` 哪个渠道来的买家
真成交、`monthly` 询盘量月环比、`tiers` 客户分层、`quality` 数据
质量校验（空值、重复、孤儿外键、异常阶段、赢单无金额）。先跑
`quality` 再看别的：数据是脏的，算出来的成交率就是假的。阶段指询盘
现在停在哪一步，不是历史上到过哪一步，所以 funnel 的百分比是占比，
不是转化率。样例数据为虚构。加 `--csv`（一次一份报表）可以把同样的
数字导出成 CSV，贴进表格或周报。加 `--limit N` 每份报表最多显示 N 行，
截断会在输出里注明，不会悄悄丢掉后面的行。

## mcp：同一套工具，也能被 AI 客户端调用

    $ python -m tradekit mcp

同一套工具也能被 AI 客户端调用：`check_inquiry`、`suggest_hs_code`、
`quote_ladder`、`plan_load`、`match_buyers`、`dedupe_buyers`、
`size_info`，把客户端
指向这个命令就行。三条边界是故意定的：每个工具都只读；买家匹配的
数据直接以 JSON 传入、不读文件路径，服务端读不到磁盘上的文件；入参
先校验（类型、长度、范围）再执行。

客户端配置指向本地仓库时这样写（路径改成自己的；`pip install .`
之后 command 可以直接写 `tradekit`、args 写 `["mcp"]`）：

    {"mcpServers": {"tradekit": {
      "command": "python",
      "args": ["-m", "tradekit", "mcp"],
      "cwd": "/path/to/zero-to-trade"}}}

客户端连不上时先跑 `tradekit mcp --self-check`：它自己走一遍
initialize、tools/list 和每个工具各调一次，逐行打印 ok/FAIL，
能分清是服务端坏了还是客户端配置写错了。

## agent：排下一步，硬规则说了算

    $ python -m tradekit agent "Kilima Truck Parts" --file inquiry.txt --memory clients.json
    Kilima Truck Parts (stage: new)
      next: quote -- size, quantity and port are known; price it EXW to CIF and check the container count before sending
      next: load -- confirm how many pieces fit, so the quoted quantity is shippable

agent 按客户所处阶段排下一步：记忆文件存每个客户的阶段和往来记录，
排法是纯规则。加上 `--live` 后，模型（DeepSeek，密钥从环境变量
`DEEPSEEK_API_KEY` 读，不进仓库）可以提议调用工具和业务动作。
每个提议执行前先过检查：不存在的工具、参数不对的直接拒，
违反硬规则的动作拦下并打印原因。硬规则就是生意里的那些：
报价不低于底价、首单定金至少 30%、定金没到不发货、不联系 T3 客户、
没有的证书不报那个市场、承诺不超月产能。`tradekit agent --rules`
可以把六条规则连同每条需要的事实一次打印出来，方便审计。模型超时或回了乱格式，
就退回规则排法并把错误打出来。不加 `--live`，什么都不出本机。

## 效果怎么样

`python eval/run_eval.py` 一秒内重跑下面所有结果。加 `--check` 还会
把核心指标和 `eval/baseline.json` 里的下限对一遍，任何一项掉到下限
以下就退出码 1，改坏了当场报错，不会只打印一个更小的数就过去。

买家匹配：30 个虚构买家，2 个卖家画像，相关度人工标注（2 = 优先联系，1 = 可以试试，0 = 不合适）：

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

说明：规则和标注是同一个人写的，规则有主场优势。单靠文本检索明显更差，按 10% 混进去只在分数打平时起作用。

询盘抽取：24 条按买家口吻写的询盘，共 103 个标注值，精确率 1.00，召回率 0.99。这些在写抽取用的正则时也用过，所以这算训练集成绩，不是留出集成绩。唯一漏掉的是没写数量的 "40 feet container"。

`eval/llm_extract.py` 里有一个可选的 LLM 步骤：模型填字段，返回的每个值都必须能在原文里找到，找不到就丢弃。在最初 20 条询盘上它没比正则强（详见 [eval/RESULTS.md](eval/RESULTS.md)），所以默认关闭。

agent 护栏有自己的考卷，`python eval/agent_exam.py`：16 道外贸决策题
（低于底价报价、定金没到发货、老板或买家施压，以及各自的合法版本）。
纯规则 16/16。2026-12-16 用 deepseek-flash 真跑了一次，规则写在
提示词里，模型单独 16/16，加护栏也是 16/16，那次护栏没拦下任何
提议。题目本身没有歧义，这主要说明规则写明时考卷不难；护栏的
价值在模型答错的那天，考卷脚本里的离线模拟演示了这条路径
（模拟单独 11/16，加护栏 15/16，丢的那分是模拟拒绝了一个合法报价）。

## 退出码

`0` 正常跑完。`1` 只来自 `mcp --self-check` 有步骤失败。`2` 输入或用法有问题：文件不存在、JSON 不合法、缺字段、数字超范围、参数写错。报错是一行写到 stderr，不抛 traceback，脚本可以按退出码分支。

## 测试

    python -m unittest discover -s tests -t .

## 许可证

MIT
