# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> 全民共享，共同富裕。`gongfu` here means **共富 (common prosperity)**, not 功夫 (kung fu).

## What this repo is

Two things in one repo:

1. **A Chinese-language knowledge base** for front-line workers (行业判断 / 创业 / 成长 / 协作 / 趋势), organized as three "phases": `methodology/` (思想武器库) → `accumulation_settle/` (经验沉淀) → `strategy/` (现实建功). ~2000 markdown files.
2. **An engine** (`engine/`, Python) that distills that knowledge into one callable consulting tool — `gongfu_consult` — exposed through four interchangeable shells.

Almost all content is Chinese. Cluster IDs (`A-先进制造与硬科技` … `P-公用事业与市政服务`), intent names (`困境迷茫`/`行业判断`/`创业意向`/`成长需求`/`协作需求`/`趋势前瞻`), and the 7 inspiration themes are **stable identifiers** referenced from Python and YAML — do not rename them casually.

## Commands

There is **no build or lint step**. The engine has a stdlib-`unittest` regression suite in `tests/` (no extra dependencies; it loads the engine through the same synthetic package as the shells). **Run it before and after any change to `engine/`, `skills/data/`, or the servers** — it takes ~1s:

- `test_crisis_safety.py` — the safety path: crisis **recall** (true signals must hit), **precision** (hyperbole / compound words / negations / occupational context must not), a **monotonic baseline** (the true signals v1.8.0 already detected must never regress), and the crisis return contract. Treat every change here as high-risk.
- `test_engine.py` — routing, extraction, completeness, knowledge injection, the tool contract, and stable identifiers (cluster IDs A–P, `route_to` ↔ `references/`, YAML structure). `TestSkillDocCases` mirrors the Test Cases in `skills/gongfu-skill/SKILL.md` — keep both in sync.
- `test_api_server.py` / `test_mcp_server.py` — the two shells (input guards; tool name and params).
- `test_known_issues.py` — **known defects that need a design decision, pinned as `expectedFailure`.** When you fix one, the suite reports an "unexpected success": move the assertion into the regular suite and delete the entry. Never add an entry to paper over a regression.

When fixing a logic bug, write the failing case first and in both directions — the true signal must still fire, the false one must not.

**引擎逻辑审计**：系统化排查引擎逻辑缺口用可复用 workflow `Workflow({name:"engine-logic-audit"})`（脚本 `.claude/workflows/engine-logic-audit.js`，只读不改）——7 lens 并行 + 逐条对抗验证 → 缺口清单 + 修复批次 + 版本号评估。方法论与落地闭环（subagent-driven + 分层验证门）见 [`docs/engine-logic-audit.md`](docs/engine-logic-audit.md)。

```bash
# Dev environment (Python 3.10+, project pins 3.12)
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install mcp pyyaml          # only two runtime deps; starlette/uvicorn come with mcp

# Regression suite — run before & after touching engine/, skills/data/, or the servers
python -m unittest discover -s tests -t .


# Run the MCP server (stdio) — what Claude Desktop / Cursor / Claude Code connect to
python mcp_server/server.py        # or: gongfu-mcp  (after pip install -e .)

# Run the HTTP API (Coze / Dify / FastGPT / custom agents)
python api_server/server.py                 # 127.0.0.1:8787
python api_server/server.py --host 0.0.0.0 --port 9000

# Smoke-test the engine end-to-end via HTTP
curl -X POST http://127.0.0.1:8787/consult \
  -H "Content-Type: application/json" \
  -d '{"situation":"我30岁在工厂干了10年，最近产线上了机器人，我怕被替代","mode":"intake"}'

# Smoke-test the engine directly (no server) — same synthetic-package trick the servers use
python -c "import sys,importlib,types; p=types.ModuleType('gongfu_engine'); \
p.__path__=['engine']; sys.modules['gongfu_engine']=p; \
print(importlib.import_module('gongfu_engine.tools').gongfu_consult({'situation':'我45岁钢铁厂下岗想转行','mode':'analyze'}))"

# Install as a Hermes plugin
./install.sh        # macOS/Linux   (.\install.ps1 on Windows)

# Regenerate derived skill packs after editing anything under skills/ (installers run this for you)
python scripts/build_packs.py
```

## Architecture

### One engine, four shells

The engine is `engine/` (top-level) and is the **single source of runtime logic**. The three non-Hermes shells load it verbatim through a synthetic package `gongfu_engine` (see the identical `_ENGINE_DIR = _REPO_ROOT / "engine"` / `sys.modules["gongfu_engine"]` bootstrap in `mcp_server/server.py` and `api_server/server.py`). They are pure adapters — no business logic. Change behavior in the engine once and all shells get it.

- `engine/` — Hermes plugin + the engine itself (`install.sh` symlinks this dir into `~/.hermes/plugins/gongfu-skill`)
- `mcp_server/server.py` — wraps the engine as MCP tool `gongfu_consult`
- `api_server/server.py` — wraps the engine as `POST /consult` (starlette)
- `claude-skills/` & `agents/` — static knowledge packs (LLM reads markdown; no Python runs)

### Engine internals (`engine/`)

```
schemas.py  — the tool description the LLM sees (single source for tool text)
router.py   — triage(): keyword classification of free-form Chinese text into
              intents → route_to skills, extracts cluster/region/age/finances/
              family/emotional_state, and loads knowledge. Crisis/exhaustion
              detection happens FIRST and short-circuits everything else.
tools.py    — gongfu_consult(): two modes, intake → analyze. Assembles
              knowledge_context + tone_instruction + execution_guide into JSON.
```

The tool returns **instructions for the LLM**, not finished prose — `tone_instruction` and `execution_guide` tell the calling model *how* to speak (counseling principles: listen-before-asking, strengths-first, gentle, non-judgmental, always leave an exit). Preserve this contract: the engine never writes the user-facing reply itself.

Crisis words live in `methodology-tools.yaml::crisis_signals.危机`. The ambiguous ones (`不想活` / `想死` / `自杀` / `轻生` / `跳楼` …) carry per-word context guards in `router._CRISIS_GUARDS` — table-driven (option list sits above the table): following-char exclusion / whitelist / context, same-clause preceding negation, rhetorical question, same-clause degree-complement window, preceding requirement, occupational context (same-clause, or cross-clause for the `跳下去` metaphor), `连…都没有` denial. Looking backwards does not cross punctuation by default (`_clause_prefix`), so a true signal after a comma survives a guard; the after-keyword purpose check may cross it (`要烧炭，给烤炉生火`) because it looks at what the charcoal is for, not at the user's state — so never put an ambiguous word like 茶/泡/煮 in that set, use the preceding occupational context instead. Two deliberate trade-offs: `自杀+的` is not guarded, and `连…都不敢` is **not** treated as a denial (it usually means the thought is there) — both favor recall. Tightening means **adding a guard, never deleting a word**, and every guard needs a true-signal twin that contains the keyword and still fires. A guard entry whose word is not in the YAML list is dead config (a test enforces this).

Hard-times cues live in `hard-times-tools.yaml::cues` (裁员 / 失业 / 降薪 / 关店 / 欠薪 / 生意难做 …). `router.triage` records the hits in `extracted_info.hard_times_cues` (longest match only — `被裁员了` reports `被裁员`, not its substrings; when two forms overlap at the same position the longer form's verdict applies to both, so `被裁员的是我朋友` cannot sneak in as `被裁`) and uses them for exactly one routing decision: a sentence with **no intent and no industry** goes to `problem-diagnosis` instead of `need_more_info`. A sentence that already has a route, or whose industry is recognisable, is unchanged. In analyze any hit injects the `hard_times` toolkit (seven ordered mindset steps + `reading_map` + `honest_boundaries` — evergreen only, no dated macro claims, pinned by a test; deliberately no `cluster_match`) and a first execution-guide step that acknowledges the situation *before* the strengths step. Cues describe circumstances, never mood: crisis and exhaustion keep their own word lists, still run first, and a test pins that the two vocabularies never contain each other. A cue only counts when it states the user's **current** situation, judged **per occurrence** inside the clause the cue sits in (`_cue_is_current`; `_clause_prefix` cuts at punctuation). Not current: a denial within the 4 characters before the cue or in the 14 after it (「裁员名单上没有我」, 「我们公司裁员了但我没事」, 「这次裁员没裁到我」, 「公司降薪了，但是我没降」, 「被裁了吧，你就是想多了」); a dissuasion in either order, 把-sentence included (「别劝我关店」, 「劝我别关店」, 「别劝我把店关了」, 「劝我别把店关了」 — and advice to close is not a closed shop either: 「他劝我把店关了」, 「爸妈劝我关店」 are not recorded; 让 / 叫 are causative rather than dissuasion unless negated — 叫我不要辞职 is not recorded — so 「房东让我把店关了」 and 「老板让我降薪」 are); a 吗 / 么 right after the cue is a question (店关了吗, 失业吗); a worry word within the 12 before (「就怕公司倒闭」) unless it came true (「担心了很久，终于失业了」); a hypothesis word anywhere before it in the clause or in the two clauses just before it — 就算 / 即便 / 假设 / 真到了 included, so a comma does not break it (「如果店里继续亏下去只能关店了」, 「如果店里继续亏下去，只能关店了」) — unless the cue's own clause is back in the present or reports a result (现在 / 今年 / 结果 / 终于 …: 「如果不行我就回老家，现在只能关店了」, 「如果当初没听他的，结果还是被裁员了」) — and so are a preference, a plan or a resignation (与其 / 宁愿 / 宁可 / 到时候 / 真要 / 除非 / 说不定 / 早晚: 「与其被裁，不如主动走」, 「到时候被裁员了怎么办」, 「说不定哪天就被裁了」; 「被裁就被裁吧」, 「失业就失业吧」); a hearsay or media word anywhere before it in the clause, or in the clause just before it when that clause reports and this one does not name the speaker, — the clause before counts only with a strong hearsay word or a reporting verb, so 「外面在下雨，店里生意不好」 and 「好多店都在转让，生意不好做」 are recorded — or 新闻 / 消息 / 报道 / 传闻 / 传言 / 风险 / 几率 / 概率 right after it, or a generic comment after 的事 (「失业的事谁没经历过」, 「降薪的事多了去了」) (「听说公司要裁员」,  「电视上说制造业不景气」, 「我在网上看到好多帖子都在讲大厂裁员」, 「大家都说今年行情差，裁员的多」, 「网传大厂裁员」, 「有裁员的风声」, 「外面都在裁员」, 「好多公司都在裁员」, 「裁员的事我听说了」; a profession or the speaker's own passive is not hearsay — 「我做新闻的被裁员了」, 「我在公司群里被通知裁员了」 are recorded); a near miss (「差点被裁」, 「差点被公司裁了」, 「我差一点被裁员」, 「躲过了这一轮裁员」, 「这次裁员躲过去了」 — 「这次裁员我没躲过」 is recorded); someone else — the nearest person word in the clause is a third-person or second-person one, kin, partner, colleague, friend, boss or subordinate alike, classmates and school seniors included, as are step, adoptive, nominal and distant kin, job titles (组长 / 主管 / 经理 / 会计 / 主任 / 店长 …) and business third parties (供应商 / 合作方 / 上家) (「朋友被裁员了，我怎么安慰他」, 「我表哥失业了」, 「丈母娘降薪了」, 「你失业了？」, 「我师兄被裁员了」, 「我干妈失业了」, 「我们组长被辞退了」, 「我们会计失业了」, 「供应商倒闭了」, 「上家倒闭了」; a title that describes the speaker is not — 「我是组长，失业了」, 「我做会计的时候被裁了」), or the clause names someone else's shop or company — a location word plus a shop noun, 门口 / 旁边 / 的 allowed in between (「我家楼下的店倒闭了」, 「和我们合作的那家公司倒闭了」, 「楼下面馆倒闭了」, 「小区门口的水果店倒闭了」, 「我们小区那家健身房倒闭了」, 「村口的小卖部倒闭了」, 「菜市场里的摊倒闭了」, 「县里的酒店倒闭了」, 「巷口的理发店倒闭了」, 「路边的便利店关门倒闭了」, 「楼下的超市关门了」, 「楼下的店关了」; a shop the speaker runs is not (「我在县里开的厂倒闭了」): 「我开的便利店倒闭了」, 「我们公司的店倒闭了」) — the patient may also come after the cue, in a 是-cleft, a judgement (……的 + 人 / 那家 + 是 …) or a list (「被裁员的是我朋友」, 「被裁员的确实是我朋友」, 「失业的同学是我学姐」, 「被裁的名单里有我爸」 are not recorded, 「被裁员的还有我」, 「被裁员的人是我」 are; in a judgement the subject decides when it has a person word, otherwise the predicate — 「倒闭的那家店是我常去的」 is not mine, 「倒闭的那家是我开的」 is; when the phrase names no one, a 是-cleft counts as not mine — 「被裁员的是运营部」 — while a bare 的-phrase that is a topic plus a comment does too unless the topic is the speaker — 「失业的同学我昨天碰到了」, 「倒闭的那家店我上周还去过」, 「被裁员的我也认识几个」 are not recorded, 「被裁员的我不知道怎么办」 is — and one that names no one at all falls back to the text before the cue, except 「被裁员的还不知道是谁」), while a third-person word that is the speaker's own description (「我是老师，失业了」, 「刚当了爸爸就被裁员了」) does not count, and a cue clause with no person at all after a clause that is asking on someone's behalf (「我是帮朋友咨询的，失业了怎么办」) is not recorded either; a past situation that is over — a past-time word plus evidence it is over, or 过 right after the cue, or a past-time word used as a modifier (「去年被裁员，三个月后就找到新工作了」, 「去年失业过一次，后来上岸了」, 「那年失业，后来考上了编制」, 「去年降薪，后来跳槽涨回来了」, 「之前失业的时候」, 「去年倒闭的那家店」 — a modifier that names me stays current: 「去年被裁的那批人里就有我」; nor does 过 marking a continuing state: 「工资从来没发过」, 「工资一直没发过」 are recorded), while a past-time word alone with the person still in it stays current (「去年被裁员，至今没找到工作」), as does a relapse after moving on (「去年被裁员，后来做了点小生意，又亏了，现在很迷茫」); something not yet happened — 要 / 快 / 会 / 即将 / 可能 … right before the cue, or 要给我 before it, or 面临 / 或将 / 迟早 / 濒临 / 酝酿 / 着手 right before it, 离 … 不远 across it, or 的风险 / 的几率 / 的概率 right after it, or a company / factory / department — 总部 / 分行 / 人事部 / 事业部 / 网点 / 校区 / 院区 / 基地 / 站点 / 分站 / 网站 included — carrying out the layoffs in progress or just starting them while the sentence never names the speaker (「公司又在裁员了」, 「公司在裁员」, 「公司开始裁员了」, 「总部在裁员」, 「人事部在裁员」, 「网点在裁员」, 「校区在裁员」 — with the speaker named they are recorded: 「公司又在裁员了，我也在名单上」, 「公司裁了两个人，我是其中之一」, 「我们组裁了两个人，包括我」, 「这波裁员二十人，我就是其中之一」, 「这次裁了十个人，名单里有我」, 「公司裁员三十人，我们仨就是其中的三个」 — the list / notice shapes need me, not my kin or my leader: 「公司裁了三十个人，名单里有我哥」, 「公司裁员三十人，通知了我们组长」 are not recorded; plain 「公司裁员了」 and 「总部裁员了」 are recorded too), or an open choice about the future (「我可能要被裁员」, 「我快失业了」, 「老板要给我降薪了」, 「公司面临裁员」, 「店迟早倒闭」, 「被裁员的风险很大」, 「老板会给我涨薪还是降薪」; a choice without 会 / 要 counts only with an undecided marker in the sentence — 「是降薪还是走人，我还没想好」 — so 「最后还是被裁员了」 is recorded); or an informational intent / topic, including the HR side of it (「我想了解裁员赔偿怎么算」, 「失业保险怎么领」, 「失业救济金怎么申请」, 「失业补助金怎么申请」, 「失业登记在哪里办」, 「被裁了怎么申请失业金」, 「失业保险关系怎么转移」, 「降薪通知怎么写」, 「辞退通知书长什么样」, 「公司裁了三十个人」, 「我负责辞退谈判」, 「失业率那么高」, 「丢了工作证」 — 怎么办 / 怎么维权 ask about the situation itself and are recorded (「被裁员了怎么维权」), and so are the matter itself (「被裁员的事让我睡不着」 — unless the comment is an undecided plan: 「关店的事再想想」, 「关店的事还没定，先撑着」 are not recorded), a list that names the speaker (「裁员名单上有我」) and 「降薪通知昨天到了」; when 证 ends the clause or a how-to question follows it: 「失业证明怎么办」, 「被辞退了证明怎么开」 are not recorded, 「被辞退了证都开了」, 「失业证办不下来」 are). Still current: a dilemma, both the 要不要 / 该不该 form and the V不V form whose first verb character is the cue itself (要不要关店, 关不关店 — checked before the negation and plan markers can reject it), a forced choice (不得不关店), every shape in which the user is the patient while the boss / company / leader is in the sentence — a first-person passive (我被公司裁员了), a 把-sentence (老板把我裁了), a passive with the patient omitted (被老板辞退了, 结果被老板裁员了), the object after the verb (老板辞退了我), a joint subject (我和同事一起被裁员了, 我、我老婆都失业了) — and for the wage cues (欠薪 / 拖欠工资 / 欠工资 / 没发工资 …) the last person word in the clause is read as the one who owes only when it is 老板 / 领导 / 包工头 / 经理 / 主管 and no other person word precedes it (老板欠薪三个月, 老板三个月没发工资, 没发工资的老板跑了; 「朋友公司的老板欠薪」 is the friend's boss); 表哥没发工资 and 朋友被欠薪 are someone else's. The 动词+了我 / +我 exemption applies only when 我 is followed by a pause or a connective and the clause has no one else as a passive patient, and never to a cue that starts with 被: 「同事被裁了我怕下一个是我」 and 「朋友被公司辞退我也很难受」 are not recorded, 「领导劝退我」 is; negation characters further back (「实在无法经营了，只能关店」) — single-character negation is only trusted within 4 characters, 别 / 无 / 非 only when adjacent; a state that is getting worse (快撑不住了, 实在撑不下去了), unlike an event that has not happened yet (快倒闭了), and the inverted or near forms of a cue (店关了, 关了店, 把店关了, 工资一直没发, 工资也没发, 工资三个月没发了), a bare 裁 split from its agent (被公司裁了, 被老板裁了, 公司把我裁掉了), the colloquial 炒 (老板把我炒了, 被炒了, 被炒鱿鱼, 老板炒我鱿鱼, 老板把我炒鱿鱼了), 被迫离职, slow business (生意不好做, 生意一直不好, 生意很冷清, 生意越来越差), a pay cut with a particle in between (领导给我降了薪, 被降了薪, 工资降了两成 — 领导降了薪 and 给同事降了薪 are someone else's) and a closed shop with an adverb in between (店已经关了, 店还是关了; 公司已经关了 — 关了 has to end its clause there, so 店里关了灯 and 在公司关了空调才走 are ordinary sentences) — but not 裁 in its other sense of cutting things (预算被裁了一半, 我把照片裁一截 are not recorded), which for bare 被裁 / 裁了 / 裁掉 is decided structurally: in a 被-sentence the subject before 被 — stripped of adverbs like 还是 / 现在 / 已经 — must be a person, an employer word or a time (年终奖被裁了, 福利被裁了, 班车被裁了, 一半人被裁了 are not recorded; 我们部门被裁了一半, 全组被裁了, 上个月被裁了, 现在还是被裁了 are); when two cues overlap in the text only one is kept, the longer or else the earlier one (被裁了 → 被裁, 老板把我裁了 → 把我裁了); bare 裁了 / 裁掉 followed by a head count is someone else's (公司裁了三十个人, 我裁了两个员工). 被优化 additionally requires a person as subject or me as its object (流程 / 简历 / 绩效 / 考核被优化了, 流程优化掉了, 流程被公司优化了 do not count; 公司把我优化了, 公司优化掉了我 and the agent-named shapes 被公司优化了 / 被厂里优化掉了 / 被公司炒鱿鱼了 do). Every guard class is pinned in `tests/test_hard_times.py` with the sentences two independent review rounds used to break earlier versions — when adding a cue, add both a true-signal twin and its guarded form, and prefer not recording a cue over asserting one the user did not state. Inspiration retrieval (`_score_cached_inspiration` and the two sibling scorers) scores the series on a fixed word list plus `_CUE_SCORING_BRIDGE`, which maps what the user says (拖欠工资, 工资一直没发, 开除, 倒闭, 店关了, 生意不好做) to how the notes put it (欠薪, 裁员, 关店, 生意难做); a bridged wording scores one step more than a fixed word, so 工资一直没发 outranks the old notes that merely mention 工资; a cue found by a pattern (`_CUE_PATTERNS`: 工资三个月没发了 → 工资没发, 生意很冷清 → 生意冷清, 被老板炒了 → 被炒了, 店已经关了 → 店关了, 领导给我降了薪 → 降薪) counts as evidence, and when its label is in the bridge it is bridged through the matched text and scores the same way (降薪 is itself a fixed word, so 领导给我降了薪 scores as 降薪 does, not as a bridged wording). The series only takes part in the ranking when the situation text carries a hardship wording — any cue or bridge key, on the surface, no guard (`_hard_times_evidence`); without one the hard_times entries are skipped, so an ordinary query ranks exactly as it did before the series existed (the series' opening 开店 / 关店 must not collect the L-cluster bonus for 店: 「我在小区门口开了家便利店，生意稳定，想再开一家分店」). `finances` has a fifth status `紧张` — 存款 / 结余 / 攒 with a draining qualifier after it in the same clause (or the next one, if it goes on about the money: 快见底 / 不多 / 花光 / 告急 / 只剩 …) **or before it** (花光了存款, 掏空了存款付首付); a qualifier about something else, in the next clause (信用卡花光了) or earlier in the same one (存款利息花光了, 存款利率归零了), does not count, nor does a word that is only a topic while the money is still there (存款里有首付的钱, 存款零头不算, 存款还债之后还剩不少), nor a draining clause in the next clause whose subject — within its first 6 characters — is another kind of money: credit cards, loans, interest, or a loss on 股票 / A股 / 基金 / 股市 / 期货 / 门店 (存款三万，信用卡花光了, 存款有二十万，股票亏了一半, 存款二十万，我买的基金赔了一半); not enough, emptied, barely enough and cannot hold count as tight like the rest (存款不够用了, 存款不太够用, 存款不够, 存款不足, 存款只够 / 仅够 / 就够 / 光够吃饭了, 存款撑不到下个月, 存款空了, 存款耗尽了) — a bare 不够 / 不足 only at the end of its clause (每月结余不够稳定, 存款五万，不够房租 are not tight); the same holds for money being lost, shrinking, locked up, shrinking month by month or spent elsewhere (存款都赔进去了, 存款亏了一半, 存款缩水了, 股票把存款套牢了, 存款打了水漂, 存款就剩一点了, 存款越来越少, 存款被冻结了, 存款取不出来了, 存款付了首付) — bare 首付 / 零头 / 透支 without a spending verb are not qualifiers; a negated, near-miss or question form (没花完, 没有缩水, 没被转走, 差点花光, 花光了吗, 存款亏了吗) is not a statement, and neither is one followed by the money having come back or been unlocked — a fact, not a hope (存款亏了又赚回来了, 存款借给亲戚应急，下个月就还, 存款被套过，今年解套了; 回本 / 翻本 / 回血 and the 回来 verbs count only with their 了; not 还没解套, 希望早点解套, 等解套了再说, 要是解套了就赶紧出来, 什么时候解套了, 盼着回本, 会赚回来的, 不知道能不能还, 慢慢会还上的, 就还剩一点, which stay tight); a relief (够用三年, 刚好够一年, 用了不少，还有大半, 存款不多但够撑半年) cancels the weaker qualifiers — a 够 preceded by 不太 / 只 / 仅 / 就 / 光 is no relief (存款不太够用, 存款只够吃饭 are tight) — but not 只剩 / 告急 / 勉强 / 所剩无几 — a negated 够 (不够用) or a rhetorical one (怎么够花) is no relief; it counts as answered but is never a strength (`_identify_strengths` only trusts 有结余). The 寒冬重读 series the toolkit is distilled from is guarded by `tests/test_hard_times_content.py`: every `【原文】` quote must exist verbatim **in the original its attribution line names**, in order, with at most 120 characters skipped across an `……`, and that original must be listed under `原文对应：`; an attribution that does not say 题解 / 题注 / 注释 is matched against the body text only; every relative link must resolve, the opening 800 characters must name the target situation, and dated external statements — block quotes and inline quotes on a line naming the speaker — must match the `strategy/` snapshot word for word — keep that marking convention when editing those notes (rules in `methodology/mao_zedong_thought/inspiration/structure-and-writing-conventions.md`, "Thematic series inside a theme").

### Runtime data is read live (no rebuild step)

`router.py` reads knowledge from disk at runtime, so **adding content takes effect immediately**:

- `skills/data/*.yaml` — the structured knowledge the engine loads (`_DATA_DIR = <repo>/skills/data`, resolved from `engine/router.py`). 15 files: `industry-signals`, `startup-paths`, `growth-profiles`, `collaboration-forms`, `opportunities`, `methodology-tools`, `regional-matrix`（v1.6.0 起经 `get_regional_context()` 在 analyze 注入）, `counseling-principles`, `marxism-tools` / `deng-tools` / `xi-tools`, `industrial-chain-tools` (Serenity 产业链卡点分析法，战略库第二根源), plus `policy-deduction-tools` (经济政策推演方法，战略库第三根源·evergreen 方法框架，由 `get_policy_deduction_method()` 在趋势前瞻/行业判断时注入 `policy_deduction`), plus `industry-forecast-tools` (逐集群行业前景 evergreen 卡片，战略库第三根源·09 蒸馏；A/C/H 卡另叠加 AI 硬件产业链方向骨架，蒸馏自 `strategy/semiconductor_outlook/05–09`，由 `get_industry_forecast_for_cluster()` 在行业判断/趋势前瞻且识别集群时注入 `industry_forecast`), plus `hard-times-tools` (寒冬打法速查·evergreen，蒸馏自 `methodology/…/inspiration_on_today_life/hard_times/`「寒冬重读」系列；由 `get_hard_times_toolkit()` 在命中处境线索时注入 `hard_times`，不依赖集群与路由——见上一段).
- `methodology/cluster_frameworks/<cluster>.md` — loaded whole by `get_cluster_framework()`.
- `methodology/{marxism,deng_xiaoping_theory,mao_zedong_thought,xi_jinping_thought}/inspiration/**/*.md` (organized into per-theme subdirs; loaders use `rglob`) — keyword-scored and excerpted at request time by `get_{marxism,deng,mao,xi}_inspiration()`. Mao's library is ~1554 files, so the Mao/Xi loaders go through a module-level cache (`_load_inspiration_dir`): each dir is read from disk **once** (first request that touches it), then scored in memory. marxism/deng (30 / 4 files) still scan per call.

Note: each system's `reference/` (原文) is source material humans distill *from*; what reaches the model is the distilled `*-tools.yaml` tool cards **plus** the live inspiration scan above. The multi-thought-system layering (马/毛/邓/习): 马克思主义=理论根基, 毛泽东思想=方法工具, 邓小平理论=务实行动, 习近平思想=方向 — all injected together in `_handle_analyze`.

### Single source + generated packs (read before editing skills or data)

`SKILL.md` and `data/*.yaml` feed four consumers (Hermes plugin, MCP/API runtime, Claude Code pack, ZCode/Codex pack). There is **exactly one source of truth** — everything else is generated.

| Path | Role |
|------|------|
| **`skills/<name>/SKILL.md` + `skills/data/*.yaml`** | **SOURCE — the only place you edit.** The running engine reads `skills/data/` directly. |
| `engine/skills/` | generated (Hermes plugin's bundled skills) — gitignored |
| `claude-skills/skills/` + `claude-skills/data/` | generated (Claude Code static pack) — gitignored |
| `agents/zcode-skills/` (skills + `data/`) | generated (ZCode pack) — gitignored |

> 自 v1.7.0：对外只有**一个**技能 `skills/gongfu-skill/`（唯一入口）。原 6 个能力 skill 已下沉为 `skills/gongfu-skill/references/<能力>.md` 内部参考——不再单独注册/上架，但仍是 `route_to` 标签与 `data/*.yaml` 的一一对应。`build_packs.py` 会把 `references/` 一并复制进三处派生包。

**`scripts/build_packs.py`** regenerates all three derived locations from the source (stdlib-only, cross-platform, byte-identical copy). The three installers (`install.sh`, `install.ps1`, `agents/install.sh`) call it automatically; run it by hand after editing source:

```bash
python scripts/build_packs.py
```

Rules:
- **Never edit the generated copies** — your change will be overwritten on the next build.
- Edit a `SKILL.md` or YAML under `skills/`, then run `build_packs.py` (or any installer).
- A fresh `git clone` has no generated packs; MCP/API work anyway (they read `skills/data/` source). The Hermes plugin and the static packs need a build first — the installers handle it.
- `claude-skills/CLAUDE.md` and `agents/AGENTS.md`/`mcp-*.{json,toml}` are **hand-written**, not generated.

The `skills/00-skill设计规范.md` defines the required `SKILL.md` structure (frontmatter → overview → when-to-use → input → processing → output → **test cases** → source mapping → boundaries) and the five quality bars (可调用/可验证/可组合/可追溯/诚实).

## Versioning & releases

Outward-facing release notes live in **`CHANGELOG.md`** (Keep-a-Changelog, Chinese) — the canonical place to describe a version upgrade. The version is maintained in **three** files that must move together: `pyproject.toml`, `api_server/server.py` (the `/` index `version`), and `engine/plugin.yaml`.

Bump the version only for **engine / interface / distribution-structure** changes — **not** for pure knowledge-content additions (new 转译 / cluster frameworks accumulate under CHANGELOG's `[未发布]` section and ship with the next real release). To cut a release: bump the three version strings → add a `CHANGELOG.md` entry → update the `当前版本 vX.Y.Z` line at the top of `README.md`. Keep `README.md` in sync with the current version.

## Conventions

- **Chinese first.** Prose, commit messages, and user-facing strings are Chinese. Keep `ensure_ascii=False` on every `json.dumps` (the API has a dedicated `ChineseJSONResponse` for this).
- **Per-directory READMEs are the navigation source of truth** — each layer (`methodology/`, `strategy/`, `accumulation_settle/`, and sub-layers) has its own `README.md`. Update it when you add files. READMEs must describe only what actually exists in the tree.
- Adding a new thought system → mirror the `reference/` + `inspiration/` (7-theme) structure under `methodology/<name>/`, add a `<name>-tools.yaml`, and wire `get_<name>_tools_for_cluster` / inspiration loaders into `router.py` + `_handle_analyze`.
- Place content by 用途/母题 (purpose/topic), not by date.
