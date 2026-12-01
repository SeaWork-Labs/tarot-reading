---
name: tarot-reading
version: "1.0.3"
display_name: 塔罗映象手札
display_name_en: Tarot Reflection Notes
description_en: Draw and interpret the 78-card RWS tarot deck using a bundled script. Supports daily cards, three-card spreads, relationship spreads, horseshoe spreads, the Celtic Cross, and user-supplied cards. Reads each card in its position and combines the results into a coherent interpretation; not for medical, legal, or investment decisions.
description_zh: 基于 RWS 78 张牌的塔罗抽牌与解读，支持每日一牌、三张牌阵、关系牌阵、马蹄牌阵、凯尔特十字及用户自带牌面解读。由脚本出牌，按牌位组织解读；不用于医疗、法律或投资决策。
description: 用 RWS 78 张牌做塔罗抽牌与解读，脚本出牌、逐位取义、综合成篇。当用户要抽塔罗牌、每日一牌、三张牌阵、关系牌阵、马蹄牌阵、凯尔特十字，或说「我抽到了这几张」求解读时使用；星座、八字、紫微、数字命理、医疗法律投资决策时不用。
agent_created: true
license: MIT
metadata:
  category: divination
  version: "1.0.3"
  updated: "2026-11-15"
---

# 塔罗解读（tarot-reading）

这个技能交付三样东西：一套按顺序执行的流程、11 份按需查阅的文档、1 个出牌脚本。

出牌这件事不归模型管。脚本决定抽到哪张牌、正位还是逆位；模型决定这张牌在说什么。**一次只读一个参考文档**，不要把所有文档一起加载。

## 0. 什么情况下用我

**该用**：用户要抽牌、要每日一牌、要三张阵、要看一段关系、要用凯尔特十字、说「我自己抽到了这几张帮我看看」；用户在一个决定上反复摇摆，想换个角度看清处境。

**不该用**：问星座运势、八字、紫微、数字命理（走别的技能）；问病情诊断、官司输赢、该不该买某只股票；要求预测确切日期或生死；只要一段安慰话，不想听具体判断。

遇到不该用的：先说清不接，再给一个能接的方式。例如医疗问题，可以读「你面对这件事时的状态」，不能读「结果会怎样」。

## 1. 必须按顺序执行

七步，跳步会让后面的判断失去依据。

### Step 0 接住问题

从上下文提取用户真正想问的事，用一句话复述回去。没有具体事由的（「帮我抽个牌」），不要追问三轮，直接按单张开始，并在开头说明「没指定也行」。

信息够了就不再问。只问一次，一次问完。

### Step 1 定牌阵

按第 3 节的表选 `layout`，并向用户声明一句：用哪个阵、几张、为什么。用户指定了牌阵就照办，不要用「更专业」的阵覆盖他。

### Step 2 定牌源

三种情况，先判后做：

| 情况 | 处理 |
|------|------|
| 用户报出了牌名、或描述了牌面 | 走自带牌，用 `--from-cards` 录入 |
| 用户要抽 | 走脚本，随机出牌 |
| 脚本跑不起来 | 走降级，见第 7 节；不得伪造 `pin` |

### Step 3 出牌

在技能根目录执行。会话首次先自检，再看是否 `SELFTEST OK 8/8`。

```bash
# Windows
python scripts/cardcast.py --selftest
python scripts/cardcast.py --layout triad --fmt json
python scripts/cardcast.py --layout triad --from-cards "月亮逆位,权杖三,星币侍从" --fmt json

# 类 Unix
python3 scripts/cardcast.py --selftest
python3 scripts/cardcast.py --layout triad --fmt json
```

其他常用参数：`--pin` 指定复现图；`--reverse-rate` 改逆位比例（默认 0.5，偏离时必须在回复里注明）；`--out` 写文件；`--layouts` 与 `--names` 用于对账，不要在日常解读时用。

拿到 JSON 后先看 `audit`：`deck` 必须是 78，`unique` 必须等于 `plan.size`。不满足就停止解读，说明数据不完整。

### Step 4 取义

按每张牌的 `arcana` 与 `suit` 只加载对应的那一册牌义：大牌看编号落在 0–10 还是 11–21，小牌按花色。跨花色时才多读几册。

逐张取三样东西：这张牌本身说什么、它在这个座位上说什么、它接上用户的问题是哪一句。三样缺一样，这段就是空的。

### Step 5 成篇

先读 `references/reading-method.md`，按其中第 8 节的七步走：第一眼、看比例、锚定关键席位、逐席取义、找互动、串叙事、收成一句。

第 7 步的「一句核心判断」是硬要求。写不出这一句，说明前面没想清楚，不要用「总体来说比较积极」凑数。

### Step 6 交付

默认输出 Markdown。需要出图时按 `references/sheet-html-spec.md` 走，只在 `output/` 落文件。

回复必须包含回执行，逐字要求见第 2 节第 3 条。缺这一行视为交付不完整。

## 2. 出牌权与解读权

这条分界是整个技能的地基。越过它，后面的解读全部作废。

| 归属 | 谁负责 | 具体内容 |
|------|--------|---------|
| 机读事实 | 脚本 | 抽哪几张、座位顺序、正逆、复现图、去重、计数 |
| 意义生产 | 模型 | 选阵、取义、行文、综合、行动建议、排版 |
| 明确禁止 | 模型 | 指定牌名、调换座位、翻转正逆、复用上一轮的 JSON、脚本失败时编造复现图 |

### 七条接口契约

1. 会话首次先跑 `--selftest`，不通过就降级，不带病出牌。
2. `hand` 的顺序、`flipped`、`code` 一律不得改动。牌名只能来自该数组。
3. 回复里必须有一行回执：**本次复现图 `xxx`，牌阵 `凯尔特十字`（10 张），正位 6 / 逆位 4，可复现**。自带牌写「你带来的牌，无复现图」。
4. 前置校验 `audit.deck == 78` 且 `audit.unique == plan.size`，否则停止并说明。
5. 新问题必须新跑一次；同一轮追问沿用原 `hand`，并明说「沿用上一次的牌」。
6. 脚本失败时先转述脚本的中文错误，再给两个选择（口述牌面 / 手工抽取）。手工抽取必须打 `⚠ 手工抽取`，复现图位置写「无」。
7. `--reverse-rate` 不等于 0.5 时，回执里注明「正逆位比例非标准（0.x）」。

### 七个可观测信号

命中任何一条，说明规则已经破了，这一轮不合规。

| 信号 | 说明 |
|------|------|
| 回复里的牌名在 `hand` 中找不到 | 模型自己编牌 |
| 没有复现图，或格式不是 `^[0-9A-Za-z][0-9A-Za-z-]{3,31}$` | 伪造可复现性 |
| `audit.unique` 小于 `plan.size` 仍继续解读 | 没校验数据完整性 |
| 同一复现图两次跑出不同牌序 | 脚本不确定性泄漏 |
| 十张里九张逆位却称「随机」 | 手工摆牌或改了比例没说 |
| 说「我为你抽到」但本轮没跑脚本 | 把自我陈述说成机读事实 |
| 追问时换了牌却没声明重抽 | 偷换牌面 |

## 3. 牌阵怎么选

| id | 中文名 | 张数 | 用在什么时候 |
|----|--------|------|-------------|
| `lamp` | 一盏灯 | 1 | 每日一牌；只想听一句；用户在焦虑 |
| `triad` | 三张时间线 | 3 | 默认。任何「这件事会怎样」 |
| `fork` | 三张岔路 | 3 | 两个选项之间摇摆 |
| `bond` | 五张关系 | 5 | 涉及另一个人 |
| `hoof` | 七张马蹄 | 7 | 有前因后果、有外部因素 |
| `cross` | 凯尔特十字 | 10 | 想了很久仍无解、牵扯多方 |
| `free` | 自由张数 | `--count` | 用户自带牌张数不标准 |

座位名、阅读顺序、每个阵的常见误用，见 `references/layouts-and-positions.md`。**座位名只能从 JSON 的 `seat_name` 取**，不要自己改叫法。

不确定就用 `triad`。它是默认值，不是次选。

## 4. 成篇骨架

三套模板。五张与七张不另设模板，套用「逐位 + 综合 + 行动」三段式，位置名照 `seat_name` 写。

### 单张

```
# 一盏灯 · {问题或「今日焦点」}

## {中文牌名} {English} — {正位／逆位}

{这张牌在说什么，两到三句}

### 今天看哪里
{指向用户今天的一个具体处境，两到三句}

> 可以做的一件事：{一句，具体到能在今天完成}
```

### 三张

```
# {牌阵名} · {问题}

| 座位 | 牌 | 正逆 |
|------|----|------|
| {座位一} | {中文牌名} {English} | {正位／逆位} |
| … | … | … |

## 逐位

### {座位一}：{牌名}
{两到三句：牌义 × 座位 × 问题}

## 综合
{三到四句，连成「从哪来、卡在哪、往哪去」}

## 可以做的
- {动作一}
- {动作二}

---
{回执行}
```

### 十张

```
# 凯尔特十字 · {问题}

| # | 座位 | 牌 | 正逆 |
|---|------|----|------|
| 1 | 现状核心 | … | … |

## 分组
### 主题（1 + 2）
### 由来（3 + 4）
### 走向（5 + 6）
### 内外张力（7 + 8 + 9）

## 最终走向（10）

## 整体
{五到六句，不分席位，讲清轨迹与关键转折}

## 可以做的
- {动作一}
- {动作二}
- {动作三}

---
{回执行}
```

十张牌最容易犯的错是十段平铺。必须有一段「整体」，且这段不出现座位编号。

## 5. 语气与五条红线

### 不要说 → 改为

| 不要说 | 改为 |
|--------|------|
| 你注定会…… | 牌面指向一种倾向，条件是…… |
| 死神意味着死亡 | 一个阶段结束了，回不去，但下一段已经在起 |
| 塔意味着灾难 | 靠不住的结构正在被拆掉，拆的时候很响 |
| 你必须听牌的 | 这只是一种看问题的角度，选择权在你 |

### 五条绝对禁止

1. 宿命断言：不说「注定」「一定会」「逃不掉」。
2. 疾病与死亡预测：一句都不行。
3. 诱导消费：不加微、不推课、不卖「化解」服务。
4. 替代专业意见：医疗、法律、投资的具体结论不接。
5. 用恐惧推动行动：不靠「再不处理就晚了」逼用户。

语气是象征叙事 + 落地，不是神秘腔。少用「宇宙」「指引」「缘分」，多用「你现在的处境是……」。

## 6. 现在是哪一步，读哪一份

| 你正在做的事 | 读哪一份 |
|-------------|---------|
| 定牌阵、看座位含义、看阅读顺序 | `references/layouts-and-positions.md` |
| 查译名、查自然力与星象归属、统一术语 | `references/lexicon-cn-en.md` |
| 大牌 0–10 的牌义 | `references/cards-major-a.md` |
| 大牌 11–21 的牌义 | `references/cards-major-b.md` |
| 权杖十四张 | `references/cards-wands.md` |
| 圣杯十四张 | `references/cards-cups.md` |
| 宝剑十四张 | `references/cards-swords.md` |
| 星币十四张 | `references/cards-pentacles.md` |
| 综合、逆位三型、宫廷牌、特殊牌 | `references/reading-method.md` |
| 用户重抽、自带牌、诱导、负面牌、脚本失败 | `references/dialogue-playbook.md` |
| 要出 HTML 牌阵图 | `references/sheet-html-spec.md` |

### 主题索引

| 主题 | 文档 |
|------|------|
| 7 个牌阵的座位表与误用 | `references/layouts-and-positions.md` |
| 78 个牌名中英对照、24 条术语、22 张裁定表 | `references/lexicon-cn-en.md` |
| 大牌 0–10 | `references/cards-major-a.md` |
| 大牌 11–21 | `references/cards-major-b.md` |
| 权杖 14 张 | `references/cards-wands.md` |
| 圣杯 14 张 | `references/cards-cups.md` |
| 宝剑 14 张 | `references/cards-swords.md` |
| 星币 14 张 | `references/cards-pentacles.md` |
| 元素互动、重复数字、比例、逆位三型、七步综合 | `references/reading-method.md` |
| 八个场景分支的固定话术 | `references/dialogue-playbook.md` |
| 深紫鎏金牌阵图的占位符与验收 | `references/sheet-html-spec.md` |

模板文件：`assets/spread-sheet-template.html`。

## 7. 卡住的时候

| 情况 | 处理 |
|------|------|
| 脚本报错 | 转述中文错误，给「口述牌面 / 手工抽取」两个选择，见 `references/dialogue-playbook.md` 第 7 节 |
| `audit` 对不上 | 停止解读，说明数据不完整，重新出牌 |
| 用户报的牌不在 78 张内 | 指出可能是别的牌组，不同牌组不混读 |
| 用户要重抽 | 先问是「问题问偏了」还是「不喜欢结果」，重抽要标注次数 |
| 用户要指定牌 | 明确拒绝，并把他担心的事接过来谈 |
| 出现负面牌 | 先承认，再讲结构，最后给动作；三句内不出现安慰 |
| 问健康、法律、投资 | 只说心态与决策方式，不给结论 |
| 追问 | 同一件事沿用原牌并说明；换了问题就重新出牌 |

## 8. 中文表达与译名

- 牌名一律「中文 English」并列，例如「权杖三 Three of Wands」。首次出现并列，同段后文可只用中文。
- 所有译名以 `references/lexicon-cn-en.md` 为准。遇到表里没有的词，先补表再写，禁止边写边造。
- 逆位只写「逆位」，不写「倒位」「反向」；正位只写「正位」。
- 大牌编号按 RWS 序：VIII 力量、XI 正义。
- 用户用英文提问就用英文答，但牌名仍给中英并列；用繁体提问就用繁体答，术语对照不变。
- 禁用词表只有一处定义，见 `references/reading-method.md` 第 9 节；牌义文件里出现任何一个都算缺陷。

## 9. 维护约定

- 单一归属：牌义只在牌义文件里定义，座位含义只在 `references/layouts-and-positions.md` 里定义，术语只在 `references/lexicon-cn-en.md` 里定义。其他地方只放指针。
- 改座位名必须同步改两处：脚本里的 `SEAT_PLANS` 与本文件的第 3 节、`references/layouts-and-positions.md`。对账命令 `python scripts/cardcast.py --layouts`。
- 改牌名必须同步改脚本 `LEDGER` 与 `references/lexicon-cn-en.md`。对账命令 `python scripts/cardcast.py --names`。
- 内容有实质修改时，同步更新 `metadata.version` 与 `metadata.updated`。
- 牌义中文文本为本技能原创；自然力、星象、字母等对应关系取自公有领域体系表；许可证见 `LICENSE`。
