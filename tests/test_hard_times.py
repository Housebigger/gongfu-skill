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

    # ── 处境词的「现状」守卫 ────────────────────────────────────────────────
    # 原则：处境词只在说的是当事人自己的现状时才算数；宁可不记，不捏造。
    # 下面的句子大多是独立终审第一轮用来攻破守卫的（NOT_READY），每一条都钉在这里。
    # 直接测线索函数——没有线索的短句照旧走 need_more_info，那是原有行为。

    def _cues(self, text: str) -> list:
        return router._hard_times_cues(text)

    def test_denial_before_or_after_the_cue_is_not_current(self):
        for text in ("不是被裁员，是合同到期了", "我们公司说了不会裁员", "裁员名单上没有我", "裁员没轮到我",
                     "我们公司裁员了但我没事", "不考虑关店", "没想过关店", "不打算关店", "不要关店，再撑撑",
                     "被辞退了没", "我可能要被裁员", "听说公司要裁员"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_worry_hearsay_and_hypothesis_are_not_current(self):
        # 假设词、担心词、传闻词可以离处境词很远：『如果店里继续亏下去只能关店了』
        for text in ("我很怕被裁员，最近睡不好", "就怕公司倒闭", "怕哪天失业", "担心哪天被裁员",
                     "如果失业了怎么办", "万一以后关店了，孩子学费怎么办", "万一还不上钱只能关店了怎么办",
                     "如果店里继续亏下去只能关店了", "如果有一天我被裁员了", "会不会被裁员，谁也说不准",
                     "新闻里都在说裁员潮", "我现在每天提心吊胆，就怕失业"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_someone_else_or_a_topic_is_not_current(self):
        for text in ("朋友被裁员了，我怎么安慰他", "我是做招聘的，帮公司做裁员沟通", "闺蜜降薪了", "哥哥失业在家",
                     "隔壁店倒闭了", "他被优化掉了", "我想了解裁员赔偿怎么算", "下岗职工再就业有什么政策",
                     "裁员的事就不提了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_near_miss_is_not_current(self):
        for text in ("差点被裁", "差点就关店了", "差点失业", "幸亏没被裁员"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_denial_only_keeps_the_real_cue(self):
        self.assertEqual(self._cues("我没有被裁员，只是降薪了"), ["降薪"])
        # 走完整路由：画像里只能出现降薪
        self.assertIn("处境：降薪", consult("我没有被裁员，只是降薪了，很迷茫")["user_profile"])

    def test_dilemma_forced_choice_and_distant_negation_are_current(self):
        # 『要不要关店』是两难，『不得不关店』是被动的处境；
        # 『实在无法经营了，只能关店』『没法经营只能关店了』里的否定字离『关店』远，与它无关
        for text in ("纠结要不要关店回老家", "房租太高了，不得不关店", "实在无法经营了，只能关店", "没法经营只能关店了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), ["关店"])

    def test_own_situation_is_current_even_next_to_a_negation_shaped_word(self):
        self.assertEqual(self._cues("我被公司裁员了"), ["裁员"])
        self.assertEqual(self._cues("同事被裁员了，我也被裁了"), ["被裁"])
        self.assertEqual(self._cues("被裁员了，赔偿怎么算"), ["被裁员"])
        self.assertEqual(self._cues("我们都被裁员了"), ["被裁员"])
        self.assertEqual(self._cues("降薪不到一成"), ["降薪"])
        self.assertEqual(self._cues("失业半年了，一直没找到工作"), ["失业", "没找到工作"])

    def test_each_occurrence_is_judged_on_its_own(self):
        # 前一处是当年的设想，后一处是今天的现实
        self.assertEqual(self._cues("以前想过如果有一天失业了就回老家，现在真的失业了"), ["失业"])
        self.assertEqual(self._cues("公司倒闭了我失业了"), ["失业", "倒闭"])

    def test_layoff_and_wage_synonyms_are_cues(self):
        for text, expected in (("公司把我裁了", ["把我裁了"]), ("被辞退了", ["被辞退"]), ("被解雇了", ["被解雇"]),
                               ("下岗了", ["下岗"]), ("拖欠工资三个月", ["拖欠工资"]), ("工资拖欠三个月", ["工资拖欠"]),
                               ("发不出工资", ["发不出工资"]), ("上周被优化，赔偿没谈好", ["被优化"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_optimizing_a_non_person_is_not_a_layoff(self):
        for text in ("今年公司的流程被优化了两次", "简历被优化了", "提示词被优化了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        self.assertEqual(self._cues("我被优化了，N+1"), ["被优化了"])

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
                     "每月结余不多", "攒的钱快没了", "存款所剩无几",
                     "存款告急", "存款只剩下一点点", "存款只剩一点", "结余勉强够用"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "紧张")

    def test_real_savings_still_read_as_solvent(self):
        # 孪生句：同样出现『存款 / 结余 / 攒』，但后面没有见底的限定词；
        # 或者限定词说的是别的东西（信用卡），或者紧跟着缓和的说法（够用三年）
        for text in ("有存款，够用两年", "这些年攒了点钱", "存款有二十万", "每月有结余", "还有点存款",
                     "存款不多但够用三年", "存款不多，但都是定期，利息够生活",
                     "存款三万，信用卡花光了", "存款没花完"):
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
        guide = d["execution_guide"]
        self.assertIn("先接住处境", guide)
        # 接住处境这一步要把卡片里的五条诚实边界都点到（含欠薪 / 劳动纠纷找法律援助那条）
        for must in ("类比", "时间表", "局势", "荐股", "法律援助"):
            self.assertIn(must, guide.split("\n")[0], must)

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
