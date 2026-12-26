# Structure and Writing Conventions

This repository now uses a theme-first structure for methodology notes.

## Core principle

Do not default to date-only folders for methodology writing.
Choose the practical application first, then place the file under the appropriate theme and subtheme.

## Current root

- `methodology/mao_zedong_thought/inspiration/`
  - `inspiration_on_embedded_coding/`
  - `inspiration_on_software_development/`
  - `inspiration_on_today_life/`
  - `inspiration_on_making_money/`
  - `inspiration_on_stock_investing/`
  - `inspiration_on_running_a_company/`
  - `inspiration_on_educational_undertakings/`

## Placement rules

### If the note is mainly about embedded engineering method
Place it under:
`methodology/mao_zedong_thought/inspiration/inspiration_on_embedded_coding/`

Then choose one:
- `engineering_strategy/`
- `debugging_and_fieldwork/`
- `system_analysis_and_architecture/`
- `team_process_and_knowledge/`
- `indexes/`

Use this only for embedded software, firmware, drivers, hardware-coupled debugging, board bring-up, field constraints, and related engineering work.

### If the note is mainly about general software development
Place it under:
`methodology/mao_zedong_thought/inspiration/inspiration_on_software_development/`

Then choose one:
- `product_strategy/`
- `user_research_and_requirements/`
- `architecture_and_engineering/`
- `iteration_and_delivery/`
- `team_process_and_quality/`
- `indexes/`

Use this for mobile apps, WeChat mini programs, frontend and backend products, web systems, product software teams, and general software engineering methodology.

### If the note is mainly about ordinary life in the present era
Place it under:
`methodology/mao_zedong_thought/inspiration/inspiration_on_today_life/`

Then choose one:
- `survival_strategy/`
- `judgement_and_decision/`
- `long_term_growth/`
- `cooperation_and_organization/`
- `hard_times/`
- `indexes/`

`hard_times/` is a **thematic series**, not an article-by-article folder: it is the curated "寒冬重读" series for people in a downturn (被裁员 / 失业 / 降薪 / 关店 / 行业不景气), each piece anchored on a few originals and linking back to the article notes. Send a reader there when they need one connected reading path through adversity rather than a single article's note; keep writing single-article notes into the four folders above.

### If the note is mainly about side-income, stock investing, business, or company building
Prefer these reserved themes:
- `inspiration_on_making_money/`
- `inspiration_on_stock_investing/`
- `inspiration_on_running_a_company/`

### If the note is mainly about education practice
Place it under:
`methodology/mao_zedong_thought/inspiration/inspiration_on_educational_undertakings/`

Then choose one:
- `student_understanding_and_guidance/`
- `classroom_and_teaching_design/`
- `teacher_growth_and_backbone/`
- `school_governance_and_crisis_response/`
- `school_coordination_and_organization/`

Use this for teaching design, classroom management, student guidance, teacher development, school governance, and related education work. Target audience: 体制内 educators (e.g. 初中政治老师).

Use them with this distinction:
- `inspiration_on_making_money/` -> side-income, monetization, freelance/service offers, content/IP commercialization, and副业赚钱 systems
- `inspiration_on_stock_investing/` -> stock-market investing, market observation, research discipline, position sizing, and risk control in二级市场
- `inspiration_on_running_a_company/` -> company operation, leadership, organization design, and strategic execution
- `inspiration_on_educational_undertakings/` -> education practice, school management, teaching design, teacher growth, and classroom governance for 体制内 educators

## Filename rules

- Use lowercase kebab-case English filenames
- Prefer sequence-first naming for article series
- Use `000-` for overviews and corpus summaries
- Thematic series pieces use a letter prefix plus an ordinal (`ht01-…`), never a bare number — see "Thematic series inside a theme" below
- Avoid date prefixes unless chronology itself is the main organizing principle

Examples:
- `001-on-protracted-war-long-cycle-embedded-software.md`
- `003-red-political-power-foothold-thinking.md`
- `000-mao-anthology-sequential-reading-overview.md`

## Sequential Mao article note style

For article-by-article inspiration notes in the Mao anthology sequence, prefer a unified long-form transfer style rather than brief card notes or YAML-only summaries.

Recommended skeleton:
- `# 从《原文》看……`
- `日期：YYYY-MM-DD`
- `原文对应：`
- `《原文标题》`
- `写作背景：`
- `说明：`
- `核心思想的当代转译：`
- numbered body sections such as `## 一、……` through `## 八、……`
- closing section such as `## 九、给今天……的一句落地建议`

Practical expectations:
- Do not stop at a short摘录 or a few bullets if the surrounding sequence uses fuller long-form transfer notes.
- Explain why the historical text mattered in its own moment, then translate it into today's practical scene.
- Keep one clear modern mainline per note; do not stack many weak mini-insights into one shallow page.
- Theme-specific notes may keep extra sections like self-check questions or related links, but those should be additions, not replacements for the core long-form structure.
- Prefer consistent human-readable prose over frontmatter-heavy templates when the surrounding sequence is prose-first.

## Thematic series inside a theme (non-article notes)

A theme may also hold a **curated series** that spans several originals and is organized around one situation rather than around one article (`inspiration_on_today_life/hard_times/` — "寒冬重读" — is the first one). Rules that keep it from being confused with the article sequence:

- **Naming.** The series gets its own sub-theme folder. Its overview is `000-<series>-…overview.md`. Pieces are `<abbr>NN-<topic>.md` (`ht01-…`, `ht02-…`): the letter prefix means the leading number is an ordinal within the series, never an article number. A bare `001-…` in a series folder would be misread as the note on article 001.
- **Skeleton.** Same long-form skeleton as above, with one difference: `原文对应：` lists every anchored original **on a single line**, each with its `主线编号 NNN`. The engine's excerpt takes the first content lines after the header, so one line of titles keeps the excerpt on the real opening sentence. `主线编号 NNN` is also what the quote test reads to find the anchor texts — every original quoted in the piece must be listed here.
- **Three-part marking.** Every direct quotation is written as `【原文】“…”` at the start of a line (or inside a table cell), attributed to its source: quotes at line start are followed by an attribution line `（《篇名》）` — consecutive quotes from the same original share one. The quote must come from the body of that original. When the words come from the edition's own editorial 题解 or end-notes (editor's words, not Mao's text), the attribution line must say so — `（《篇名》题解所引）`, `题注所引`, `注释所引` — and the prose should name the source as well. Quotes inside a table take their source from the paragraph just above the table, which names the original. The `……` inside a quote may only skip a footnote marker or a short passage (at most 120 characters apart in the original); to drop more, split it into two separately attributed quotes. `【背景】` marks the historical situation, `【转译】` marks the translator's analogy. Block quotes (`> `) are not used for Mao's text — only for a dated external statement, which must match the verified snapshot in `strategy/` word for word; the same holds for an external statement quoted inline in prose (name the speaker, and the quoted words must appear in that snapshot).
- **Evergreen content.** The methodology layer carries method only. Dated facts (a bill's status, who said what) live in `strategy/` under its 事实 / 主张 / 推演 discipline; a series piece links to them as a worked example.
- **Verification.** `tests/test_hard_times_content.py` enforces the above mechanically: every `【原文】` quote must be found verbatim **in the original it is attributed to** (not merely somewhere among the anchors), pieces in order and within the gap limit, and that original must appear in `原文对应：`; an attribution that does not name the 题解 / end-notes is matched against the body text only, so an editor's note cannot pass as Mao's text (the body is the file minus its `> ` 题解 lines and everything after 注　　释; two originals — 100 and 107 — carry their 题解 as a plain first paragraph and are stripped by number in the test, so a quote from either must come from after that paragraph). Every relative link must resolve, the skeleton must be present, the opening 800 characters must name the target situation (the engine scores on title + first 800 characters), and external statements — block quotes and inline quotes on a line that names the speaker — must match the `strategy/` snapshot word for word.

## Index maintenance

Whenever a new note is added:
1. update the local theme `index.md`
2. update any series index that links to the note
3. if the note changes the overall structure, update `methodology/mao_zedong_thought/inspiration/index.md`
4. a new piece of a thematic series also goes into the series' own `000-` overview (its map and by-situation index); it is **not** added to the sequential reading overview, which lists article-based notes only
