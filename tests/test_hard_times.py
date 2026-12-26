"""「寒冬重读」系列的引擎接通（v1.9.0）。

三件事：
  1. 处境线索（裁员 / 失业 / 降薪 / 关店 / 欠薪…）：既无意图又无行业时不再空转，救回 problem-diagnosis；
     已有路由的句子不变；危机检测仍然最先执行。
  2. analyze 命中处境线索时注入 hard_times 打法卡片（evergreen，故意没有 cluster_match）。
  3. 财务诚实性：『存款快见底』『存款不多』不再被判成『有结余』而捏造出『经济缓冲』这个优势。
"""

import unittest

from tests import bootstrap  # noqa: F401 —— 加载引擎（合成包方式）
from tests.bootstrap import REPO_ROOT, consult, router, triage

# reading_map / quote_source 里的路径都相对于 today_life 主题目录
TODAY_LIFE_DIR = (REPO_ROOT / "methodology" / "mao_zedong_thought" / "inspiration"
                  / "inspiration_on_today_life")

CLOSE_SHOP = "经济下行，店里生意惨淡，快撑不住了，要不要关店"
UNEMPLOYED = "失业半年了，存款快见底，很迷茫"
PLAIN = "我38岁做芯片封测十年，怕被替代，也想搞点副业"


def routed(text: str) -> dict:
    """triage 的正常路由结果；特殊态直接抛出，避免测试误把特殊态当正常路由。"""
    result = triage(text)
    assert "special_handling" not in result, f"未预期进入特殊态 {result.get('special_handling')}: {text!r}"
    return result


def cues_of(text: str) -> list:
    return routed(text)["extracted_info"]["hard_times_cues"]


class TestHardTimesRouting(unittest.TestCase):
    """处境线索与路由。"""

    def test_distress_without_intent_or_industry_no_longer_idles(self):
        # v1.8.1 及之前：这句话识别不出意图也识别不出行业，只回『请补充信息』
        result = routed(CLOSE_SHOP)
        self.assertEqual(result["route_to"], ["problem-diagnosis"])
        self.assertEqual([i["intent"] for i in result["detected_intents"]], ["困境迷茫"])
        self.assertGreaterEqual(set(cues_of(CLOSE_SHOP)), {"关店", "生意惨淡", "撑不住"})

    def test_bare_layoff_is_routed_and_reports_only_the_longest_cue(self):
        result = routed("上个月被裁员了")
        self.assertEqual(result["route_to"], ["problem-diagnosis"])
        # 『被裁员』命中时不再同时报它的子串『被裁』『裁员』
        self.assertEqual(result["extracted_info"]["hard_times_cues"], ["被裁员"])

    def test_existing_routes_are_unchanged(self):
        # 已有意图的句子：路由不变，只多记录一条处境线索（analyze 据此注入打法卡片）
        result = routed("被裁员了，想转行做养老")
        self.assertEqual(result["route_to"], ["growth-planner"])
        self.assertEqual(result["extracted_info"]["hard_times_cues"], ["被裁员"])

    def test_industry_still_wins_over_cue_rescue(self):
        # 救援只在『既无意图又无行业』时生效；识别得出行业的，仍按原逻辑走行业判断
        result = routed("被裁员了，我是做芯片封测的")
        self.assertEqual(result["route_to"], ["industry-scan"])
        self.assertEqual(result["extracted_info"]["hard_times_cues"], ["被裁员"])

    def test_plain_sentence_carries_no_cue(self):
        self.assertEqual(cues_of(PLAIN), [])

    def test_denial_worry_and_hypothesis_are_not_a_current_situation(self):
        # 处境词出现在否认 / 担心 / 假设里时，不是当事人的现状——不能替用户说一句他没说的话。
        # 直接测线索函数：没有线索的短句照旧走 need_more_info，那是原有行为
        for text, expected in (
            ("我没有被裁员，只是降薪了", ["降薪"]),
            ("不是被裁员，是合同到期了", []),
            ("我们公司说了不会裁员", []),
            ("我很怕被裁员，最近睡不好", []),
            ("如果失业了怎么办", []),
            ("万一以后关店了，孩子学费怎么办", []),
            ("会不会被裁员，谁也说不准", []),
        ):
            with self.subTest(text=text):
                self.assertEqual(router._hard_times_cues(text), expected)

    def test_dilemma_and_forced_choice_are_current(self):
        # 『要不要关店』是两难，『不得不关店』是被动的处境，『无法经营只能关店』里的『无』离得远——都算现状
        self.assertEqual(router._hard_times_cues("纠结要不要关店回老家"), ["关店"])
        self.assertEqual(router._hard_times_cues("房租太高了，不得不关店"), ["关店"])
        self.assertEqual(router._hard_times_cues("实在无法经营了，只能关店"), ["关店"])

    def test_optimizing_a_process_is_not_a_layoff(self):
        self.assertEqual(router._hard_times_cues("今年公司的流程被优化了两次"), [])
        self.assertEqual(router._hard_times_cues("我被优化了，N+1"), ["被优化了"])

    def test_denial_still_leaves_a_real_cue_in_a_routed_sentence(self):
        # 走完整路由：否认了被裁、只承认降薪的人，画像里只能出现降薪
        self.assertIn("处境：降薪", consult("我没有被裁员，只是降薪了，很迷茫")["user_profile"])

    def test_crisis_still_comes_first(self):
        result = triage("我被裁员了，想自杀")
        self.assertEqual(result.get("special_handling"), "crisis")
        self.assertEqual(result.get("route_to"), [])


class TestHardTimesFinances(unittest.TestCase):
    """『有是有一点，但正在见底』不是『有结余』。"""

    def _finances(self, text: str):
        # 短句本身没有意图会进 need_more_info；前置一个困境词让它走正常路由，只看财务抽取
        return routed("不知道该怎么办，" + text)["extracted_info"]["finances"]

    def test_draining_savings_read_as_tight(self):
        for text in ("存款快见底", "存款不多，要省着点花", "有点存款，快花光了",
                     "每月结余不多", "攒的钱快没了", "存款所剩无几"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "紧张")

    def test_real_savings_still_read_as_solvent(self):
        # 孪生句：同样出现『存款 / 结余 / 攒』，但后面没有见底的限定词
        for text in ("有存款，够用两年", "这些年攒了点钱", "存款有二十万", "每月有结余"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "有结余")

    def test_negation_guard_unchanged(self):
        self.assertIsNone(self._finances("没存款"))
        self.assertIsNone(self._finances("没什么存款"))

    def test_tight_finances_never_becomes_a_strength(self):
        # v1.8.1 及之前：『存款快见底』→ 有结余 → 捏造出『有一定的经济缓冲』
        d = consult(UNEMPLOYED, "analyze")
        strengths = d["knowledge_context"]["user_strengths"]
        self.assertFalse(any("经济缓冲" in s for s in strengths), strengths)

    def test_tight_finances_counts_as_answered(self):
        d = consult(UNEMPLOYED)
        self.assertIn("财务：紧张", d["user_profile"])
        self.assertNotIn("finances", d["completeness"]["missing_fields"])


class TestHardTimesToolkit(unittest.TestCase):
    """hard-times-tools.yaml 的契约与注入。"""

    def test_toolkit_contract(self):
        toolkit = router.get_hard_times_toolkit()
        self.assertEqual(set(toolkit), {"mindset_tools", "reading_map", "honest_boundaries"})
        self.assertNotIn("cluster_match", router._HARD_TIMES, "按处境注入，不按集群——勿补 cluster_match")
        self.assertTrue(toolkit["mindset_tools"])
        self.assertTrue(toolkit["honest_boundaries"])
        for tool in toolkit["mindset_tools"]:
            for field in ("step", "principle", "one_liner", "quote_source"):
                self.assertTrue(tool.get(field), f"心法步骤缺 {field}: {tool}")
            # 防死链：每一步都要能追到一篇真实存在的转译
            self.assertTrue((TODAY_LIFE_DIR / tool["quote_source"]).exists(),
                            f"quote_source 不存在: {tool['quote_source']}")
        for situation, paths in toolkit["reading_map"].items():
            self.assertTrue(paths, f"reading_map『{situation}』是空的")
            for path in paths:
                self.assertTrue((TODAY_LIFE_DIR / path).exists(), f"reading_map 死链: {path}")

    def test_steps_are_ordered_situation_first_and_steadying_last(self):
        steps = [t["quote_source"] for t in router.get_hard_times_toolkit()["mindset_tools"]]
        self.assertTrue(steps[0].startswith("hard_times/ht01"), steps)
        self.assertTrue(steps[-1].startswith("hard_times/ht04"), steps)

    def test_analyze_injects_toolkit_when_cued(self):
        d = consult(CLOSE_SHOP, "analyze")
        self.assertIn("hard_times", d["knowledge_context"])
        self.assertIn("先接住处境", d["execution_guide"])

    def test_analyze_without_cue_has_no_toolkit(self):
        d = consult(PLAIN, "analyze")
        self.assertNotIn("hard_times", d["knowledge_context"])
        self.assertNotIn("先接住处境", d["execution_guide"])

    def test_intake_profile_names_the_situation(self):
        self.assertIn("处境：被裁员", consult("上个月被裁员了")["user_profile"])

    def test_cues_do_not_overlap_with_crisis_or_exhaustion_words(self):
        # 处境词只描述处境；情绪危机与耗竭走各自的既有词表，两套词表不混用
        signals = router._METHODOLOGY["crisis_signals"]
        for cue in router._HARD_TIMES["cues"]:
            for word in signals.get("危机", []) + signals.get("耗竭", []):
                self.assertNotIn(cue, word, f"处境词 {cue!r} 落在情绪词 {word!r} 里")
                self.assertNotIn(word, cue, f"情绪词 {word!r} 落在处境词 {cue!r} 里")

    def test_inspiration_retrieval_finds_the_series(self):
        # 引擎检索毛泽东启发库时，处境句至少能带出一篇『寒冬重读』（path 相对于 inspiration/ 根目录）
        hits = router.get_mao_inspiration("被裁员了，失业半年，很迷茫", None, limit=3)
        self.assertTrue(any("hard_times/" in h["path"] for h in hits), hits)
        # 摘录要落到正文（写作背景的第一句），不能是一串书名——模型是看着摘录决定读不读的
        series = [h for h in hits if "hard_times/" in h["path"]]
        self.assertTrue(all("《" not in h["excerpt"][:12] for h in series), series)


if __name__ == "__main__":
    unittest.main()
