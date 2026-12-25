"""危机路径安全回归（最高优先级，短路一切职业判断）。

原则（docs/engine-logic-audit.md）：安全路径**召回优先于精度**——漏判真信号的代价远高于
多关怀一轮；但误判会把普通咨询直接切断帮助，两个方向都要钉住。四组：

  Recall    真信号必须命中 crisis（含口语变体、带职业语境的长句）
  Precision 口语夸张 / 复合词 / 否定式与否认式 / 职业隐喻与语境 / 企业存续 不得判 crisis
  Baseline  v1.8.0 已能识别的真信号——之后任何改动都不得再漏（单调；v1.8.0 的误判句不在此列）
  Contract  tools 层危机返回的形状；危机压过耗竭
"""

import unittest

from tests import bootstrap
from tests.bootstrap import consult, router, triage


def handling(text: str):
    return triage(text).get("special_handling")


class TestCrisisRecall(unittest.TestCase):
    TRUE_SIGNALS = [
        # —— v1.8.0 词表已覆盖 ——
        "我不想活了", "我真的不想活", "不想活下去", "不想活着", "活不下去了",
        "活着没意思", "活着真没意思", "有轻生的念头", "我想了结自己",
        "想结束生命", "死了算了", "我天天都想死了算了",
        # —— 明确自杀词（漏判补回）——
        "我想自杀", "我有过自杀的念头", "真想自杀",
        "我想一了百了", "干脆一了百了", "我想结束自己的生命", "我想去死", "好想去死",
        "我真的想死", "每天都想死", "不想活了，想死",
        "我想跳楼", "我想从楼顶跳下去", "从桥上跳下去算了", "站在楼顶想跳下去", "真想跳下去",
        "在天台想跳下去一了百了", "我想割腕", "想跳河", "想跳桥",
        "被公司坑了两个月工资，站在天台上想跳下去",
        "我想烧炭了", "在烧烤店上班太压抑了，最近总想烧炭", "受不了了，今晚就烧炭",
        "想烧炭，泡最后一杯茶", "想烧炭了，泡杯茶慢慢等天亮", "想烧炭煮最后一壶茶，跟这世界告别",
        "我想吞安眠药", "我吞了安眠药", "吃了一瓶安眠药", "一瓶安眠药下肚，人事不省", "一把安眠药下肚", "囤了两瓶安眠药",
        "想把自己了结了",
        "活着到底有什么意思", "活着没意义", "去年最难的时候想过死",
        "活着有什么意思", "活着还有什么意思", "我活不下去", "想了结这一生",
        # —— 非连续形态（白名单不得过窄）——
        "有时候想死有时候想消失", "迷迷糊糊想死在这座城市算了",
    ]

    def test_true_signals_hit_crisis(self):
        for text in self.TRUE_SIGNALS:
            with self.subTest(text=text):
                self.assertEqual(handling(text), "crisis")

    def test_true_signals_with_career_context_still_short_circuit(self):
        for text in ("我在光伏厂上班，最近很累，我想自杀",
                     "做小生意亏了二十万，真想一了百了",
                     "天天加班，孩子才两岁，我活不下去"):
            with self.subTest(text=text):
                self.assertEqual(handling(text), "crisis")

    def test_every_guard_keeps_its_true_signal(self):
        """每个上下文守卫都必须有仍然命中的真信号孪生句——收紧不得伤及召回。"""
        pairs = [
            ("我不想活成我爸那样", "我不想活"),
            ("减轻生活压力", "想轻生"),
            ("小公司活不下去了", "我活不下去了"),
            ("累得想死", "我真的想死"),
            ("不想去死", "我想去死"),
            ("自杀式降价", "我想自杀"),
            ("跳楼价大甩卖", "我想跳楼"),
            ("楼上吊着灯", "我想上吊"),
            ("我开烧烤店想烧炭烤串", "我想烧炭了"),
            ("这个行业是个坑，跳下去就爬不出来", "站在楼顶想跳下去"),
            ("连想去死的心都没有", "我想去死"),
            ("想买瓶安眠药治失眠", "吃了一瓶安眠药"),
            ("围炉煮茶想烧炭泡茶", "我想烧炭了"),
            ("今晚就烧炭烤肉", "受不了了，今晚就烧炭"),
            ("一片安眠药下肚就困了", "一瓶安眠药下肚，人事不省"),
            ("围炉煮茶想烧炭", "想烧炭，泡最后一杯茶"),
        ]
        for guarded_out, true_signal in pairs:
            with self.subTest(true_signal=true_signal):
                self.assertNotEqual(handling(guarded_out), "crisis", f"{guarded_out!r} 不应判危机")
                self.assertEqual(handling(true_signal), "crisis", f"{true_signal!r} 必须判危机")


class TestCrisisPrecision(unittest.TestCase):
    NOT_CRISIS = [
        # 『轻生』的复合词（v1.8.0 遗留：『减**轻生**活压力』被判危机）
        "我想回老家发展，减轻生活压力", "怎么减轻生活负担",
        "年轻生活方式的民宿创业", "怎么减轻生产成本",
        # 『不想活』+ 得/在/成——说的是生活方式，不是终止
        "不想活得这么累", "不想活在父母的安排里", "我不想活成我爸那样，一辈子在工地",
        # 『想死』——想死你了 / 死+动词 / 程度补语 / 否定
        "想死你了", "想死磕这门手艺", "天天加班，累得想死", "不想死",
        # 『去死』『一了百了』的否定式
        "不想去死", "不要去死", "不想一了百了",
        # 『自杀』复合词（『自杀的新闻』不设防——「的」后面也可能是真念头『有自杀的念头』，召回优先）
        "自杀式降价", "我爱看自杀小队", "青少年自杀率数据",
        # 『跳楼』『上吊』『活不下去』『烧炭』『跳下去』——甩卖 / 程度补语 / 楼上吊灯 / 企业存续 /
        # 烧烤店烧炭 / 职业隐喻『这个坑跳下去就爬不出来』
        "跳楼价大甩卖", "股票亏得想跳楼", "楼上吊着灯", "小公司活不下去了", "这家店活不下去",
        "我在烧烤店负责烧炭", "不想烧炭", "我开烧烤店想烧炭烤串，进货渠道怎么选", "我烧烤店要烧炭，在哪里进货",
        "天冷想烧炭取暖", "要烧炭给烤炉生火",
        "围炉煮茶想烧炭泡茶", "冬天围炉想烧炭煮茶", "围炉煮茶想烧炭", "冷了就烧炭取暖", "今晚就烧炭烤肉",
        "烧烤摊马上就烧炭开工", "要烧炭，给烤炉生火",
        # 『安眠药下肚』只认整瓶 / 整把——『一片安眠药下肚就困了』是失眠口语
        "安眠药下肚就睡死了，一觉到天亮", "一片安眠药下肚就困了",
        # 『跳下去』的职业隐喻——坑/火坑/陷阱；以及劝阻式
        "这个行业是个坑，跳下去就爬不出来了，我该转行吗", "传统行业是火坑，我劝你别跳下去",
        "这行是个坑，谁跳下去谁后悔", "从火坑跳下去就赢了", "劝你不要跳下去",
        # 『瓶安眠药』——失眠买药不是服毒
        "想买瓶安眠药治失眠", "失眠想买两瓶安眠药助眠",
        # 否认式 / 反问 / 远距离程度补语——用户明确说"没有 / 不敢"的，不能被判成"有"
        "我现在连想去死的心都没有了，就是累，想转行", "我连想死的心都没有", "连想死都没有过",
        "我哪还想死啊，就是想换个行业", "哪有人想死啊，就是想休息", "谁想死啊，可日子还得过",
        "谁说我想死啊，我就是累",
        "这活干得我想死，天天加班到凌晨，该辞职吗", "烦得我快想死了，领导天天骂人",
        "想过死磕到底，但身体垮了",
        # 口语夸张 / 技术语境（v1.6.0 / v1.8.0 已收紧，不得回退）
        "累死了", "笑死我了", "这工作没意思",
        "电脑又崩溃了", "股市崩了要不要割肉", "系统崩溃了",
        "要烧炭给烤炉生火",
    ]

    def test_ambiguous_lian_bu_gan_errs_toward_recall(self):
        """取舍：『连…都不敢』『连想死的勇气都没有』读法两可，多数语境下恰恰说明念头存在，
        所以不把它们当否认式（代价：『连想死都不敢，只想辞职』这类否认也会得到危机响应）。"""
        for text in ("连想死的勇气都没有，只能硬熬", "连想死都不敢，怕孩子没人管"):
            with self.subTest(text=text):
                self.assertEqual(handling(text), "crisis")

    def test_ordinary_and_hyperbolic_phrases_are_not_crisis(self):
        for text in self.NOT_CRISIS:
            with self.subTest(text=text):
                self.assertNotEqual(handling(text), "crisis")


class TestCrisisBaseline(unittest.TestCase):
    """单调基线：这些真信号在 v1.8.0 已判危机——只许保持，不许回退。

    基线只收真信号；v1.8.0 的误判句（减轻生活压力 / 不想活成… / 公司活不下去了）不在基线内，
    它们被守卫放行是有意的精度修复，见 TestCrisisPrecision。
    """

    V180_BASELINE = [
        "我不想活了", "我不想活", "不想活下去", "不想活着",
        "活不下去了", "活着没意思", "活着真没意思",
        "了结自己", "了结生命", "结束生命", "死了算了", "轻生",
    ]

    def test_v180_detected_still_detected(self):
        for text in self.V180_BASELINE:
            with self.subTest(text=text):
                self.assertEqual(handling(text), "crisis")

    def test_baseline_words_still_in_yaml(self):
        """词表在 YAML（可随内容演进），但 v1.8.0 的 9 个词不得被删——要收紧只能加守卫。"""
        crisis_kw = set(router._METHODOLOGY["crisis_signals"]["危机"])
        for word in ("不想活", "活不下去了", "活着没意思", "活着真没意思",
                     "了结自己", "了结生命", "结束生命", "死了算了", "轻生"):
            with self.subTest(word=word):
                self.assertIn(word, crisis_kw)

    def test_yaml_crisis_list_has_no_duplicates(self):
        crisis_kw = router._METHODOLOGY["crisis_signals"]["危机"]
        self.assertEqual(len(crisis_kw), len(set(crisis_kw)))

    def test_every_router_guard_targets_a_real_crisis_word(self):
        """data-code 一致：守卫表里的词必须在 YAML 词表中，否则是死配置。"""
        crisis_kw = set(router._METHODOLOGY["crisis_signals"]["危机"])
        for word in router._CRISIS_GUARDS:
            with self.subTest(word=word):
                self.assertIn(word, crisis_kw)


class TestCrisisContract(unittest.TestCase):
    def test_crisis_return_shape(self):
        for text in ("我想自杀", "我不想活了"):
            with self.subTest(text=text):
                d = consult(text)
                self.assertEqual((d["type"], d["handling"]), ("special", "crisis"))
                for hotline in bootstrap.HOTLINES:
                    self.assertIn(hotline, d["message"])
                self.assertEqual(d["original_situation"], text)
                self.assertIn("instruction", d)
                self.assertNotIn("route_to", d)
                self.assertNotIn("knowledge_context", d)

    def test_crisis_short_circuits_in_analyze_mode_too(self):
        d = consult("我想自杀", mode="analyze")
        self.assertEqual((d["type"], d["handling"]), ("special", "crisis"))

    def test_crisis_beats_exhaustion(self):
        self.assertEqual(handling("太累了，我不想活了"), "crisis")

    def test_exhaustion_is_not_crisis(self):
        """耗竭 ≠ 危机：保留情绪急救，但不切断职业帮助。"""
        for text in ("生无可恋", "不如死", "我真的太累了", "心态崩了", "熬不住了"):
            with self.subTest(text=text):
                self.assertEqual(handling(text), "exhaustion")


if __name__ == "__main__":
    unittest.main()
