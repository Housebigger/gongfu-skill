"""「寒冬重读」系列（methodology/…/today_life/hard_times/）的内容纪律测试。

四条硬规矩，在这里钉死：
  1. 每条标了【原文】的直引，必须逐字出自它自己标注的那一篇原文：各段顺序不变，
     省略号两侧在原文里相隔不超过 MAX_OMIT_GAP 字；标注的那一篇必须列在该篇头部的「原文对应」里
     （只拿全部锚点拼成一个大语料来查是不够的——那样把乙篇的话标成甲篇也能过）；
     出处行没有点明「题解 / 题注 / 注释」的，直引必须出自正文（题解和文末注释是编者的话，不是毛泽东的正文）；
  2. 文内每个相对链接的目标必须真实存在（防死链）；
  3. 六篇正文沿用长文骨架，且「说明」段前 800 字内点明适用处境词（引擎检索只看标题 + 正文前 800 字）；
  4. 带日期的外部声明（引用块，或正文里点了说话的人又用引号引的话）必须与战略库时局快照逐字一致。
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MAO_ROOT = REPO_ROOT / "methodology" / "mao_zedong_thought"
SERIES_DIR = MAO_ROOT / "inspiration" / "inspiration_on_today_life" / "hard_times"
REF_DIR = MAO_ROOT / "reference"

# 引擎 _score_cached_inspiration 检索时用的处境词——系列每篇的「说明」段至少要命中其中几个
SCENARIO_WORDS = ("裁员", "失业", "降薪", "生意难做", "关店", "欠薪", "不景气", "寒冬")
SKELETON_MARKERS = ("日期：", "原文对应：", "写作背景：", "说明：", "核心思想的当代转译：")
# 直引里的「……」只许跳过脚注序号或一小段；要跳过更长的，拆成两条分别标注
MAX_OMIT_GAP = 120

# 原文标题里的注释序号，如「新华日报⑴记者」（带圈 ①–⑳ 与括号 ⑴–⒇ 两种写法）
_FOOTNOTE_MARK = re.compile("[\u2460-\u2487]")


def _norm_title(title: str) -> str:
    return _FOOTNOTE_MARK.sub("", title).replace("\u3008", "\u300a").replace("\u3009", "\u300b")


def _reference_titles():
    """规范化后的篇名 → 主线编号（「星星之火，可以燎原」→ 006），以原文文件的首行为准。"""
    titles = {}
    for path in sorted(REF_DIR.glob("[0-9][0-9][0-9]-*.md")):
        first_line = path.read_text(encoding="utf-8").split("\n")[0]
        titles[_norm_title(first_line.lstrip("# ").strip())] = path.name[:3]
    return titles


_REFERENCE_TITLES = _reference_titles()


def _series_notes():
    """系列正文（总览 + 各篇）；目录还没建或还没内容时返回空，由专门测试报错。"""
    if not SERIES_DIR.exists():
        return []
    return sorted(p for p in SERIES_DIR.glob("*.md")
                  if p.name not in ("README.md", "index.md"))


def _reference_text(number: str) -> str:
    matches = sorted(REF_DIR.glob(f"{number}-*.md"))
    if len(matches) != 1:
        raise AssertionError(f"reference/ 里编号 {number} 的原文应有且只有一份，实际 {len(matches)} 份")
    return matches[0].read_text(encoding="utf-8")


# 原文文件的版式：开头的「> 」行是题解，文末「注　　释」之后是注释——都是编者的话。
# 少数几篇的题解是日期下面的第一个普通段落，版式上与正文无异，只能按编号记下
_NOTE_HEADING_RE = re.compile(r"^\s*注\s*释\s*$", re.M)
_PLAIN_EDITORIAL_NOTE = {"100", "107"}


def _reference_body(text: str, number: str) -> str:
    """去掉题解和文末注释，只留毛泽东的正文。"""
    text = _NOTE_HEADING_RE.split(text)[0]
    lines = [line for line in text.split("\n") if not line.lstrip().startswith(">")]
    if number in _PLAIN_EDITORIAL_NOTE:
        date = next(i for i, line in enumerate(lines) if line.startswith("（"))   # 第二行：写作日期
        end = date + 1
        while end < len(lines) and not lines[end].strip():
            end += 1
        start = end
        while end < len(lines) and lines[end].strip():
            end += 1
        lines = lines[:start] + lines[end:]
    return "\n".join(lines)


def _anchor_numbers(text: str):
    """从头部「原文对应」块里取主线编号（如「主线编号 006」）。"""
    return re.findall(r"主线编号 (\d{3})", text)


_TAG = "\u3010\u539f\u6587\u3011"  # 【原文】
# 【原文】后面必须紧跟一条 “…” 引文；引文取到行尾、表格单元格边界或下一个【原文】为止，
# 这样带内层引号的句子（““实事”就是…”）也能整句核对，而同一行里别处的引号不会被误当成原文
_QUOTE_RE = re.compile(_TAG + r"\s*\u201c(.*?)\u201d(?=\s*(?:\||" + _TAG + r"|$))")
# 出处行：（《篇名》），可以带一句说明，如（《反对本本主义》题注所引）
_ATTRIBUTION_RE = re.compile(r"^（(《.*》)(.*?)）$")
_TITLE_IN_PROSE_RE = re.compile(r"《([^《》\u3008\u3009]+)》")
# 出处行的说明里点了这几个词，才允许到题解和注释里去找这句话
_EDITORIAL_RE = re.compile(r"题解|题注|注释")


def _attributed_quotes(text: str):
    """产出 (行号, [引文片段], 标注篇名, 出处说明)。

    标注约定：
      - 正文行首的直引：往下找第一个非空行（跳过空行和连着的其他直引行），它必须是「（《篇名》）」——
        连着引同一篇的几条直引共用这一个出处行；
      - 表格单元格里的直引：以表格上方那一段里点到的篇名为准（没有出处说明）。
    每个引文内的「……」拆成多段，由测试按原顺序和间距核对。
    """
    lines = text.split("\n")
    table_starts, start = {}, None
    for idx, line in enumerate(lines, 1):
        if line.lstrip().startswith("|"):
            start = start or idx
            table_starts[idx] = start
        else:
            start = None

    for lineno, line in enumerate(lines, 1):
        tags = line.count(_TAG)
        if not tags:
            continue
        quotes = _QUOTE_RE.findall(line)
        if len(quotes) != tags:
            yield lineno, None, None, ""
        source, note = "", ""
        if lineno in table_starts:
            idx = table_starts[lineno] - 2  # 表格上一行（跳过空行）
            while idx >= 0 and not lines[idx].strip():
                idx -= 1
            paragraph = []
            while idx >= 0 and lines[idx].strip():
                paragraph.insert(0, lines[idx])
                idx -= 1
            known = [t for t in _TITLE_IN_PROSE_RE.findall("\n".join(paragraph))
                     if _norm_title(t) in _REFERENCE_TITLES]
            source = known[-1] if known else ""
        else:
            idx = lineno  # 下一行
            while idx < len(lines) and (not lines[idx].strip() or lines[idx].lstrip().startswith(_TAG)):
                idx += 1
            match = _ATTRIBUTION_RE.match(lines[idx].strip()) if idx < len(lines) else None
            if match:
                source, note = match.group(1)[1:-1], match.group(2)
        for quote in quotes:
            pieces = [p.strip() for p in quote.split("……") if p.strip()]
            yield lineno, pieces, source, note


def _pieces_in_order(reference: str, pieces, max_gap: int) -> bool:
    """各段按原顺序出现在 reference 里，相邻两段之间在原文里相隔不超过 max_gap 字。"""
    start = reference.find(pieces[0])
    while start != -1:
        end = start + len(pieces[0])
        for piece in pieces[1:]:
            nxt = reference.find(piece, end)
            if nxt == -1 or nxt - end > max_gap:
                break
            end = nxt + len(piece)
        else:
            return True
        start = reference.find(pieces[0], start + 1)
    return False


class TestHardTimesQuotes(unittest.TestCase):
    """规矩 1：【原文】直引必须逐字出自它自己标注的那一篇原文。"""

    def test_series_has_notes(self):
        self.assertTrue(_series_notes(), f"系列目录缺正文：{SERIES_DIR}")

    def test_every_marked_quote_comes_from_the_article_it_is_attributed_to(self):
        checked = 0
        for note in _series_notes():
            text = note.read_text(encoding="utf-8")
            anchors = _anchor_numbers(text)
            for lineno, pieces, source, note_text in _attributed_quotes(text):
                where = f"{note.name}:{lineno}"
                self.assertIsNotNone(pieces, f"{where}: 有【原文】标记，后面却没有紧跟 “…” 引文")
                self.assertTrue(
                    source,
                    f"{where}: 直引没有标注出处——正文里的直引，下面一行写（《篇名》）或与上一条共用出处行；"
                    f"表格里的直引，在表格上方那一段点明篇名")
                number = _REFERENCE_TITLES.get(_norm_title(source))
                self.assertIsNotNone(number, f"{where}: 标注的篇名在 reference/ 里找不到：《{source}》")
                self.assertIn(number, anchors,
                              f"{where}: 引了《{source}》，但本篇头部「原文对应」没有列主线编号 {number}")
                reference = _reference_text(number)
                if not _EDITORIAL_RE.search(note_text):
                    reference = _reference_body(reference, number)
                self.assertTrue(
                    _pieces_in_order(reference, pieces, MAX_OMIT_GAP),
                    f"{where}: 直引在《{source}》（{number}）的正文里按顺序找不到，或省略号两侧相隔超过 "
                    f"{MAX_OMIT_GAP} 字：{'……'.join(pieces)!r}"
                    + ("" if _EDITORIAL_RE.search(note_text) else "（题解或注释里的话，出处行要写明「题解所引 / 题注所引 / 注释所引」）"))
                checked += 1
        # 六篇里每篇都直引了原文；一条都没有说明标记约定被破坏了
        self.assertGreater(checked, 0, "系列里没有任何【原文】直引——标记约定被破坏了")

    def test_editorial_notes_cannot_pass_as_body_text(self):
        """编者的话（题解、文末注释）不能冒充正文：出处行没点明的话，只能在正文里找到。"""
        ref = _reference_text("067")
        note_quote = ["精简机关，充实连队，加强基层"]
        self.assertTrue(_pieces_in_order(ref, note_quote, MAX_OMIT_GAP))       # 注释〔1〕里确实有
        self.assertFalse(_pieces_in_order(_reference_body(ref, "067"), note_quote, MAX_OMIT_GAP))
        body_quote = ["气候变化了，衣服必须随着变化。"]
        self.assertTrue(_pieces_in_order(_reference_body(ref, "067"), body_quote, MAX_OMIT_GAP))
        self.assertTrue(_EDITORIAL_RE.search("注释所引"))
        self.assertTrue(_EDITORIAL_RE.search("题解所引"))
        self.assertTrue(_EDITORIAL_RE.search("题注所引"))
        self.assertFalse(_EDITORIAL_RE.search("第二段"))

    def test_plain_editorial_notes_are_stripped_by_number(self):
        """100 / 107 的题解是日期下面的第一个普通段落（编者的话），按编号剥掉；别的地方不再有这种版式。"""
        for number in sorted(_PLAIN_EDITORIAL_NOTE):
            text = _reference_text(number)
            first = text.split("\n")[3]
            self.assertTrue(first.startswith("\u3000\u3000"), f"{number}: 第 4 行应是普通段落，实际 {first[:12]!r}")
            self.assertNotIn(first.strip()[:16], _reference_body(text, number), f"{number}: 题解没有被剥掉")
            self.assertIn(first.strip()[:16], text)
        # 076 的第一个段落是毛泽东的正文（讲话的开头），不在名单里，不能被剥
        body = _reference_body(_reference_text("076"), "076")
        self.assertIn(_reference_text("076").split("\n")[3].strip()[:16], body)

    def test_order_and_gap_check_has_teeth(self):
        """规矩 1 的检查本身要能抓住「顺序颠倒」和「隔着半篇拼起来」。"""
        ref = _reference_text("077")
        first = "你说的办法对人民有好处，我们就照你的办。"
        second = "我们的同志在困难的时候，要看到成绩，要看到光明，要提高我们的勇气。"
        # 这两句在原文里各只出现一次，先后隔着远超 MAX_OMIT_GAP 的一段
        self.assertEqual((ref.count(first), ref.count(second)), (1, 1))
        gap = ref.find(second) - (ref.find(first) + len(first))
        self.assertGreater(gap, MAX_OMIT_GAP)
        self.assertTrue(_pieces_in_order(ref, [first, second], gap))
        self.assertTrue(_pieces_in_order(ref, [second], MAX_OMIT_GAP))
        self.assertFalse(_pieces_in_order(ref, [second, "原文里没有的话"], MAX_OMIT_GAP))
        # 顺序颠倒不算数
        self.assertFalse(_pieces_in_order(ref, [second, first], gap))
        # 隔着一段拼成一条不算数
        self.assertFalse(_pieces_in_order(ref, [first, second], MAX_OMIT_GAP))


class TestHardTimesLinks(unittest.TestCase):
    """规矩 2：相对链接不能是死链。"""

    def test_relative_links_resolve(self):
        for note in _series_notes():
            text = note.read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^)]+)\)", text):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                path_part = target.split("#", 1)[0]
                resolved = (note.parent / path_part).resolve()
                self.assertTrue(resolved.exists(),
                                f"{note.name}: 死链 {target!r} → {resolved}")


class TestHardTimesSkeleton(unittest.TestCase):
    """规矩 3：长文骨架 + 「说明」段点明处境词。"""

    def test_skeleton_markers_present(self):
        for note in _series_notes():
            text = note.read_text(encoding="utf-8")
            if note.name.startswith("000-"):
                continue  # 总览是导航页，不套逐篇骨架
            for marker in SKELETON_MARKERS:
                self.assertIn(marker, text, f"{note.name}: 缺骨架行 {marker!r}")
            closing = [h for h in re.findall(r"^## .*$", text, flags=re.M) if "落地建议" in h]
            self.assertTrue(closing, f"{note.name}: 缺收尾小节「给今天……的一句落地建议」")

    def test_opening_names_the_situation(self):
        """引擎只拿「标题 + 正文前 800 字」打分（_load_inspiration_dir），所以适用处境要写在最前面。"""
        for note in _series_notes():
            head = note.read_text(encoding="utf-8")[:800]
            hit = sum(1 for w in SCENARIO_WORDS if w in head)
            self.assertGreaterEqual(hit, 2, f"{note.name}: 前 800 字内处境词不足（命中 {hit} 个）")


class TestExternalQuotes(unittest.TestCase):
    """规矩 4：带日期的外部声明——引用块里的，以及正文里点了说话的人又用引号引的——
    必须与战略库时局快照里已核对过的文字逐字一致；系列自己不另存一份未经核对的版本。"""

    SNAPSHOT = (REPO_ROOT / "strategy" / "semiconductor_outlook"
                / "10-时局更新-美国出口管制现代化法案与各方反应.md")
    # 外部说话的人：正文行里点到他们、又用引号引了话，这句话就要受检
    SPEAKER_WORDS = ("协会", "锐评", "商务部", "阿斯麦", "欧盟", "外交部", "议员", "总统", "特朗普")
    INLINE_QUOTE_RE = re.compile("\u201c([^\u201d]{8,})\u201d")

    def test_block_quotes_match_the_strategy_snapshot(self):
        snapshot = self.SNAPSHOT.read_text(encoding="utf-8")
        for note in _series_notes():
            for lineno, line in enumerate(note.read_text(encoding="utf-8").split("\n"), 1):
                if line.startswith("> "):
                    quoted = line[2:].strip()
                    self.assertIn(quoted, snapshot,
                                  f"{note.name}:{lineno}: 引用块与战略库时局快照不一致：{quoted!r}")

    def test_inline_external_quotes_match_the_strategy_snapshot(self):
        snapshot = self.SNAPSHOT.read_text(encoding="utf-8")
        checked = 0
        for note in _series_notes():
            for lineno, line in enumerate(note.read_text(encoding="utf-8").split("\n"), 1):
                if line.startswith("> ") or _TAG in line:
                    continue
                if not any(word in line for word in self.SPEAKER_WORDS):
                    continue
                for fragment in self.INLINE_QUOTE_RE.findall(line):
                    checked += 1
                    self.assertIn(fragment, snapshot,
                                  f"{note.name}:{lineno}: 正文里的外部引语与战略库时局快照不一致：{fragment!r}")
        self.assertGreater(checked, 0, "系列里没有行内的外部引语——检查对象丢了，规则需要重新确认")


if __name__ == "__main__":
    unittest.main()
