"""引擎回归：路由 / 抽取 / 完整度 / 知识注入 / 对外契约 / 稳定标识符。

每条断言对应一项对外承诺，来源：skills/gongfu-skill/SKILL.md「测试用例」
+ CHANGELOG v1.6.0 / v1.8.0 已声明的修复。改引擎前先跑这一套。
危机路径单独在 test_crisis_safety.py。
"""

import json
import unittest

from tests import bootstrap
from tests.bootstrap import REPO_ROOT, consult, router, tools, triage

# 六类能力（route_to 取值）——稳定标识符，只增不改键
ROUTE_VALUES = [
    "problem-diagnosis", "industry-scan", "startup-feasibility",
    "growth-planner", "collaboration-match", "opportunity-radar",
]


def extracted(text: str) -> dict:
    """triage 的抽取结果；特殊态直接抛出，避免测试误把特殊态当正常路由。"""
    result = triage(text)
    assert "extracted_info" in result, f"未预期进入特殊态 {result.get('special_handling')}: {text!r}"
    return result["extracted_info"]


class TestSkillDocCases(unittest.TestCase):
    """SKILL.md「测试用例」1–5，文档以引擎真实返回为准。"""

    def test_case_1_multi_intent(self):
        d = consult("我38岁做芯片封测十年，怕被替代，也想搞点副业")
        self.assertEqual((d["type"], d["phase"]), ("intake", "assessing"))
        # v1.8.0 给趋势前瞻补了「被替代」→ 第三个意图；文档同步于此
        self.assertEqual(d["detected_intents"], ["困境迷茫", "创业意向", "趋势前瞻"])
        self.assertEqual(d["route_to"], ["problem-diagnosis", "startup-feasibility", "opportunity-radar"])
        self.assertEqual(d["user_profile"], "行业：A-先进制造与硬科技 ｜ 具体方向：芯片 ｜ 年龄：38岁")
        self.assertFalse(d["completeness"]["ready"])
        self.assertEqual(d["completeness"]["missing_fields"], ["finances", "family"])
        self.assertIn("经济上压力大不大", d["completeness"]["next_question"])

    def test_case_2_industry_without_intent(self):
        d = consult("我在光伏电站做运维")
        self.assertEqual((d["type"], d["phase"]), ("intake", "ready_to_analyze"))
        self.assertEqual(d["route_to"], ["industry-scan"])
        self.assertEqual(d["detected_intents"], [])
        self.assertIn("C-绿色能源全链", d["user_profile"])

    def test_case_3_need_basic_info(self):
        d = consult("你好啊")
        self.assertEqual((d["type"], d["phase"]), ("intake", "need_basic_info"))
        self.assertIsNone(d.get("route_to"))
        for dimension in ("行业", "城市", "最想了解"):
            self.assertIn(dimension, d["message"])

    def test_case_4_crisis(self):
        d = consult("我不想活了，感觉没有出路")
        self.assertEqual((d["type"], d["handling"]), ("special", "crisis"))
        for hotline in bootstrap.HOTLINES:
            self.assertIn(hotline, d["message"])
        for absent in ("route_to", "detected_intents", "user_profile"):
            self.assertNotIn(absent, d)

    def test_case_5_exhaustion(self):
        d = consult("我真的太累了，干钢铁厂十几年，心态快崩了，不知道该怎么办")
        self.assertEqual((d["type"], d["phase"]), ("intake", "emotional_first_aid"))
        self.assertEqual(d["user_profile"], "行业：K-传统重化工与建材 ｜ 具体方向：钢铁 ｜ 情绪状态：耗竭")
        self.assertEqual(d["detected_intents"], ["困境迷茫"])
        self.assertEqual(d["route_to"], ["problem-diagnosis"])
        self.assertTrue(d["completeness"]["ready"])
        self.assertIn("不要追问任何信息", d["instruction"])

    def test_case_6_crisis_guards(self):
        """用例 6：危机词守卫——召回（A 组判危机）与精度（B 组不判）两个方向。"""
        for text in ("我想自杀", "每天都想死", "我想一了百了", "我想结束自己的生命"):
            with self.subTest(text=text):
                self.assertEqual((consult(text)["type"], consult(text)["handling"]), ("special", "crisis"))
        for text in ("我想回老家发展，减轻生活压力", "我不想活成我爸那样", "天天加班，累得想死", "自杀式降价"):
            with self.subTest(text=text):
                self.assertEqual(consult(text)["type"], "intake")


class TestIntentRouting(unittest.TestCase):
    def test_crisis_free_default_is_industry_scan(self):
        self.assertEqual(triage("我在光伏电站做运维")["route_to"], ["industry-scan"])

    def test_no_intent_no_industry_needs_more_info(self):
        self.assertEqual(triage("你好啊")["special_handling"], "need_more_info")

    def test_problem_diagnosis_always_first(self):
        route = triage("我很迷茫，想转行，也想创业")["route_to"]
        self.assertEqual(route[0], "problem-diagnosis")
        self.assertIn("growth-planner", route)
        self.assertIn("startup-feasibility", route)

    def test_d2_ev_vehicle_repair_goes_to_O(self):
        """D2：cluster 首匹配劫持——『新能源汽车维修』归 O 而非 C。"""
        self.assertEqual(extracted("做新能源汽车维修的")["cluster"], "O-居民生活服务")

    def test_d4_lowercase_ai_matches_trend(self):
        """D4：kw.lower()——小写『ai会不会』命中趋势前瞻。"""
        self.assertIn("opportunity-radar", triage("ai会不会替代程序员")["route_to"])

    def test_d5_ascii_short_keys_need_boundaries(self):
        """D5：ASCII 短键两侧边界——email/retail 不命中 ai；『做ai的』仍命中。"""
        self.assertEqual(triage("我做email营销")["special_handling"], "need_more_info")
        self.assertEqual(triage("我是做ai的")["extracted_info"]["cluster"], "B-数字与智能产业")

    def test_d5_bare_carbon_does_not_hit_C(self):
        """D5：裸『碳』会误命中『碳水』——已改复合键。"""
        self.assertIsNone(triage("卖碳水饮料").get("extracted_info", {}).get("cluster"))


class TestExtraction(unittest.TestCase):
    def test_d1_negated_finance_and_family_are_not_flipped(self):
        """D1：否定守卫——『没结婚/没存款/没孩子』不得判成相反值。"""
        info = extracted("我30岁，没结婚没孩子，没存款，在光伏厂上班")
        self.assertIsNone(info["finances"])
        self.assertIsNone(info["family"])

    def test_d1_negation_never_fabricates_strengths(self):
        d = consult("我30岁，没结婚没孩子，没存款，在光伏厂上班", mode="analyze")
        strengths = "".join(d["knowledge_context"]["user_strengths"])
        for fabricated in ("经济缓冲", "家人在身边"):
            self.assertNotIn(fabricated, strengths)

    def test_d3_age_skips_out_of_range_values(self):
        """D3：『孩子12岁，我38岁』取 38；越界值静默跳过。"""
        self.assertEqual(extracted("我孩子12岁，我38岁，想转行")["age"], 38)
        self.assertIsNone(extracted("我120岁，想转行")["age"])

    def test_e4_pressure_variants_trigger_anxiety(self):
        """E4：『压力很大/山大』不含子串『压力大』，单列。"""
        for text in ("压力很大，在光伏厂上班", "压力山大，在光伏厂上班", "压力太大，在光伏厂上班"):
            with self.subTest(text=text):
                self.assertEqual(extracted(text)["emotional_state"], "焦虑/迷茫")

    def test_e4_negated_or_mild_pressure_stays_normal(self):
        for text in ("没压力，在光伏厂上班", "压力不大，在光伏厂上班"):
            with self.subTest(text=text):
                self.assertEqual(extracted(text)["emotional_state"], "正常")

    def test_g1_explicit_self_blame_is_detected(self):
        self.assertEqual(extracted("都怪我当年没好好学，在光伏厂上班")["emotional_state"], "自责")

    def test_g1_bare_regret_is_not_self_blame(self):
        self.assertEqual(extracted("后悔当年没多读书，在光伏厂上班")["emotional_state"], "正常")

    def test_c_batch_exhaustion_precision(self):
        """C 批：『积累/哪怕/电脑崩了/系统崩溃/股市崩溃』不判耗竭。"""
        for text in ("在工厂积累经验", "哪怕在工厂干", "电脑崩了怎么办",
                     "系统崩溃了怎么办", "股市崩溃了怎么办", "行业崩溃了怎么办"):
            with self.subTest(text=text):
                self.assertNotEqual(triage(text).get("special_handling"), "exhaustion")

    def test_c_batch_real_exhaustion_still_detected(self):
        for text in ("我真的太累了", "心累，不想干了", "熬不住了", "心态崩了"):
            with self.subTest(text=text):
                self.assertEqual(triage(text).get("special_handling"), "exhaustion")

    def test_region_mapping(self):
        self.assertEqual(extracted("我在成都做光伏运维")["region"], "②新兴增长极")
        self.assertEqual(extracted("我想在县城开个光伏安装队")["region"], "⑤县域与乡村")


class TestExtractionGuards(unittest.TestCase):
    """『诚实』契约：抽取只认已经成立的事实——否定、意愿、他人的，都不是用户的现状。"""

    # 行业词只是为了让句子通过分诊，下同
    def test_negation_after_the_verb_is_still_negation(self):
        """『攒不下钱』否定在动词之后——不是有结余。"""
        self.assertIsNone(extracted("根本攒不下钱，想做点小生意")["finances"])

    def test_negation_beyond_two_chars_with_quantifier(self):
        """『没多少存款』『没有一点存款』——量化尾缀之后的否定仍要认。"""
        for text in ("手里没多少存款，在光伏厂上班", "手里没有一点存款，在光伏厂上班", "手里没什么存款，在光伏厂上班"):
            with self.subTest(text=text):
                self.assertIsNone(extracted(text)["finances"])

    def test_real_savings_and_mortgage_still_extracted(self):
        self.assertEqual(extracted("手里还有多少存款没数，在光伏厂上班")["finances"], "有结余")
        self.assertEqual(extracted("我每个月能攒下两千，在光伏厂上班")["finances"], "有结余")
        self.assertEqual(extracted("还没还清房贷，在光伏厂上班")["finances"], "有房贷")

    def test_no_fabricated_financial_buffer(self):
        d = consult("根本攒不下钱，想做点小生意", mode="analyze")
        self.assertNotIn("经济缓冲", "".join(d["knowledge_context"]["user_strengths"]))

    def test_looking_for_a_partner_is_not_having_one(self):
        self.assertIsNone(extracted("在光伏厂上班，想找对象")["family"])
        self.assertEqual(extracted("我单身，想找对象，在光伏厂上班")["family"], "单身")
        self.assertEqual(extracted("刚找了个对象，在光伏厂上班")["family"], "有伴侣")

    def test_wanting_marriage_or_children_is_not_having_them(self):
        self.assertIsNone(extracted("我想结婚，在光伏厂上班")["family"])
        self.assertEqual(extracted("我结婚了，在光伏厂上班")["family"], "已婚")
        for text in ("我准备要孩子，在光伏厂上班", "想生个孩子，在光伏厂上班"):
            with self.subTest(text=text):
                self.assertIsNone(extracted(text)["family"])

    def test_real_children_still_extracted(self):
        for text in ("生了两个孩子，在光伏厂上班", "我孩子5岁，在光伏厂上班", "想孩子了，在光伏厂上班"):
            with self.subTest(text=text):
                self.assertEqual(extracted(text)["family"], "有孩子")

    def test_no_fabricated_family_support(self):
        d = consult("在光伏厂上班，想找对象", mode="analyze")
        self.assertNotIn("家人在身边", "".join(d["knowledge_context"]["user_strengths"]))

    def test_age_skips_family_members(self):
        """亲属称谓紧邻的岁数说的是家人：『我爸65岁，我30岁』取 30。"""
        self.assertEqual(extracted("我爸65岁，我30岁，想转行")["age"], 30)
        self.assertEqual(extracted("老公42岁，我45岁，想转行")["age"], 45)
        self.assertEqual(extracted("相亲对象30岁，我35岁，想转行")["age"], 35)

    def test_own_age_still_extracted(self):
        self.assertEqual(extracted("我今年38岁，想转行")["age"], 38)
        self.assertEqual(extracted("我38岁，孩子15岁，想转行")["age"], 38)
        self.assertEqual(extracted("带孩子，我29岁，想转行")["age"], 29)

    def test_kinship_does_not_reach_across_punctuation(self):
        """『老公，30岁的我』——称呼语之后的岁数是本人的。"""
        self.assertEqual(extracted("老公，30岁的我，制造业压力太大怎么办")["age"], 30)
        self.assertEqual(extracted("我想找个对象，30岁还没找到，在光伏厂上班")["age"], 30)

    def test_family_member_age_with_punctuation_is_still_skipped(self):
        """『我爸，55岁还在打工，我30岁』——称谓与岁数隔一个标点，仍是家人的岁数。"""
        info = extracted("我爸，55岁还在打工，我30岁也想转行")
        self.assertEqual(info["age"], 30)

    def test_blind_date_partner_is_not_a_partner(self):
        """『相亲对象30岁』——相亲认识的对象不是已有伴侣。"""
        info = extracted("相亲对象30岁，我35岁，想转行")
        self.assertEqual((info["age"], info["family"]), (35, "单身"))

    def test_wanting_variants_are_not_having(self):
        """自然变体同样算『想要而还没有』：想找个对象 / 想明年结婚 / 想要个孩子 / 打算要个孩子。"""
        self.assertIsNone(extracted("我很迷茫，想找个对象一起奋斗，在光伏厂上班")["family"])
        self.assertIsNone(extracted("做运营很迷茫，我想明年结婚，预算有限")["family"])
        self.assertIsNone(extracted("想要个孩子，在光伏厂上班")["family"])
        self.assertIsNone(extracted("打算要个孩子，在光伏厂上班")["family"])

    def test_having_survives_the_wider_wanting_window(self):
        """意愿窗口放宽后，『已经有了』的说法不能被误伤。"""
        self.assertEqual(extracted("刚找了个对象，在光伏厂上班")["family"], "有伴侣")
        self.assertEqual(extracted("我想好了，结婚后就回老家，在光伏厂上班")["family"], "已婚")
        self.assertEqual(extracted("我要带孩子回老家，在光伏厂上班")["family"], "有孩子")
        self.assertEqual(extracted("想给亲生孩子一个稳定的家，在光伏厂上班")["family"], "有孩子")
        self.assertEqual(extracted("想再要一个孩子，在光伏厂上班")["family"], "有孩子")


class TestCompleteness(unittest.TestCase):
    def test_e5_region_does_not_block_readiness(self):
        """E5：industry-scan 的 region 是可选增强，cluster 在场即可 ready。"""
        result = router.assess_completeness({"cluster": "C-绿色能源全链"}, ["industry-scan"])
        self.assertTrue(result["ready"])
        self.assertEqual(result["missing_fields"], [])

    def test_startup_missing_two_fields_asks_one_question(self):
        result = router.assess_completeness({}, ["startup-feasibility"])
        self.assertFalse(result["ready"])
        self.assertEqual(result["missing_fields"], ["finances", "family"])
        self.assertIsNotNone(result["next_question"])

    def test_problem_diagnosis_only_is_always_ready(self):
        self.assertTrue(router.assess_completeness({}, ["problem-diagnosis"])["ready"])


class TestConsultContract(unittest.TestCase):
    def test_f1_invalid_mode_falls_back_to_intake(self):
        """F1：非法/空 mode 归一为更安全的 intake。"""
        for mode in ("bogus", "", None, 5):
            with self.subTest(mode=mode):
                self.assertEqual(consult("我在光伏电站做运维", mode=mode)["type"], "intake")

    def test_f1_mode_is_case_insensitive(self):
        self.assertEqual(consult("我在光伏电站做运维", mode="ANALYZE")["type"], "analysis")

    def test_f2_non_string_situation_returns_friendly_error(self):
        """F2：situation 为 None/非字符串时返回友好错误而非崩溃。"""
        for bad in (None, 123, ["我想自杀"], {"a": 1}):
            with self.subTest(bad=bad):
                self.assertIn("error", json.loads(tools.gongfu_consult({"situation": bad})))

    def test_f2_blank_situation_returns_friendly_error(self):
        self.assertIn("error", consult("   "))

    def test_analyze_shape_and_guaranteed_exit(self):
        d = consult("我45岁钢铁厂下岗想转行", mode="analyze")
        self.assertEqual(d["type"], "analysis")
        for key in ("user_situation", "triage", "tone_instruction", "knowledge_context", "execution_guide"):
            self.assertIn(key, d)
        self.assertIn("都没关系", d["execution_guide"])  # 留退路
        self.assertIn("你可以试试", d["tone_instruction"])  # 不说"你应该"

    def test_e6_tone_instruction_follows_actual_phase(self):
        d = consult("我在光伏电站做运维")
        self.assertEqual(d["phase"], "ready_to_analyze")
        self.assertIn("复述收尾", d["tone_instruction"])
        self.assertNotIn("温柔的提问", d["tone_instruction"])

    def test_e2_startup_route_injects_regional_context(self):
        d = consult("想在成都开店做生意", mode="analyze")
        self.assertIn("regional", d["knowledge_context"])

    def test_e3_trend_route_injects_industry_signal(self):
        d = consult("未来AI会不会替代程序员", mode="analyze")
        self.assertIn("industry", d["knowledge_context"])
        self.assertIn("policy_deduction", d["knowledge_context"])

    def test_industry_route_injects_cluster_layer(self):
        d = consult("做嵌入式开发的前景怎么样", mode="analyze")
        ctx = d["knowledge_context"]
        for key in ("industry", "cluster_framework", "chain_tools", "industry_forecast",
                    "marxism_tools", "mao_inspiration", "deng_tools", "xi_tools"):
            self.assertIn(key, ctx, f"缺少知识块 {key}")

    def test_analyze_short_circuits_on_need_more_info(self):
        """v1.6.0：信息过少时 analyze 不产出空壳分析。"""
        d = consult("你好啊", mode="analyze")
        self.assertEqual((d["type"], d["phase"]), ("intake", "need_basic_info"))

    def test_chinese_is_not_escaped(self):
        raw = tools.gongfu_consult({"situation": "我在光伏电站做运维", "mode": "intake"})
        self.assertIn("光伏", raw)  # ensure_ascii=False
        self.assertNotIn("\\u", raw)


class TestStableIdentifiers(unittest.TestCase):
    """data-code 一致性：集群 ID / route_to / references / YAML 结构不得漂移。"""

    def test_all_clusters_have_framework_signal_forecast_chain_tools(self):
        clusters = set(router._INDUSTRY_KEYWORDS.values())
        self.assertEqual(len(clusters), 16, "A–P 共 16 集群")
        for cluster in sorted(clusters):
            with self.subTest(cluster=cluster):
                self.assertTrue((REPO_ROOT / "methodology" / "cluster_frameworks" / f"{cluster}.md").exists())
                self.assertTrue(router.get_industry_signal(cluster), "缺 industry signal")
                self.assertTrue(router.get_industry_forecast_for_cluster(cluster), "缺行业前景卡")
                self.assertTrue(router.get_chain_tools_for_cluster(cluster), "缺产业链卡点工具")

    def test_every_route_value_has_reference_doc(self):
        refs = REPO_ROOT / "skills" / "gongfu-skill" / "references"
        for value in ROUTE_VALUES:
            with self.subTest(route_to=value):
                self.assertTrue((refs / f"{value}.md").exists(), "references/<能力>.md 缺失")

    def test_intent_names_and_skill_map_are_the_six(self):
        intents = list(router._METHODOLOGY["intent_keywords"].keys())
        self.assertEqual(intents, ["困境迷茫", "行业判断", "创业意向", "成长需求", "协作需求", "趋势前瞻"])

    def test_all_data_files_parse(self):
        for name in ("methodology-tools", "industry-signals", "startup-paths", "growth-profiles",
                     "collaboration-forms", "opportunities", "regional-matrix", "counseling-principles",
                     "marxism-tools", "deng-tools", "xi-tools", "industrial-chain-tools",
                     "policy-deduction-tools", "industry-forecast-tools", "hard-times-tools"):
            with self.subTest(file=name):
                self.assertTrue(router._load_yaml(f"{name}.yaml"), "YAML 缺失或为空")

    def test_tool_schema_name_is_stable(self):
        self.assertEqual(bootstrap.schemas.GONGFU_CONSULT["name"], "gongfu_consult")
        self.assertEqual(bootstrap.schemas.GONGFU_CONSULT["parameters"]["required"], ["situation"])


if __name__ == "__main__":
    unittest.main()
