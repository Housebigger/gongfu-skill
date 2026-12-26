"""「寒冬重读」系列的引擎接通（v1.9.0）。

三件事：
  1. 处境线索（裁员 / 失业 / 降薪 / 关店 / 欠薪…）：既无意图又无行业时不再空转，救回 problem-diagnosis；
     已有路由的句子不变；危机检测仍然最先执行。
  2. analyze 命中处境线索时注入 hard_times 打法卡片（evergreen，故意没有 cluster_match）。
  3. 财务诚实性：『存款快见底』『存款不多』不再被判成『有结余』而捏造出『经济缓冲』这个优势。
"""

import re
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


# router._CUE_OTHER_PERSON 的一份快照（按码位排序）。词表本身改了而这里没跟着改，测试就会报警——
# 这样『他称词改丢一个』不会被『照着现表循环』的测试悄悄放过。
_OTHER_PERSON_WORDS = (
    '丈夫', '丈母娘', '上一家', '上司', '上家', '上游', '下属', '下游',
    '主任', '主管', '书记', '亲人', '亲家', '亲家公', '亲家母', '亲戚',
    '人家', '他', '他们', '伙伴', '会计', '伯伯', '伴侣', '你',
    '你们', '侄女', '侄媳', '侄子', '供应商', '儿媳', '儿子', '兄弟',
    '先生', '公公', '养女', '养子', '养母', '养父', '出纳', '别人',
    '前东家', '前任', '前夫', '前妻', '包工头', '厂长', '发小', '叔叔',
    '合伙人', '合作商', '合作方', '同乡', '同事', '同学', '同屋', '同桌',
    '同行', '同门', '咱妈', '咱爸', '哥哥', '堂叔', '堂哥', '堂妹',
    '堂姐', '堂姑', '堂姨', '堂嫂', '堂弟', '堂舅', '处长', '外公',
    '外婆', '外孙', '外孙女', '外甥', '大伯', '大伯哥', '大妈', '大姑',
    '大姑姐', '太太', '女儿', '女友', '女婿', '女朋友', '奶奶', '她',
    '她们', '妈妈', '妯娌', '妹夫', '妹妹', '妻子', '姐夫', '姐妹',
    '姐姐', '姑姑', '姑父', '姥姥', '姥爷', '姨妈', '姨父', '婆婆',
    '婶婶', '媳妇', '嫂子', '孙女', '孙媳', '孙子', '学妹', '学姐',
    '学弟', '学生', '学长', '孩子', '客户', '室友', '家人', '家里人',
    '对方', '对象', '小叔', '小叔子', '小姑', '小姑子', '小姨', '小孩',
    '小舅', '小舅子', '岳母', '岳父', '工头', '师伯', '师傅', '师兄',
    '师叔', '师妹', '师姐', '师弟', '干儿子', '干哥', '干女儿', '干妈',
    '干姐', '干娘', '干爸', '干爹', '店长', '弟妹', '弟弟', '徒孙',
    '徒弟', '恋人', '您', '我叔', '我哥', '我奶', '我妈', '我妹',
    '我姐', '我姑', '我姥', '我姨', '我弟', '我爷', '我爸', '我舅',
    '战友', '搭档', '曾孙', '曾祖母', '朋友', '未婚夫', '未婚妻', '校长',
    '母亲', '爱人', '父亲', '父母', '爷爷', '爸妈', '爸爸', '班主任',
    '班长', '甲方', '男友', '男朋友', '科长', '组长', '经理', '继女',
    '继子', '继母', '继父', '网友', '老丈人', '老东家', '老伴', '老公',
    '老妈', '老婆', '老师', '老板', '老爸', '舅妈', '舅舅', '表侄',
    '表叔', '表哥', '表妹', '表姐', '表姑', '表姨', '表嫂', '表弟',
    '表舅', '连襟', '邻居', '重孙', '闺蜜', '队友', '队长', '阿姨',
    '隔壁', '领导', '领班',
)


class TestHardTimesRouting(unittest.TestCase):
    """处境线索与路由。"""

    def test_distress_without_intent_or_industry_no_longer_idles(self):
        # v1.8.1 及之前：这句话识别不出意图也识别不出行业，只回『请补充信息』
        result = routed(CLOSE_SHOP)
        self.assertEqual(result["route_to"], ["problem-diagnosis"])
        self.assertEqual([i["intent"] for i in result["detected_intents"]], ["困境迷茫"])
        # 按 YAML 顺序、只报命中的那几条（与 SKILL.md 用例 7 的画像一致）
        self.assertEqual(result["extracted_info"]["hard_times_cues"], ["关店", "生意惨淡", "撑不住"])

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

    # ── 第二轮终审（NOT_READY）用来攻破守卫的句子 ────────────────────────────

    def test_own_layoff_is_current_even_when_the_boss_is_named(self):
        # 施事者在句子里（老板 / 领导 / 公司），受事仍是我：被字句省略主语、把字句、动词后带『了我』
        for text, expected in (("被老板辞退了", ["辞退"]), ("被老板裁员了", ["裁员"]), ("被领导降薪了", ["降薪"]),
                               ("结果被老板辞退了", ["辞退"]), ("老板把我裁了", ["把我裁了"]),
                               ("领导把我裁了", ["把我裁了"]), ("上周老板把我裁了，赔偿还没谈好", ["把我裁了"]),
                               ("公司把我辞退了", ["把我辞退了"]), ("单位把我优化掉了", ["把我优化掉"]),
                               ("老板把我开除了", ["把我开除了"]), ("被公司开除了", ["开除"]),
                               ("老板辞退了我", ["辞退"]), ("我和同事一起被裁员了", ["被裁员"]),
                               ("老板欠薪三个月了", ["欠薪"]), ("老板拖欠工资两个月", ["拖欠工资"]),
                               ("这个月工资发不出来", ["工资发不出"]), ("店里没有订单", ["没有订单"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        # 端到端：v1.9.0 的用例 7 承诺这句话不再空转
        self.assertEqual(routed("老板把我裁了")["route_to"], ["problem-diagnosis"])
        self.assertIn("处境：把我裁了", consult("老板把我裁了，很迷茫")["user_profile"])

    def test_someone_else_stays_someone_else(self):
        # 他称词才是受事：『我朋友』『我同事』是领属，不是『我和同事』的联合主语
        for text in ("朋友被老板辞退了", "我朋友被裁员了", "我同事失业了", "我妈被辞退了", "儿子的公司倒闭了",
                     "他被公司开除了", "老板把我朋友裁了", "隔壁老王的店撑不住了", "你失业了？",
                     "我负责辞退员工", "公司要辞退一批人", "公司让我提辞退名单", "被学校开除了学籍"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_every_hypothesis_word_counts_across_the_whole_clause(self):
        # 『就算 / 即便 / 假设 / 倘使 / 纵使 / 真到了…那天』也是假设；假设词离得再远（超过 30 字）也算
        for text in ("就算不景气我也撑得住", "即便被裁我也不怕", "假设店里倒闭了怎么办", "倘使失业了怎么办",
                     "纵使降薪了也不离职", "真到了关店那天再说",
                     "如果今年旺季再不来加上房东又涨租和隔壁新开的店低价抢客源那真的只能关店了",
                     "万一疫情再反复加上订单继续往下掉资金链撑不到年底那工厂只能倒闭了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：没有假设词的长小句，是真的撑不下去
        self.assertEqual(self._cues("旺季没来房东又涨租隔壁还低价抢客源我只能关店了"), ["关店"])

    def test_past_situation_that_is_over_is_not_current(self):
        # 过去时间词 + 已翻篇的迹象（后来 / 上岸 / 回暖 / 找到新工作 / 有始有终的一段 / 过了一次）→ 不记
        for text in ("去年被裁员，三个月后就找到新工作了", "前年失业过一次，后来上岸了", "去年失业了三个月",
                     "之前被裁过一次", "去年行业不景气，今年回暖了", "以前店里生意难做，今年好多了",
                     "我刚入职，之前待的上家倒闭了", "去年降薪了，今年恢复了", "我失业过，知道那种感觉"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_past_time_word_alone_does_not_hide_a_current_situation(self):
        # 孪生句：事情发生在过去，人还在难处里
        for text, expected in (("去年被裁员，至今没找到工作", ["被裁员", "没找到工作"]),
                               ("去年年底被裁员了，一直很迷茫", ["被裁员"]),
                               ("去年失业了，到现在还没缓过来", ["失业"]),
                               ("去年被裁员了，现在很迷茫", ["被裁员"]),
                               ("去年降薪了，今年又降了", ["降薪"]),
                               ("失业过两个月，现在还在找", ["失业"]),
                               ("去年失业过，今年又失业了", ["失业"]),
                               # 『后来』『如今』本身不是翻篇的迹象
                               ("去年被裁员，后来做了点小生意，又亏了，现在很迷茫", ["被裁员"]),
                               ("去年失业了，如今很迷茫", ["失业"]), ("后来我开了家店，去年又倒闭了", ["倒闭"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_unrealized_situation_is_not_current_whichever_way_it_is_said(self):
        # 『快 X 了』『要给我 X 了』『会 X』『眼看要 X 了』都是还没发生
        for text in ("公司效益不好，我快失业了", "店里快倒闭了", "老板要给我降薪了", "眼看要关店了",
                     "再这样下去要降薪了", "这样下去会失业", "马上要被裁员了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：『快撑不住了』是正在恶化的现状，不是未然
        self.assertEqual(self._cues("店里快撑不住了"), ["撑不住"])
        self.assertEqual(self._cues("被迫降薪了"), ["降薪"])

    def test_media_and_statistics_are_not_the_users_situation(self):
        for text in ("电视上说制造业不景气", "报纸上登了工厂倒闭的消息", "朋友圈都在转裁员新闻",
                     "抖音上都在说大裁员", "群里都在传公司要倒闭", "刷到好多裁员的消息", "失业率那么高"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：『失业金』『失业保险』本身不是打听
        for text in ("靠失业金生活", "失业保险到期了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), ["失业"])

    def test_benefit_paperwork_is_a_topic(self):
        for text in ("失业保险怎么领", "失业金怎么申请", "失业登记的流程是什么"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_verb_not_verb_dilemma_is_current(self):
        # 『关不关店』：处境词的首字补全了正反问，不是否认
        for text, expected in (("我很纠结关不关店", ["关店"]), ("降不降薪还没定", ["降薪"]), ("裁不裁员还不确定", ["裁员"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_worry_that_came_true_is_current(self):
        for text, expected in (("担心了好几个月结果真的被裁员了", ["被裁员"]), ("担心了很久终于失业了", ["失业"]),
                               ("怕什么来什么真被裁了", ["被裁"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        # 孪生句：还只是担心
        self.assertEqual(self._cues("很担心真的会裁员"), [])

    # ── 第三轮终审（NOT_READY）用来攻破守卫的句子 ────────────────────────────

    def test_kin_and_partners_are_someone_else(self):
        # 他称词表要盖住亲属与伴侣的常用说法——少一个，就会把亲戚的失业记成本人的处境
        for text in ("我表哥失业了", "丈母娘降薪了", "公公婆婆都降薪了", "我岳父被欠薪三个月", "我男友失业了",
                     "我对象失业了", "嫂子被裁员了", "姐夫关店了", "我弟失业了", "女朋友失业了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_object_me_exemption_stays_inside_the_clause(self):
        # 『同事被裁了｜我怕下一个是我』：『我』是下一小句的主语，不是受事
        for text in ("同事被裁了我怕下一个是我", "我弟弟被裁员了我很担心", "老公被裁员了我很难过", "老板辞退了我弟"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：宾语确实是『我』
        for text, expected in (("被裁了我才知道储蓄的重要", ["被裁"]), ("老板辞退了我", ["辞退"]),
                               ("老板辞退了我，一句话没解释", ["辞退"]), ("我被裁员了我很慌", ["被裁员"]),
                               ("领导劝退我", ["劝退"]), ("老板辞退我", ["辞退"]), ("公司开除我", ["开除"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        # 『朋友被公司辞退｜我也很难受』：小句里有别人被…，后面的『我』不是宾语；打算还不算现状
        for text in ("朋友被公司辞退我也很难受", "同事被辞退我现在慌了", "老板想开除我", "我想关店"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        self.assertEqual(self._cues("我想来想去只能关店"), ["关店"])
        # 『不愉快』『心情不好』里的『不』是形容词的一部分，不是对处境词的否认
        self.assertEqual(self._cues("工作不愉快被裁员了"), ["被裁员"])
        self.assertEqual(self._cues("心情不好失业了"), ["失业"])

    def test_hypothesis_word_in_the_two_clauses_before_counts(self):
        # 逗号不该切断假设：『如果店里继续亏下去，只能关店了』
        for text in ("如果店里继续亏下去，只能关店了", "万一还不上钱，只能关店了怎么办",
                     "万一疫情再反复，订单继续往下掉，工厂只能倒闭了", "真到了那一天，只能关店",
                     "如果不行我就回老家，当初就不会关店"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：本小句已经回到现实，前面小句的假设词管不到这里
        for text, expected in (("如果不行我就回老家，现在只能关店了", ["关店"]),
                               ("旺季没来房东又涨租，只能关店了", ["关店"]),
                               ("去年降薪的我今年又被降了", ["降薪"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_paperwork_and_the_hr_side_are_topics(self):
        for text in ("失业救济金怎么申请", "非法解雇怎么赔", "我负责辞退谈判", "我是HR，专门负责辞退面谈"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        self.assertEqual(self._cues("被违法解雇了，想维权"), ["解雇"])

    def test_past_period_named_by_a_time_word_is_not_current(self):
        # 『之前失业的时候』『去年倒闭的那家店』——过去时间词加上定语，说的是一段往事
        for text in ("之前失业的时候", "去年倒闭的那家店", "去年失业的那种感觉又来了", "前年降薪的那段日子"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_common_ways_of_saying_it_are_cues(self):
        for text, expected in (("我丢了工作，很迷茫", ["丢了工作"]), ("工作没了", ["工作没了"]),
                               ("被公司劝退了", ["劝退"]), ("老板欠工资三个月", ["欠工资"]),
                               ("公司三个月没发工资了", ["没发工资"]), ("公司变相逼人辞职", ["逼人辞职"]),
                               ("被要求主动辞职", ["要求主动辞职"]), ("公司逼我辞职", ["逼我辞职"]),
                               ("被迫辞职了", ["被迫辞职"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        # 新词照样过守卫
        for text in ("怕丢了工作", "老公丢了工作", "朋友被劝退了", "如果丢了工作怎么办", "表哥没发工资",
                     "公司劝退了一批人", "学校劝退学生", "我想主动辞职"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_open_choice_about_the_future_is_not_current(self):
        self.assertEqual(self._cues("老板会给我涨薪还是降薪"), [])
        self.assertEqual(self._cues("老板最终还是给我降薪了"), ["降薪"])

    def test_someone_elses_place_is_not_mine_and_a_list_can_be_a_joint_subject(self):
        self.assertEqual(self._cues("和我们合作的那家公司倒闭了"), [])
        self.assertEqual(self._cues("我家楼下的店倒闭了"), [])
        # 顿号是小句边界：『我、我老婆都失业了』的小句里只有『我老婆』，前一个小句是『我』——联合主语
        self.assertEqual(self._cues("我、我老婆都失业了"), ["失业"])

    # ── 第四轮终审（NOT_READY）用来攻破守卫的句子 ────────────────────────────

    def test_patient_named_after_the_cue_is_judged_too(self):
        # 『被裁员的是我朋友』：受事写在处境词后面，人称判断不能只看前面
        for text in ("被裁员的是我朋友", "失业的是我哥", "降薪的是我老婆", "这次被裁员的是我朋友", "被欠薪的是我哥",
                     "倒闭的是供应商", "辞退的是老张", "关店的是我合伙人", "失业了，说的是我哥", "被裁员的是运营部"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：后面点明的是我
        for text, expected in (("被裁员的是我", ["被裁员"]), ("失业的是我", ["失业"]), ("被欠薪的是我们", ["欠薪"]),
                               ("被裁员的是我和我哥", ["被裁员"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_kin_partner_and_relation_words_cover_whole_classes(self):
        for text in ("家人失业了", "家人被欠薪三个月", "亲人失业了", "家里人降薪了", "前夫失业了", "前妻降薪了", "前任失业了",
                     "老爸欠薪", "老妈被裁员了", "咱爸失业了", "继父失业了", "继母降薪了", "小舅子失业了", "大姑姐降薪了",
                     "亲家母降薪了", "舅妈失业了", "姑父失业了", "姨父失业了", "表嫂失业了", "堂嫂降薪了", "弟妹失业了",
                     "外孙失业了", "合伙人关店了", "上司降薪了", "下属被裁了", "班主任失业了", "师傅被辞退了", "徒弟失业了",
                     "甲方倒闭了", "客户失业了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：这些词也可以是说话人对自己的描述——『我是合伙人』『刚当了爸爸』里的他称词不算他称
        for text, expected in (("我是合伙人，公司倒闭了", ["倒闭"]), ("刚当了爸爸就被裁员了", ["被裁员"]),
                               ("我是老师，失业了", ["失业"]), ("我是做阿姨的，失业了", ["失业"]),
                               ("我是学生，找不到工作", ["找不到工作"]), ("我是下属，被降薪了", ["降薪"]),
                               ("我当徒弟的时候就被欠薪", ["欠薪"]), ("我是给老板开车的，被裁员了", ["被裁员"]),
                               ("我是朋友介绍进来的，后来公司倒闭了", ["倒闭"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        # 替别人打听的不算自我描述
        for text in ("我是替朋友问的，失业了怎么赔", "我是帮朋友咨询的，失业了怎么办"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_wage_agent_is_recognised_across_a_time_word(self):
        for text, expected in (("老板三个月没发工资", ["没发工资"]), ("领导三个月没发工资", ["没发工资"]),
                               ("老板两个月拖欠工资", ["拖欠工资"]), ("老板一直欠薪", ["欠薪"]), ("老板又欠薪了", ["欠薪"]),
                               ("领导拖着不发工资", ["不发工资"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("表哥三个月没发工资", "老爸欠薪"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_hypothesis_lookback_yields_to_a_clause_that_reports_a_result(self):
        # 『如果当初没听他的，就只能靠这份工作，结果还是被裁员了』——假设开头，结尾成真
        self.assertEqual(self._cues("如果当初没听他的，就只能靠这份工作，结果还是被裁员了"), ["被裁员"])
        self.assertEqual(self._cues("要是早两年就好了，终于还是失业了"), ["失业"])

    def test_new_cues_do_not_swallow_a_noun(self):
        for text in ("丢了工作证", "工作没了着落", "变相逼人辞职的套路"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        self.assertEqual(self._cues("丢了工作半年了"), ["丢了工作"])

    def test_object_me_then_subject_me_run_on(self):
        # 『老板辞退我｜我认了』：宾语是我，紧接着的『我』是下一小句的主语
        for text, expected in (("老板辞退我我认了", ["辞退"]), ("领导劝退我我也认了", ["劝退"]), ("公司开除我我没办法", ["开除"]),
                               ("老板裁了我", ["裁了我"]), ("公司要求我们主动辞职", ["要求我们主动辞职"]),
                               ("老板拖欠我们工资", ["拖欠我们工资"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("领导劝退我朋友", "同事被劝退我睡不着"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_past_modifier_that_names_me_stays_current(self):
        self.assertEqual(self._cues("去年被裁的那批人里就有我"), ["被裁"])

    def test_dissuasion_with_a_softener_is_still_a_dissuasion(self):
        self.assertEqual(self._cues("别老想着关店"), [])

    def test_all_but_gone_is_strong_enough_to_survive_a_relief(self):
        self.assertEqual(routed("不知道该怎么办，存款所剩无几，够撑俩月")["extracted_info"]["finances"], "紧张")

    # ── 第五轮终审（NOT_READY）用来攻破守卫的句子 ────────────────────────────

    def test_patient_named_after_the_cue_in_other_shapes_is_judged_too(self):
        # 『被裁员的确实是我朋友』『被裁的名单里有我爸』——受事后置不只有『……的是 X』一种写法
        for text in ("被裁员的确实是我朋友", "被裁员的那个人是我朋友", "被辞退的那个人是我同事", "失业的那个人是我朋友",
                     "被裁的名单里有我爸", "下岗的那批人里有我爸", "公司倒闭的那家是我叔的", "被裁员的还不知道是谁",
                     "去年被裁的那批人里就有我爸", "去年失业的那个人是我哥", "当年下岗的名单里有我爸",
                     "以前被辞退的人里就有我姐"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：后面点到的确实是我
        for text, expected in (("被裁员的还有我", ["被裁员"]), ("被裁的名单里有我", ["被裁"]), ("被裁员的有我一个", ["被裁员"]),
                               ("去年被裁的那批人里就有我", ["被裁"]), ("被裁员的我不知道怎么办", ["被裁员"]),
                               ("失业的还有我", ["失业"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_someone_elses_boss_is_not_my_boss(self):
        for text in ("朋友公司的老板欠薪", "表哥公司的老板拖欠工资", "他们领导拖欠工资", "老板的朋友没发工资"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("我们公司的老板欠薪", ["欠薪"]), ("老板欠薪三个月", ["欠薪"]), ("没发工资的老板跑了", ["没发工资"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        self.assertEqual(self._cues("被欠薪的有我哥"), [])

    def test_certificate_phrases_do_not_hide_a_layoff(self):
        # 『丢了工作证』丢的是证件；『被辞退了证都开了』说的正是被辞退这件事
        for text, expected in (("被辞退了证都开了", ["被辞退"]), ("被辞退了证明都开好了", ["被辞退"]),
                               ("失业证办不下来", ["失业"]), ("裁员证明开出来了", ["裁员"]), ("丢了工作证", [])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        # 孪生句：证件怎么开是打听，与『失业保险怎么领』同一待遇；隔了逗号的『被辞退了，证明怎么开』
        # 前半句仍是陈述，照常记；『失业证明我办好了』说的是证办好了这件事，也照常记
        for text in ("失业证怎么办", "失业证明怎么办", "失业证该怎么办", "被辞退了证明怎么开", "裁员证明怎么开",
                     "拖欠工资证明怎么开", "裁员证明在哪里开", "失业证明需要什么材料", "失业证明可以代办吗", "失业证该找谁开"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("被辞退了，证明怎么开", ["被辞退"]), ("失业证明我办好了", ["失业"]),
                               ("被辞退了证明还没拿到", ["被辞退"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    # ── 第六轮终审（NOT_READY）用来攻破守卫的句子 ────────────────────────────

    def test_topic_then_comment_after_the_cue_is_not_mine(self):
        # 『失业的同学我昨天碰到了』：『的』后面的话题是别人，『我』只是后半句的主语
        for text in ("失业的人我见得多了", "倒闭的那家店我上周还去过", "失业的同学我昨天碰到了", "失业的邻居我天天碰见",
                     "被裁员的老板我也认识", "被裁员的老同学我还聚会", "被降薪的同事我没多问", "被裁员的老板也跑了",
                     "失业的老板是我爸", "被降薪的表姐我劝了她很久"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：列举或判断里点到的确实是我
        for text, expected in (("被裁的名单里有我爸也有我", ["被裁"]), ("被裁员的有我朋友还有我", ["被裁员"]),
                               ("被裁员的人里有我", ["被裁员"]), ("倒闭的那家是我开的", ["倒闭"]),
                               ("倒闭的那家店是我们家开的", ["倒闭"]), ("被裁员的人是我", ["被裁员"]),
                               ("被裁员的我，现在很迷茫", ["被裁员"]), ("被裁员的我们几个正在仲裁", ["被裁员"]),
                               ("被裁员的我也不知道怎么办", ["被裁员"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        # 判断句、列举句里点到的是别人；话题省略、后半句只是在说『我认识的 / 我们公司的』别人
        for text in ("被裁的名单里有我妈和我姐", "被裁员的我也认识几个", "失业的我们公司就有好几个",
                     "被裁员的我认识好几个", "失业的同学里我也认识几个", "倒闭的那家店是我常去的",
                     "失业的同学是我学姐", "被裁员的我爸是我劝他才去的", "被裁员的人是你", "被裁员的名单里有我爸"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    # ── 第七轮终审（NOT_READY，两名审查员）用来攻破守卫的句子 ────────────────

    def test_kin_by_marriage_adoption_and_school_are_other_people_too(self):
        # 师承 / 学缘 / 干亲 / 继养 / 远房：此前词表只收了每一类的一半（有师傅没有师兄，有继父没有继子）
        for text in ("我师兄被裁员了", "我师姐被优化了", "我师妹被辞退了", "我学弟失业了", "我学长被降薪了", "我学妹被裁了",
                     "我继子失业了", "我养父下岗了", "我表舅被欠薪", "我堂叔被开除了", "我干妈失业了", "师兄失业了",
                     "师姐降薪了", "学弟下岗了", "学长被裁了", "连襟的店倒闭了", "妯娌被裁员了", "小姑子失业了",
                     "大伯哥被优化了", "表姨降薪了", "堂姑被辞退了", "干女儿失业了", "养母被裁了", "网友失业了",
                     "同行倒闭了", "队友被裁员了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：这些词是在描述我自己，或者我是受事
        for text, expected in (("我是师兄，失业了", ["失业"]), ("我刚当了干妈就被裁员了", ["被裁员"]), ("师兄劝我别慌，我被裁员了", ["被裁员"]),
                               ("我学弟都看出来了，我被降薪了", ["降薪"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_someone_elses_shop_by_kind_and_location(self):
        # 店种名词（面馆 / 水果店 / 健身房 / 打印店 / 超市）与方位插入（门口 / 旁边 / 楼）
        for text in ("楼下面馆倒闭了", "小区门口的水果店倒闭了", "我们小区那家健身房倒闭了", "公司旁边的打印店倒闭了",
                     "我们楼的超市倒闭了", "隔壁的理发店关店了", "我们村的小卖部倒闭了", "对面的药房倒闭了",
                     "写字楼下面的咖啡店倒闭了", "我们小区的便利店关店了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：我开的、我盘下的、我的——是我的店
        for text, expected in (("我开的便利店倒闭了", ["倒闭"]), ("我盘下的那家面馆倒闭了", ["倒闭"]), ("我的健身房倒闭了", ["倒闭"]),
                               ("我们在小区门口开的店倒闭了", ["倒闭"]), ("我的水果店倒闭了", ["倒闭"]), ("我们公司的店倒闭了", ["倒闭"]),
                               ("我在楼下开的水果店倒闭了", ["倒闭"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_facing_or_soon_is_not_yet(self):
        for text in ("公司面临裁员", "工厂面临倒闭", "小店面临倒闭", "面临失业的风险", "有被裁员的风险", "被裁员的风险很大",
                     "公司或将裁员", "店迟早倒闭", "照这个样子店迟早倒闭", "被裁员的几率很大", "失业的概率很高"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("公司裁员了", ["裁员"]), ("店已经倒闭了", ["倒闭"]), ("被裁员了", ["被裁员"]), ("面临关店，我该怎么办", [])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_preference_and_resignation_are_not_the_present(self):
        # 与其 / 宁愿 / 宁可 / 到时候；『被裁就被裁吧』『失业就失业吧』
        for text in ("与其被裁，不如主动走", "宁愿降薪也不辞职", "宁可被开除也要说真话", "被裁就被裁吧",
                     "到时候被裁员了怎么办", "与其等着被优化，不如趁早跳槽", "宁愿失业也不低头", "失业就失业吧，正好休息",
                     "降薪就降薪吧", "真要被裁了我就回老家", "除非被裁员，否则我不会走"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("当初宁愿降薪也留下来了，现在还是被裁了", ["被裁"]), ("我没得选，被裁了", ["被裁"]),
                               ("想来想去还是降薪了", ["降薪"]), ("被裁员了就想休息", ["被裁员"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_past_plus_more_ways_of_having_moved_on(self):
        for text in ("前年公司倒闭，我拿了赔偿重新开了一家", "去年降薪，后来跳槽涨回来了", "早年下岗，后来自己做了点小生意",
                     "上次被裁员，后来去了竞争对手那边", "前年店倒闭了，赔了个精光，也算解脱了", "去年被优化，新工作比原来还好",
                     "那年失业，后来考上了编制", "当初被裁员，现在自己当老板了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：过去时间词在，但人还在难处里
        for text, expected in (("去年降薪，至今没涨回来", ["降薪"]), ("前年倒闭，现在还没缓过来", ["倒闭"]),
                               ("那年失业，后来一直没找到", ["失业"]), ("上次被裁员，现在还没缓过来", ["被裁员"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_procedure_questions_are_informational(self):
        # 补助金 / 在哪里办 / 申领 / 关系转移 / 通知（书）
        for text in ("失业补助金怎么申请", "失业登记在哪里办", "被裁了怎么申请失业金", "降薪通知怎么写", "辞退通知怎么写",
                     "裁员通知怎么写", "辞退通知书长什么样", "失业金申领流程", "失业保险关系怎么转移", "被优化了怎么领失业金",
                     "失业金在哪里领", "失业金能不能提前领", "被裁员通知书丢了怎么办"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：问的是处境本身怎么办；隔了逗号的前半句仍是陈述
        # 『怎么维权 / 怎么申诉 / 怎么讨薪』问的是处境本身怎么办，照常记；『降薪通知昨天到了』是事情发生了，不是打听
        for text, expected in (("被裁了怎么办", ["被裁"]), ("被裁员了，赔偿怎么算", ["被裁员"]), ("失业了，很迷茫", ["失业"]),
                               ("被裁了，失业金怎么领", ["被裁"]), ("降薪通知昨天到了", ["降薪"]), ("辞退通知都下来了", ["辞退"]),
                               ("在哪里可以领失业金，我现在被裁了", ["被裁"]), ("被裁员了怎么维权", ["被裁员"]),
                               ("被裁员了怎么申诉", ["被裁员"]), ("被裁了怎么讨薪", ["被裁"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_open_choice_without_a_modal_needs_an_undecided_marker(self):
        for text in ("是给我升职还是降薪，还没定", "还没定给我涨薪还是降薪", "公司想给我调岗还是降薪，还没定", "是降薪还是走人，我还没想好",
                     "留任还是被裁员，公司没定"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("最后还是被裁员了", ["被裁员"]), ("想来想去还是降薪了", ["降薪"]), ("老板会给我涨薪还是降薪", []),
                               ("思来想去还是被裁了", ["被裁"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_near_miss_by_dodging_and_negation_on_me(self):
        for text in ("躲过了这一轮裁员", "这次裁员躲过去了", "公司裁员了，我躲过了", "这次裁员没裁到我", "裁员没裁到我头上",
                     "公司降薪了，但是我没降", "我差一点被裁员", "差点儿被辞退", "裁员没轮上我", "这波裁员没波及我"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("这次裁员我没躲过", ["裁员"]), ("该来的还是来了，被裁员了", ["被裁员"]),
                               ("这次裁员裁到我了", ["裁员"]), ("公司降薪了，我也降了", ["降薪"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_hearsay_is_searched_across_the_clause_and_the_one_before(self):
        for text in ("我在网上看到好多帖子都在讲大厂裁员", "大家都说今年行情差，裁员的多", "新闻里说失业率又高了，裁员潮来了",
                     "我们公司被报道裁员了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("我开网店倒闭了", ["倒闭"]), ("我在网上卖的货，店里没订单", ["没订单"]), ("我做新闻的被裁员了", ["被裁员"]),
                               ("听说公司要裁员，果然我被裁了", ["被裁"]), ("网上都说难，我失业了", ["失业"]),
                               ("我在公司群里被通知裁员了", ["裁员"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_closed_shop_and_unpaid_wage_inverted_forms_are_cues(self):
        # 真信号漏掉：『店关了』『关了店』『工资一直没发』『撑不下去』
        for text, expected in (("我把店关了", ["把店关了"]), ("店关了", ["店关了"]), ("关了店", ["关了店"]), ("把店关掉", ["把店关掉"]),
                               ("工资一直没发", ["工资一直没发"]), ("工资也没发", ["工资也没发"]), ("工资还没发", ["工资还没发"]),
                               ("实在撑不下去了", ["撑不下去"]), ("快撑不下去了", ["撑不下去"]), ("公司工资一直没发", ["工资一直没发"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("朋友把店关了", "隔壁的店关了", "楼下的店关了", "我们楼的店关了", "他关了店", "朋友的店快撑不下去了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    # ── 第八轮终审（A 审查员，NOT_READY）用来攻破守卫的句子 ───────────────────

    def test_job_titles_and_business_partners_are_other_people(self):
        # 职务称谓（组长 / 主管 / 会计 / 店长 …）与生意上的第三方（供应商 / 合作方 / 上家）此前不在词表里
        for text in ("我们组长被辞退了", "我们主管被裁了", "我们会计失业了", "我们经理被降薪了", "车间主任被辞退了",
                     "科长下岗了", "店长被开除了", "队长被裁了", "被辞退的是我们组长", "被辞退的是我们主管",
                     "被裁员的是我们会计", "我们出纳被裁了", "领班下岗了", "厂长被降薪了",
                     "供应商倒闭了", "合作方倒闭了", "上游工厂倒闭了", "上家倒闭了", "前东家倒闭了", "老东家倒闭了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        # 孪生句：职务说的是我自己；上家倒闭而我已经入职，是翻篇的往事；老板欠薪是我的事
        for text, expected in (("我是组长，失业了", ["失业"]), ("我是做会计的，被裁员了", ["被裁员"]),
                               ("我当上经理就被降薪了", ["降薪"]), ("我做会计的时候被裁了", ["被裁"]), ("我学会计的时候被裁了", ["被裁"]), ("我学会计的，失业了", ["失业"]),
                               ("我们会计劝我别慌，我被裁员了", ["被裁员"]), ("小店倒闭了", ["倒闭"]),
                               ("公司倒闭了我失业了", ["失业", "倒闭"]), ("老板欠薪三个月", ["欠薪"]),
                               ("包工头跑了，工资没发", ["工资没发"]), ("我刚入职，之前待的上家倒闭了", [])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_rumour_and_everywhere_are_hearsay(self):
        for text in ("网传大厂裁员", "有裁员的风声", "外面都在裁员", "身边都在裁员", "周围都在裁员", "到处都在裁员",
                     "好多公司都在裁员", "听说要裁员，我天天睡不着"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("我在的公司裁员了", ["裁员"]), ("网上都说难，我失业了", ["失业"]),
                               ("听说要裁员，已经裁到我们组了", [])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_on_the_verge_and_someday_are_not_yet(self):
        for text in ("濒临倒闭", "店濒临倒闭", "公司酝酿裁员", "公司着手裁员", "早晚被裁", "说不定哪天就被裁了",
                     "离倒闭不远了", "早晚要失业", "快离失业不远了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("公司裁员了", ["裁员"]), ("店已经倒闭了", ["倒闭"]), ("店里快撑不住了", ["撑不住"]),
                               ("公司面临裁员", []), ("被裁员了", ["被裁员"]), ("早就倒闭了", ["倒闭"]),
                               ("说不定哪天真失业了再说", [])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_someone_elses_stall_at_the_village_entrance(self):
        for text in ("村口的小卖部倒闭了", "村头的小卖部倒闭了", "菜市场里的摊倒闭了", "街口的水果摊关店了",
                     "我们村口那家店关店了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("我开的水果店倒闭了", ["倒闭"]), ("我盘下的那家面馆倒闭了", ["倒闭"]),
                               ("我在菜市场里的摊被收了，失业了", ["失业"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_laid_off_by_name_and_fired_are_cues(self):
        # 最普通的说法此前整类漏掉：施事把单音节的『裁』隔开了（『被公司裁了』『被老板裁了』）
        for text, expected in (("被公司裁了", ["裁了"]), ("被老板裁了", ["裁了"]), ("被领导裁了", ["裁了"]),
                               ("被单位裁了", ["裁了"]), ("被厂里裁了", ["裁了"]), ("被公司裁掉了", ["裁掉"]),
                               ("公司把我裁掉了", ["把我裁掉"]), ("被公司裁员了", ["裁员"]), ("被裁了", ["被裁"]), ("我被裁了", ["被裁"]),
                               ("被公司裁了三回了", ["裁了"]), ("被公司裁了两次", ["裁了"]), ("老板把我裁了两次", ["把我裁了"]),
                               ("我们部门被裁了一半", ["被裁"]), ("我们组被裁了一半", ["被裁"]),
                               ("老板把我炒了", ["把我炒了"]), ("我被炒了", ["被炒了"]), ("被炒鱿鱼了", ["被炒鱿鱼"]),
                               ("被迫离职", ["被迫离职"]), ("我们经理把我裁了", ["把我裁了"]), ("被老板炒了", ["被炒了"]),
                               ("被公司炒了", ["被炒了"]), ("被领导炒了我", ["被炒了"]), ("领导炒了我", ["把我炒了"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        # 裁的是别人、裁了多少人：不是我；『裁』的另一个意思是剪掉、砍掉——『预算被裁了一半』『我裁了一块布』不是裁员
        for text in ("公司裁了三十个人", "公司裁了三个人", "老板裁了会计", "同事被公司裁了", "我裁了两个员工", "公司裁掉一半人",
                     "公司裁员一百多人", "同事被炒了", "我炒了一个人", "我裁了人", "预算被裁了一半", "照片被裁了",
                     "我把视频裁掉了一段", "编制被裁了", "订单被裁了", "我裁了一块布", "经费被裁掉三成", "简历被裁了一页",
                     "被裁了一半的同事都走了", "我把文稿裁了一半", "差点被公司裁了", "差点被老板辞退了",
                     "菜被炒了", "饭被炒了", "鸡蛋炒了",
                     "被裁了吧，你就是想多了", "降薪了吧，你多虑了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_wage_unpaid_with_a_duration_in_between(self):
        for text, expected in (("工资三个月没发了", ["工资没发"]), ("工资半年没发", ["工资没发"]),
                               ("工资拖了两个月没发", ["工资没发"]), ("工资一直没发", ["工资一直没发"]),
                               ("最近生意很冷清", ["生意冷清"]), ("店里生意有点冷清", ["生意冷清"]), ("生意越来越冷清", ["生意冷清"]),
                               ("怕工资没发", []), ("货没发", []), ("工资没发货款", [])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_list_that_names_me_and_the_matter_itself_are_mine(self):
        # 『裁员名单上有我』此前被『名单』这个话题词挡下；『被裁员的事让我睡不着』被『的事』挡下
        for text, expected in (("裁员名单上有我", ["裁员"]), ("裁员名单里有我", ["裁员"]), ("裁员名单也有我", ["裁员"]),
                               ("裁员名单上有我的名字", ["裁员"]),
                               ("被裁员的事让我睡不着", ["被裁员"]), ("被裁的事一想就难受", ["被裁"]),
                               ("失业的事我不想跟任何人说", ["失业"]), ("降薪的事压得我喘不过气", ["降薪"]),
                               ("失业的事，我不想跟任何人说", ["失业"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("裁员名单上有我爸", "裁员名单什么时候出", "裁员名单上没有我", "裁员的事就不提了", "裁员的事先不说",
                     "变相逼人辞职的套路", "裁员的事先放一放", "降薪的事以后再说"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_company_layoffs_in_progress_without_me_are_not_mine(self):
        # 『公司又在裁员了』一族：公司 / 厂 / 部门作主语，正在或开始裁——句子里没点到我的，不算我的现状
        for text in ("公司又在裁员了", "公司在裁员", "公司开始裁员了", "厂里又在裁员了", "部门在裁员", "公司又开始裁员"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("公司裁员了", ["裁员"]), ("我们公司裁员了", ["裁员"]), ("公司又在裁员了，我也在名单上", ["裁员"]),
                               ("公司开始裁员了，第一个就是我", ["裁员"]), ("老板又开始拖欠工资了", ["拖欠工资"]),
                               ("公司开始裁员，我被裁了", ["被裁", "裁员"]), ("公司在裁员，我天天怕轮到自己", ["裁员"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_small_gaps_from_round_eight(self):
        for text, expected in (("别劝我关店", []), ("别催我关店", []), ("降薪还是裁员还没说法", []),
                               ("店里生意不好，快撑不住了", ["生意不好", "撑不住"]), ("最近生意不好做", ["生意不好做"]),
                               ("生意冷清", ["生意冷清"]), ("朋友店里生意不好", []), ("如果生意不好就关店", []),
                               ("生意不好就想关店", ["生意不好"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    # ── 第九轮终审（A 审查员，NOT_READY）用来攻破守卫的句子 ───────────────────

    def test_company_actor_covers_headquarters_and_departments(self):
        for text in ("总部在裁员", "人事部在裁员", "财务部在裁员", "项目部在裁员", "分行在裁员", "事业部又在裁员"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("总部在裁员，我在名单上", ["裁员"]), ("人事部被裁了", ["被裁"]), ("总部裁员了", ["裁员"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_cut_of_money_things_and_services_is_not_a_layoff(self):
        # 『裁』的宾语是钱 / 物 / 服务——黑名单枚举不完，改看被字句里『被』之前的主语是不是人或单位
        for text in ("年终奖被裁了", "福利被裁了", "补贴被裁了", "加班费被裁掉了", "班车被裁了", "课程被裁了",
                     "功能被裁掉了", "公交路线被裁掉了", "节目被裁了", "把裤脚裁掉了两公分", "一半人被裁了", "工位被裁了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("被裁了", ["被裁"]), ("我被裁了", ["被裁"]), ("被公司裁了", ["裁了"]),
                               ("我们部门被裁了一半", ["被裁"]), ("全组被裁了", ["被裁"]), ("团队被裁了", ["被裁"]),
                               ("岗位被裁了", ["被裁"]), ("上个月被裁了", ["被裁"]), ("被裁了，很迷茫", ["被裁"]),
                               ("被裁了两个月，还没找到", ["被裁"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_generic_comment_on_the_matter_is_not_mine(self):
        for text in ("失业的事谁没经历过", "倒闭的事天天有", "失业的事见得多了", "降薪的事多了去了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_someone_elses_shop_in_more_locations(self):
        for text in ("县里的酒店倒闭了", "县里的厂倒闭了", "村子里的小卖部倒闭了", "巷口的理发店倒闭了",
                     "路边的便利店关门倒闭了", "楼下的超市关门了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("我在县里开的厂倒闭了", ["倒闭"]), ("我的酒店倒闭了", ["倒闭"]), ("我的超市关门倒闭了", ["倒闭"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_wage_owed_with_me_or_a_duration_in_between(self):
        for text, expected in (("老板欠我工资", ["欠工资"]), ("包工头欠我工资", ["欠工资"]), ("老板欠了我三个月工资", ["欠工资"]),
                               ("公司欠我们工资", ["欠工资"]), ("欠我的工资一直不给", ["工资没发"]),
                               ("工资被拖着不发", ["工资没发"]), ("工资迟迟不发", ["工资没发"]), ("工资一直不发", ["工资没发"]),
                               ("工资从来没发过", ["工资没发"]), ("工资从没发过", ["工资没发"]),   # 时长夹在中间，按模式记
                               ("工资一直没发过", ["工资一直没发"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("朋友被欠工资", "怕老板欠我工资"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_head_count_that_names_me_is_mine(self):
        for text, expected in (("公司裁了两个人，我是其中之一", ["裁了"]), ("裁了两个人，其中一个是我", ["裁了"]),
                               ("我们组裁了两个人，包括我", ["裁了"]), ("公司裁员二十人，我收到了通知", ["裁员"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_weather_and_other_shops_are_not_hearsay(self):
        for text, expected in (("好多店都在转让，生意不好做", ["生意不好做"]), ("外面在下雨，店里的生意不好", ["生意不好"]),
                               ("到处在修路，店里生意惨淡", ["生意惨淡"]), ("外面都在裁员", []), ("大家都说行情差，到处都在裁员", [])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_slow_business_optimized_and_fried_variants(self):
        for text, expected in (("生意一直不好", ["生意不好"]), ("生意最近不好", ["生意不好"]), ("生意实在不好", ["生意不好"]),
                               ("生意一直不好做", ["生意不好做"]), ("生意越来越差", ["生意越来越差"]),
                               ("把我优化了", ["把我优化了"]), ("公司把我优化了", ["把我优化了"]), ("公司优化掉了我", ["优化掉了我"]),
                               ("老板炒我鱿鱼", ["炒我鱿鱼"]), ("老板把我炒鱿鱼了", ["把我炒鱿鱼"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("流程被优化了", "代码被优化了", "流程优化掉了", "朋友生意一直不好"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_pay_cut_with_a_particle_in_between(self):
        for text, expected in (("领导给我降了薪", ["降薪"]), ("给我降了薪", ["降薪"]), ("降了薪", ["降薪"]), ("我被降了薪", ["降薪"]),
                               ("被降了薪", ["降薪"]), ("工资降了", ["降薪"]), ("工资降了两成", ["降薪"]), ("工资被降了", ["降薪"]), ("去年工资降了", ["降薪"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("领导降了薪", "给同事降了薪", "朋友被降了薪", "老公工资降了", "听说工资降了",
                     "怕被降了薪", "领导说要给我降了薪", "工资降了吗", "工资降了没", "工资降了没有", "可能要降薪"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_dissuasion_with_the_negation_after_the_verb(self):
        # 『别劝我关店』早已不算；语序反过来（『劝我别关店』）也不算——句子里没有说店已经关了
        for text in ("劝我别关店", "劝我别急着关店", "让我别关店", "劝我们别关店", "朋友劝我别关店，可我还是要关",
                     "劝我别慌，关店的事再想想", "关店的事还没定，先撑着", "别劝我把店关了", "别催我把店关了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("别劝我关店，店还是关了", ["店关了"]), ("关店的事我定了", ["关店"]), ("劝我别关店，但我已经把店关了", ["把店关了"]), ("别劝我把店关了，可我还是把店关了", ["把店关了"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_closed_shop_with_an_adverb_in_between(self):
        for text, expected in (("店已经关了", ["店关了"]), ("店还是关了", ["店关了"]), ("我们店早就关了", ["店关了"]), ("我的店已经关门了", ["店关了"]),
                               ("别劝我关店，店还是关了", ["店关了"]), ("去年店已经关了", ["店关了"]), ("店是不是关了", ["店关了"]), ("公司已经关了", ["倒闭"]), ("厂已经关了", ["倒闭"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("店快要关了", "店会不会关", "隔壁的店已经关了", "邻居的店早就关了", "老板的店已经关了", "听说店已经关了",
                     "去年店已经关了，后来重新开了一家"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_closed_shop_pattern_needs_the_end_of_the_clause(self):
        # 增量复核（B 审查员）：『店里关了灯』『在公司关了空调』是普通句——『关了』后面还跟着东西，不是关店；检索证据也不给
        for text in ("店里关了灯", "我在公司关了灯，锁门下班", "昨天在公司关了空调才走", "出差前把厂里关了闸", "我在公司关了窗就走了",
                     "他在店里关了音响", "下班时公司关了大灯", "他在公司关了电脑才下班", "公司已经关了吗"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
                self.assertFalse(router._hard_times_evidence(text))
        for text, expected in (("店已经关了，工资还欠着", ["店关了"]), ("店关了三年了", ["店关了"]), ("店关了以后，我一直在打零工", ["店关了"]),
                               ("公司已经关门了", ["倒闭"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_head_count_naming_me_in_more_shapes(self):
        # 增量复核（A 审查员）：人数后面点到我的更多写法
        for text, expected in (("这波裁员二十人，我就是其中之一", ["裁员"]), ("这波裁员二十人，我们就是其中的两个", ["裁员"]),
                               ("这次裁了十个人，名单里有我", ["裁了"]), ("裁了五个人，我在名单上", ["裁了"]),
                               ("这次裁了八个人，通知了我", ["裁了"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("这波裁员二十人，没有我", "这次裁了十个人，名单里有他", "这波裁员二十人，他们就是其中的两个"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_optimized_or_fried_squid_by_name(self):
        # 增量复核（A 审查员）：与『被公司裁了』『被老板炒了』同形；被优化的宾语不是人的照旧不算
        for text, expected in (("被公司优化了", ["被优化了"]), ("被单位优化了", ["被优化了"]), ("被厂里优化掉了", ["被优化了"]),
                               ("被公司炒鱿鱼了", ["被炒鱿鱼"]), ("被领导炒鱿鱼", ["被炒鱿鱼"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("流程被公司优化了", "简历被单位优化了", "方案被公司优化掉了", "同事被公司优化了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_head_count_exemption_needs_me_not_my_kin(self):
        # 增量确认（A 审查员）：『名单里有我哥』『通知了我弟』点到的是亲属，不是我
        for text in ("公司裁了三十个人，名单里有我哥", "这次裁了八个人，通知了我弟", "公司裁了三十个人，名单里有我朋友",
                     "裁了五个人，名单里有我妈", "公司裁员三十人，通知了我爸", "裁了五个人，我在名单之外"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("这次裁了十个人，名单里有我和我哥", ["裁了"]), ("这次裁了八个人，通知了我以及老张", ["裁了"]),
                               ("裁了五个人，我在名单上", ["裁了"]), ("公司裁员三十人，我们仨就是其中的三个", ["裁员"]),
                               ("公司裁员三十人，我们俩都收到了通知", ["裁员"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_more_organisational_units_and_a_bare_question_particle(self):
        # 增量确认（A 审查员）：组织单元的长尾；处境词后面裸『吗 / 么 / 呢』是问句
        for text in ("网点在裁员", "校区在裁员", "院区在裁员", "基地在裁员", "站点在裁员",
                     "店关了吗", "失业吗", "降薪吗", "关店吗", "店关了么", "厂关了没", "公司倒闭吗"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("我们网点在裁员，我也在名单上", ["裁员"]), ("网点裁员了", ["裁员"]), ("我在网点被裁了", ["被裁"]),
                               ("店关了，人也轻松了", ["店关了"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_dissuasion_long_tail_and_performance_optimized(self):
        # 增量确认（A 审查员）：劝止的语序长尾；『绩效被公司优化了』的宾语不是人
        for text in ("劝我别把店关了", "家人劝我别把店关了", "你别跟着劝我把店关了", "他劝我把店关了，我犹豫", "爸妈劝我关店，我还没决定",
                     "绩效被公司优化了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("房东逼我把店关了", ["把店关了"]), ("我别无选择只能把店关了", ["把店关了"]),
                               ("劝我别把店关了，可我还是把店关了", ["把店关了"]), ("领导劝退我", ["劝退"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)

    def test_our_leader_is_not_us_and_causatives_are_not_dissuasion(self):
        # 增量确认（A 审查员）：『通知了我们组长』是组长不是我；『让 / 叫我去做』是施使不是劝止——已经做了的照常记
        for text in ("公司裁员三十人，通知了我们组长", "这次裁了十个人，名单里有我们经理", "裁员二十人，名单上有我们主管",
                     "分站在裁员", "网站在裁员", "考核被公司优化了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])
        for text, expected in (("公司裁员三十人，通知了我们", ["裁员"]), ("公司裁员三十人，通知了我们几个", ["裁员"]),
                               ("裁员名单上有我们", ["裁员"]), ("老板让我降薪", ["降薪"]), ("领导让我降薪了", ["降薪"]),
                               ("房东让我把店关了", ["把店关了"]), ("领导叫我把店关了，我照做了", ["把店关了"]), ("公司让我调岗降薪", ["降薪"])):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), expected)
        for text in ("叫我不要辞职", "让我别关店", "劝我把店关了", "求我把店关了"):
            with self.subTest(text=text):
                self.assertEqual(self._cues(text), [])

    def test_every_other_person_word_blocks_the_simplest_sentence(self):
        # 词表本身钉在这里：改丢任何一个词，或者多收一个自称词，这里都会报警
        self.assertEqual(tuple(sorted(router._CUE_OTHER_PERSON)), _OTHER_PERSON_WORDS)
        for word in _OTHER_PERSON_WORDS:
            with self.subTest(word=word):
                self.assertEqual(self._cues(f"{word}被裁员了"), [])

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
                     "存款告急", "存款只剩下一点点", "存款只剩一点", "结余勉强够用",
                     # 限定词在前：『花光了存款』——钱已经没了，不是有结余
                     "花光了存款", "掏空了存款付首付，现在月薪一万", "存款花完了",
                     # 弱限定词后面的『够』被否定：『不多，不够用』
                     "存款不多，不够用", "有点存款，很快要用完了",
                     # 第三轮终审：同义词在后或在前，结果要一样
                     "存款亏光了", "存款赔光了", "攒的钱亏光了", "存款很少", "存款够呛", "存款不多，怎么够花",
                     "存款理财亏光了"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "紧张")

    def test_real_savings_still_read_as_solvent(self):
        # 孪生句：同样出现『存款 / 结余 / 攒』，但后面没有见底的限定词；
        # 或者限定词说的是别的东西（信用卡），或者紧跟着缓和的说法（够用三年）
        for text in ("有存款，够用两年", "这些年攒了点钱", "存款有二十万", "每月有结余", "还有点存款",
                     "存款不多但够用三年", "存款不多，但都是定期，利息够生活",
                     "存款三万，信用卡花光了", "存款没花完",
                     # 『不多不少』不是见底；同一小句里另起了主语（利息），说的不是存款本身
                     "存款不多不少刚好够一年", "存款利息花光了",
                     # 『很少动』是没怎么动用；近失、问句不是陈述
                     "存款还有两万", "存款很少动", "差点花光存款", "存款差点花光", "存款花光了吗"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "有结余")

    def test_negation_guard_unchanged(self):
        self.assertIsNone(self._finances("没存款"))
        self.assertIsNone(self._finances("没什么存款"))

    def test_losses_and_shrinking_savings_read_as_tight(self):
        # 第七轮终审：钱正在赔掉、缩水、套住、越花越少的常见说法，此前仍判『有结余』
        for text in ("存款都赔进去了", "攒的钱全赔进去了", "存款亏掉了", "存款赔掉了一半", "存款折了一半", "存款亏了一半",
                     "存款缩水了", "存款越赔越多", "股票把存款套牢了", "存款被套住了", "存款都套在股市里了",
                     "存款去掉了一半", "存款打了水漂", "攒的钱打了水漂", "存款就剩一点了", "存款越来越少",
                     "存款一年比一年少", "存款剩不多了", "存款没剩多少", "存款见了底", "存款花得差不多了", "存款所剩不多",
                     # 同一族再往下问：清零、取不出、被冻结、垫 / 搭 / 贴进去了、被骗、借出去、付了首付
                     "存款清零了", "存款被冻结了", "存款冻结了", "存款取不出来了", "存款全搭进去了", "存款亏得血本无归",
                     "存款剩个零头", "存款被骗了", "存款被转走了", "存款都借给朋友了", "存款付了首付", "存款透支了",
                     # 限定词在前
                     "赔掉了一半存款", "亏掉了存款", "套牢的存款拿出来还亏两成", "垫进去一半存款"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "紧张")

    def test_gain_and_rate_talk_still_read_as_solvent(self):
        # 孪生句：说的是利息 / 收益 / 利率，或者钱在变多、够用、还剩不少，或者被否定（隔『有 / 被』的也算）、近失、问句，或者钱又回来了
        for text in ("存款利息缩水了", "存款收益亏了一点", "存款利率越来越低", "存款利率归零了", "存款越存越多", "存款没亏",
                     "存款没有缩水", "存款没被转走", "存款没有被冻结", "存款没赔", "存款亏了吗", "存款差点亏光了",
                     "存款被套住了吗", "存款赔了不少吗", "存款够付首付", "存款够还债", "存款套成定期了",
                     "存款亏了又赚回来了", "存款被骗过，现在又攒回来了", "存款借出去了，还回来了",
                     # 同一个词只是话题、不是『钱没了』：『首付』『零头』『透支』单说，钱转走一部分，还债之后还剩不少
                     "存款里有首付的钱", "存款零头不算", "存款透支额度", "存款转走了一部分给爸妈", "存款还债之后还剩不少",
                     "存款去掉定期的还有五万", "存款扣掉首付还有", "存款就剩定期的了，够用", "存款用了不少，还有大半"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "有结余")

    def test_not_enough_empty_and_barely_is_tight_too(self):
        # 第八轮终审：『钱不够用 / 空了 / 耗尽 / 只够撑』一族——此前仍判『有结余』并捏造『经济缓冲』
        for text in ("存款不够用了", "存款不够花", "存款不太够用", "存款不够生活", "存款只够吃饭了", "存款只够撑一个月",
                     "存款撑不到下个月", "存款快撑不住了", "存款撑不了多久", "存款空了", "存款快空了", "存款清空了",
                     "存款被清空了", "存款耗尽了", "存款不剩多少了", "存款没剩下多少", "存款不够还房贷", "存款很紧张"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "紧张")
        # 孪生句：亏损小句说的是别的钱（股票 / 基金 / 门店），或者『不够』说的是买房买车，或者钱马上回来 / 解套了
        for text in ("存款有二十万，股票亏了一半", "存款有二十万，基金亏了一半", "存款还有八万，股票套牢了两万",
                     "存款有二十万。股票亏了一半", "存款有二十万，期货亏了一半", "存款有二十万，币圈归零了",
                     "存款有二十万，门店亏了一半", "存款没动，股票亏了一半", "存款够撑到下个月发工资", "存款不多但够撑半年",
                     "存款不够买房，但够生活", "存款借给亲戚应急，下个月就还", "存款被套过，今年解套了"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "有结余")

    def test_money_back_needs_to_be_a_fact_not_a_wish_or_a_negation(self):
        # 第九轮终审：上一轮收的『就还 / 会还 / 能还 / 解套』没有否定与位置守卫，把仍紧张的句子翻回了有结余
        for text in ("存款被套了，还没解套", "存款套牢了，希望早点解套", "存款借给亲戚了，不知道能不能还",
                     "存款亏了，就还剩一点", "存款拿去还债了，慢慢会还上的", "存款亏了，没赚回来", "存款借出去，别指望会还"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "紧张")
        # 孪生句：钱确实回来了
        for text in ("存款亏了又赚回来了", "存款被骗过，现在又攒回来了", "存款借给亲戚应急，下个月就还",
                     "存款被套过，今年解套了", "存款借出去了，还回来了"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "有结余")

    def test_unlocking_that_is_only_hoped_for_is_not_a_fact_either(self):
        # 增量复核（B 审查员）：『等解套了再说』『要是解套了就出来』是假设，钱还没回来
        for text in ("存款套牢了，等解套了再说", "存款套牢了，等解套了我就收手", "存款被套了，要是解套了就赶紧出来",
                     "存款被套了，什么时候解套了什么时候撤", "存款被套了，一旦解套了就全卖"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "紧张")
        for text in ("存款被套过，今年解套了", "存款被套了，上个月已经解套", "存款被套过，后来解套了"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "有结余")

    def test_breaking_even_needs_to_be_a_fact_too(self):
        # 增量复核（B 审查员）：『盼着回本』『会赚回来的』与『希望早点解套』同类——愿望不是钱回来了
        for text in ("存款亏了，盼着回本", "存款亏了，希望早点回本", "存款亏了一半，不知道什么时候能回本", "存款亏了，会赚回来的",
                     "存款亏了，慢慢能赚回来", "存款亏了，想赚回来", "存款亏了，盼着赚回来", "存款亏了，等回本了再说"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "紧张")
        for text in ("存款亏了，回本了", "存款被套过，今年回本了", "存款亏了又赚回来了", "存款被骗过，现在又攒回来了",
                     "存款亏了，后来回本了", "存款亏了，翻本了", "存款亏了，总算翻本了"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "有结余")

    def test_bare_not_enough_and_other_names_of_investments(self):
        # 第九轮终审：裸『存款不够』『存款不足』『仅够 / 就够 / 光够』；投资亏损的别名与主语隔了一层的写法
        for text in ("存款不够", "存款不足", "存款不够，只能刷信用卡", "存款仅够糊口", "存款仅够吃饭", "存款就够吃饭了",
                     "存款光够吃饭", "存款不足，撑不到月底"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "紧张")
        for text in ("存款不够买房但够生活", "存款五万，不够房租", "每月结余不够稳定", "存款利息不够多",
                     "存款有二十万，A股亏了一半", "存款二十万，我买的基金赔了一半",
                     "存款有二十万，我在股票上亏了一半", "存款有一些，我在股市亏了不少", "存款够不够", "存款不足吗"):
            with self.subTest(text=text):
                self.assertEqual(self._finances(text), "有结余")

    def test_tight_finances_never_becomes_a_strength(self):
        # v1.8.1 及之前：『存款快见底』→ 有结余 → 捏造出『有一定的经济缓冲』
        for text in (UNEMPLOYED, "花光了存款，现在很迷茫", "掏空了存款付首付，现在很迷茫",
                     "存款都赔进去了，现在很迷茫", "存款越来越少，现在很迷茫", "存款不够用了，现在很迷茫",
                     "存款只够撑一个月，现在很迷茫", "存款被套了，还没解套，现在很迷茫",
                     "存款不够，现在很迷茫"):
            with self.subTest(text=text):
                d = consult(text, "analyze")
                strengths = d["knowledge_context"]["user_strengths"]
                self.assertFalse(any("经济缓冲" in s for s in strengths), strengths)
        # 孪生句：真有结余的人，这个优势照旧
        d = consult("有存款二十万，每月有结余，想跳槽", "analyze")
        self.assertTrue(any("经济缓冲" in s for s in d["knowledge_context"]["user_strengths"]))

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
        # 带行业的处境句也一样：『撑不住』在处境词表里、不在检索换算表里，照样算处境的说法
        for text, cluster in ((CLOSE_SHOP, "L-商贸零售与餐饮住宿"), ("公司倒闭了，员工工资还没结", "L-商贸零售与餐饮住宿")):
            with self.subTest(text=text):
                hits = router.get_mao_inspiration(text, cluster, limit=3)
                self.assertTrue(any("hard_times/" in h["path"] for h in hits), hits)

    def test_inspiration_retrieval_follows_the_new_cue_wordings(self):
        # 第八轮终审：词表刚收的『工资一直没发』『店关了』，换算表没跟上，检索带不出系列；
        # 『生意不好做』『店里没生意』这一族口语此前的检索证据也没有
        for text in ("工资一直没发", "工资也没发，怎么办", "工资还没发", "店关了", "关了店", "把店关了",
                     "生意不好做，房租都交不起", "最近生意不好", "生意冷清", "店里没生意", "生意越来越差"):
            with self.subTest(text=text):
                self.assertTrue(router._hard_times_evidence(text), text)
                hits = router.get_mao_inspiration(text, None, limit=3)
                self.assertTrue(any("hard_times/" in h["path"] for h in hits), hits)

    def test_inspiration_retrieval_follows_pattern_cues_too(self):
        # 第九轮终审：按模式记下来的线索，规范形不是用户话里的字面——换算要按模式命中来认
        for text in ("被公司裁了，很迷茫", "工资三个月没发了，房租都快交不起", "工资拖了两个月没发", "生意很冷清，一天没几个客人",
                     "被老板炒了", "被领导炒了我"):
            with self.subTest(text=text):
                self.assertTrue(router._hard_times_evidence(text), text)
                hits = router.get_mao_inspiration(text, None, limit=3)
                self.assertTrue(any("hard_times/" in h["path"] for h in hits), hits)

    def test_ordinary_queries_do_not_surface_the_series(self):
        # 第七轮终审：系列开篇写着『开店 / 关店』，会靠 L 集群的泛化词『店』拿到集群分，
        # 把普通句的第 2 篇挤掉（『我在小区门口开了家便利店，生意稳定，想再开一家分店』）。
        # 系列只对带了处境说法的句子参加排序——普通句的检索结果要与加入系列之前一致
        ordinary = ("我在小区门口开了家便利店，生意稳定，想再开一家分店", "超市做理货三年了，想换个岗位",
                    "做电商三年，想换个类目", "开了一家奶茶店，想上外卖平台", "我做餐饮供应链的，想拓展客户",
                    "35岁程序员，想转行做产品", "我在养老院做护理，想考个证", "跑快递的，想自己承包一个片区",
                    "老公是开公司的，我帮他管账，想考个会计证", "想和朋友合伙开个汽修店")
        for text in ordinary:
            with self.subTest(text=text):
                self.assertEqual(cues_of(text), [])
                cluster = routed(text)["extracted_info"].get("cluster")
                hits = router.get_mao_inspiration(text, cluster, limit=6)
                self.assertFalse(any("hard_times/" in h["path"] for h in hits), hits)
        d = consult(ordinary[0], "analyze")
        paths = [h["path"] for h in d["knowledge_context"]["mao_inspiration"]]
        self.assertFalse(any("hard_times/" in p for p in paths), paths)

    def test_inspiration_retrieval_translates_the_users_wording(self):
        # 用户说『拖欠工资』，系列文章里写的是『欠薪』——检索要把处境词换算成文章里的说法
        for text in ("老板拖欠工资三个月了", "被公司开除了，很迷茫", "店里倒闭了", "老板裁了我", "公司要求我们主动辞职"):
            with self.subTest(text=text):
                hits = router.get_mao_inspiration(text, None, limit=3)
                self.assertTrue(any("hard_times/" in h["path"] for h in hits), hits)

    def test_toolkit_carries_no_dated_macro_judgment(self):
        # 卡片只放不过时的心法：不许出现年份、月日，也不许出现时局事件词
        import json
        serialized = json.dumps(router._HARD_TIMES, ensure_ascii=False)
        self.assertIsNone(re.search(r"(19|20)\d{2}\s*[-年./]\s*\d{1,2}|\d{1,2}\s*月\s*\d{1,2}\s*日", serialized), serialized)
        for word in ("法案", "国会", "签署", "协会", "商务部", "特朗普", "出口管制", "MATCH"):
            self.assertNotIn(word, serialized, word)


if __name__ == "__main__":
    unittest.main()
