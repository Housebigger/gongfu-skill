"""「寒冬重读」系列（methodology/…/today_life/hard_times/）的内容纪律测试。

这个系列的三条硬规矩，在这里钉死：
  1. 每条标了【原文】的直引，必须能在 reference/ 原料库里逐字找到（允许用「……」省略中间）；  2. 文内每个相对链接的目标必须真实存在（防死链）；
  3. 每篇沿用长文骨架，且「说明」段前 900 字内点明适用处境词（引擎检索只看标题 + 正文前 800 字）。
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


def _anchor_numbers(text: str):
    """从头部「原文对应」块里取主线编号（如「主线编号 006」）。"""
    return re.findall(r"主线编号 (\d{3})", text)


_TAG = "\u3010\u539f\u6587\u3011"  # 【原文】
# 【原文】后面必须紧跟一条 “…” 引文；引文取到行尾、表格单元格边界或下一个【原文】为止，
# 这样带内层引号的句子（““实事”就是…”）也能整句核对，而同一行里别处的引号不会被误当成原文
_QUOTE_RE = re.compile(_TAG + r"\s*\u201c(.*?)\u201d(?=\s*(?:\||" + _TAG + r"|$))")


def _marked_quotes(text: str):
    """产出 (行号, 引文片段)。

    约定：每一处【原文】后面紧跟一条“…”直引（正文行首、表格单元格里都可以）；
    每个引文内的「……」拆成多段分别核对（用来跳过脚注序号或省略中间）。
    """
    for lineno, line in enumerate(text.split("\n"), 1):
        tags = line.count(_TAG)
        if not tags:
            continue
        quotes = _QUOTE_RE.findall(line)
        if len(quotes) != tags:
            yield lineno, None  # 有【原文】后面没跟着 “…” 引文——由测试报错
        for quote in quotes:
            for piece in quote.split("……"):
                piece = piece.strip()
                if piece:
                    yield lineno, piece


class TestHardTimesQuotes(unittest.TestCase):
    """规矩 1：【原文】直引必须逐字出自原料库。"""

    def test_series_has_notes(self):
        self.assertTrue(_series_notes(), f"系列目录缺正文：{SERIES_DIR}")

    def test_every_marked_quote_exists_in_reference(self):
        checked = 0
        for note in _series_notes():
            text = note.read_text(encoding="utf-8")
            numbers = _anchor_numbers(text)
            corpus = "\n".join(_reference_text(n) for n in numbers)
            for lineno, piece in _marked_quotes(text):
                where = f"{note.name}:{lineno}"
                self.assertIsNotNone(piece, f"{where}: 有【原文】标记，后面却没有紧跟 “…” 引文")
                self.assertIn(piece, corpus, f"{where}: 直引在原料库原文 {numbers} 中找不到：{piece!r}")
                checked += 1
        # 六篇里每篇都直引了原文；一条都没有说明标记约定被破坏了
        self.assertGreater(checked, 0, "系列里没有任何【原文】直引——标记约定被破坏了")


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
            self.assertGreaterEqual(hit, 2, f"{note.name}: 前 900 字内处境词不足（命中 {hit} 个）")


class TestExternalQuotes(unittest.TestCase):
    """规矩 4：系列里唯一允许的非原文直引，是带日期的外部声明（ht04 引的行业协会声明两句），
    它们必须与战略库时局快照里已核对过的文字逐字一致——系列自己不另存一份未经核对的版本。"""

    SNAPSHOT = (REPO_ROOT / "strategy" / "semiconductor_outlook"
                / "10-时局更新-美国出口管制现代化法案与各方反应.md")

    def test_block_quotes_match_the_strategy_snapshot(self):
        snapshot = self.SNAPSHOT.read_text(encoding="utf-8")
        for note in _series_notes():
            for lineno, line in enumerate(note.read_text(encoding="utf-8").split("\n"), 1):
                if line.startswith("> "):
                    quoted = line[2:].strip()
                    self.assertIn(quoted, snapshot,
                                  f"{note.name}:{lineno}: 引用块与战略库时局快照不一致：{quoted!r}")


if __name__ == "__main__":
    unittest.main()
