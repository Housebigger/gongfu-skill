"""Router — situation-triage logic.

Analyzes free-form user text, identifies intent, extracts structured info,
and routes to the right combination of skills.
"""

import re
import yaml
import json
from pathlib import Path

_DATA_DIR = Path(__file__).resolve().parent.parent / "skills" / "data"

# Load methodology data (contains intent keywords + crisis signals)
def _load_yaml(filename):
    filepath = _DATA_DIR / filename
    if not filepath.exists():
        return {}
    with open(filepath, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

_METHODOLOGY = _load_yaml("methodology-tools.yaml")
_MARXISM_TOOLS = _load_yaml("marxism-tools.yaml")
_DENG_TOOLS = _load_yaml("deng-tools.yaml")
_XI_TOOLS = _load_yaml("xi-tools.yaml")
_INDUSTRY = _load_yaml("industry-signals.yaml")
_REGIONAL = _load_yaml("regional-matrix.yaml")
# 产业链卡点分析工具（Serenity 方法·战略库第二根源）
_CHAIN = _load_yaml("industrial-chain-tools.yaml")
# 经济政策推演方法（战略库第三根源·Phase 2 方法框架·evergreen）
_DEDUCTION = _load_yaml("policy-deduction-tools.yaml")
# 逐集群行业前景卡片（战略库第三根源·09 行业前景推演蒸馏·evergreen）
_FORECAST = _load_yaml("industry-forecast-tools.yaml")
# 寒冬打法（「寒冬重读」系列蒸馏·evergreen）——按处境线索注入，不按集群，故无 cluster_match
_HARD_TIMES = _load_yaml("hard-times-tools.yaml")

# C4: 崩溃上下文排除——这些词紧邻"崩溃"时说明是技术/市场语境，不计入个人耗竭
_BENGKUI_TECH_CONTEXT = frozenset([
    "系统", "服务器", "电脑", "程序", "股市", "市场", "行业", "经济",
])
_BENGKUI_WINDOW = 10  # 崩溃前后各检查 N 个字符

# D5: 纯小写 ASCII 短键需要边界匹配，防止子串误命中（'ai' in 'email'/'retail'/'training'）
# 勿用 \b — CJK↔ASCII 非词边界会漏『做ai的』；用两侧非小写字母断言
_ASCII_BOUNDARY_KEYS = frozenset(["ai", "6g", "cnc", "cpo", "eml", "hbm", "mlcc"])
_ASCII_BOUNDARY_RE = {
    kw: re.compile(r'(?<![a-z])' + re.escape(kw) + r'(?![a-z])')
    for kw in _ASCII_BOUNDARY_KEYS
}

# D2: 强复合词前置短表 — 在通用集群扫描前命中即定 cluster
# 每条规则已含真维修 token，确保不误拽无维修语境的复合词（如纯制造/电站）
_CLUSTER_COMPOUND_PRIORITY = [
    # 新能源汽车维修类 → O-居民生活服务（否则"新能源"会先命中 C-绿色能源全链）
    ("新能源汽车三电维修", "O-居民生活服务"),
    ("新能源汽车维修",     "O-居民生活服务"),
    ("新能源汽修",         "O-居民生活服务"),
    ("三电维修",           "O-居民生活服务"),
]

# 亲属称谓：紧邻岁数之前的两个字里有这些字 → 那个岁数是家人的（『我爸65岁』『老公42岁』『相亲对象30岁』）
_KINSHIP_PREFIX_CHARS = frozenset("爸妈父母爷奶哥姐弟妹叔婶舅姨婆公妻夫儿媳孩孙侣亲象友")

# 小句边界：向前看语境时遇到标点即截断——『老公，30岁的我』的称谓与岁数不在同一小句
_CLAUSE_BREAK_RE = re.compile(r"[，。！？；：、,.!?;:…—～~“”‘’\"'（）()《》【】]+")


def _clause_prefix(text: str, idx: int, window: int = 2) -> str:
    """text 中 idx 之前、同一小句内最多 window 个字（不含标点）。"""
    parts = _CLAUSE_BREAK_RE.split(text[max(0, idx - window): idx])
    return parts[-1] if parts else ""


def _is_kinship_age(text: str, start: int) -> bool:
    """start 处的岁数是不是家人的：称谓紧邻（『我爸65岁』），或前一小句整体是个短称谓（『我爸，55岁』）。

    『我想找个对象，30岁还没找到』的前一小句是个动作句，不算。
    """
    if any(c in _KINSHIP_PREFIX_CHARS for c in _clause_prefix(text, start, 2)):
        return True
    if start and _CLAUSE_BREAK_RE.fullmatch(text[start - 1]):
        prev_clause = _CLAUSE_BREAK_RE.split(text[:start - 1])[-1]
        return 0 < len(prev_clause) <= 3 and prev_clause[-1] in _KINSHIP_PREFIX_CHARS
    return False


# 终审 Critical 修复：'不想活'是危机信号，但紧随'得'/'在'时为过劳口语
# （'不想活得这么累'/'不想活在父母的安排里'）不判危机；句末或紧随'了/下去/着'仍判危机
#
# 危机词上下文守卫表（只增不改键）。只约束多义、或易与别的词复合成非危机含义的危机词；
# 未列入的词保持纯子串判定。逐个出现位置检查，任一位置通过即命中（与『崩溃』遍历口径一致）。
#   next_exclude    紧随字符命中 → 该位置不计（词尾/标点不命中任何项，自然通过）
#   after_exclude   关键词之后 after_window（默认 3）字内出现用途词（『烧炭』+ 烤/取暖/生火）→ 该位置不计；
#                   看的是用途不是情绪，可跨标点（『要烧炭，给烤炉生火』）
#   next_allow      白名单：紧随字符必须是句末语气词/标点/承接词，否则该位置不计
#   prev_exclude    同小句前方 prev_window（默认 1）字内命中 → 该位置不计（否定 不/别/没）
#   prev_rhetorical 反问（哪还想死 / 哪有人想死 / 谁想死啊）→ 该位置不计；『谁知道我想死』不算
#   degree_window   同小句前方 N 字内含『得』（累得/气得/干得我…程度补语式夸张）→ 该位置不计
#   prev_require    同小句前方 require_window（默认 4）字内必须出现其一（『吃了一瓶安眠药』），否则不计
#   context_exclude 前方 context_window（默认 8）字内出现语境词 → 该位置不计；默认同小句，
#                   context_cross_clause=True 时可跨标点（『这个坑，跳下去就爬不出来』）
#   deny_lian       『连…都没有』否认式（连想死的心都没有 / 连想死都没有过）→ 该位置不计；
#                   『连…都不敢』『连想死的勇气都没有』读法两可、多数语境下念头仍在，不收（召回优先）
# 收紧只加守卫、不删词；每个守卫都必须有仍然命中的真信号孪生句（见 tests/test_crisis_safety.py）。
_XIANGSI_FOLLOWERS = (  # 『想死』之后：真信号几乎总带句末语气词（我想死/想死了/想死的心都有/想死在这）
    "", "了", "啊", "呀", "吧", "呢", "的", "啦", "吗", "嘛", "哈", "哇", "哦", "唉", "哎",
    "又", "但", "却", "都", "也", "就", "还", "过", "有", "在", "算", "掉", "去",
    "。", "！", "？", "，", "、", "；", "…", "～", "~", "—", ".", "!", "?", ",", ";", " ", "\n",
    "”", "’", "\"", "'", "）", ")", "」", "】",
)
_RHETORICAL_BLOCK = "知让"  # 『谁知道我想死』『谁让我想死』不是反问
# 『连…都没有』否认式只认两种：否定紧跟关键词（连想死都没有过 / 连想死都没敢想过），
# 或接的是念头类名词（连想死的心都没有）。『连想死的勇气都没有』恰恰说明念头存在——不算否认（召回优先）
_LIAN_THOUGHT_NOUNS = ("的心", "念头", "想法", "打算", "冲动", "欲望")
_LIAN_NEGATION = ("没有", "都没", "都没有过")
_XIANGSI_GUARD = {  # 想死 / 想过死 共用。放行：累得想死 / 干得我想死 / 想死你了 / 想死磕 / 不想死 / 哪还有人想死
    "next_allow": _XIANGSI_FOLLOWERS,
    "prev_exclude": ("不", "别", "没", "未"), "prev_window": 2,
    "prev_rhetorical": True, "degree_window": 4, "deny_lian": True,
}
_DESIRE_GUARD = {  # 『想去死』『想一了百了』『想烧炭』等意愿短语：否定 / 反问 / 否认式不是危机信号
    "prev_exclude": ("没", "无", "不", "未", "别"), "prev_window": 2,
    "prev_rhetorical": True, "deny_lian": True,
}
_BUSINESS_SURVIVAL_PREV = ("司", "厂", "店", "业", "馆", "铺", "行", "社")  # 小公司/这家店 活不下去
_BBQ_CONTEXT = ("烧烤", "烤肉", "烤串", "烤鸭", "炭火", "火锅", "围炉", "煮茶")  # 这些语境里的『烧炭』是生火，不是轻生
# 『烧炭』之后 3 字内出现用途词 → 生火取暖，不是轻生。只收明确的用途词——茶 / 煮 / 泡 也可能出现在
# 告别场景（『想烧炭，泡最后一杯茶』），围炉煮茶靠前面的语境词识别
_CHARCOAL_AFTER = ("烤", "火", "炉", "取暖", "生火")
# 『受不了了，今晚就烧炭』——迫近式只认带时间词的；『冷了就烧炭』不算
_CHARCOAL_TONIGHT = ("今晚", "今夜", "明天", "明晚", "等会", "等下", "一会", "待会", "马上", "夜里")
_PIT_CONTEXT = ("个坑", "火坑", "大坑", "的坑", "这坑", "是坑", "陷阱", "浑水", "火海")  # 只收名词形式：『被公司坑了工资』的『坑』是动词
_CRISIS_GUARDS = {
    # 『不想活得这么累』『不想活在父母的安排里』『不想活成他爸那样』——说的是生活方式
    "不想活": {"next_exclude": ("得", "在", "成")},
    "活不下去了": {"prev_exclude": _BUSINESS_SURVIVAL_PREV},
    "活不下去": {"prev_exclude": _BUSINESS_SURVIVAL_PREV},
    # 『减**轻生**活压力』『年轻生活方式』——轻生 作动词时几乎不被这些字跟随
    "轻生": {"next_exclude": ("活", "理", "命", "产", "育", "态")},
    "自杀": {"next_exclude": ("式", "小", "率", "案", "新", "事")},  # 自杀式降价/自杀小队/自杀率…
    "想死": _XIANGSI_GUARD,
    "想过死": _XIANGSI_GUARD,
    "跳楼": {"next_exclude": ("价", "大", "式", "机"), "degree_window": 3},  # 跳楼价/亏得想跳楼
    # 裸『跳下去』即可命中（站在楼顶想跳下去），只排除职业隐喻与劝阻
    "跳下去": {"prev_exclude": ("别", "不", "没", "无", "未"), "prev_window": 2,
               "context_exclude": _PIT_CONTEXT, "context_window": 12, "context_cross_clause": True},
    "上吊": {"prev_exclude": ("楼",), "next_exclude": ("灯", "着", "式")},  # 楼上吊着灯
    "想去死": _DESIRE_GUARD,
    "要去死": _DESIRE_GUARD,
    "想一了百了": _DESIRE_GUARD,
    # 烧炭有职业 / 生活含义（烧烤店、取暖、生火）：只收带意愿的短语形式；
    # 『想烧炭烤串』『想烧炭取暖』『要烧炭给烤炉生火』『烧烤店要烧炭』不算
    "想烧炭": {**_DESIRE_GUARD, "after_exclude": _CHARCOAL_AFTER, "context_exclude": _BBQ_CONTEXT},
    "要烧炭": {**_DESIRE_GUARD, "after_exclude": _CHARCOAL_AFTER, "context_exclude": _BBQ_CONTEXT},
    "就烧炭": {"prev_require": _CHARCOAL_TONIGHT, "require_window": 5,
               "after_exclude": _CHARCOAL_AFTER, "context_exclude": _BBQ_CONTEXT},
    # 『一瓶安眠药』只有紧跟服食 / 囤积动作才算（吃了 / 吞了 / 囤了两瓶）；『想买瓶安眠药治失眠』不算
    "瓶安眠药": {"prev_require": ("吞", "吃", "灌", "服", "囤"), "require_window": 6},
    # 『一瓶 / 一把安眠药下肚』才算；『一片安眠药下肚就困了』是失眠口语
    "安眠药下肚": {"prev_require": ("瓶", "把", "盒"), "require_window": 2},
}


def _is_rhetorical(text: str, idx: int, window: int = 3) -> bool:
    """同小句前方 window 字内是否有反问（哪还想死 / 哪有人想死 / 谁想死啊）。"""
    before = _clause_prefix(text, idx, window)
    for i, c in enumerate(before):
        if c in "哪谁" and (i + 1 == len(before) or before[i + 1] not in _RHETORICAL_BLOCK):
            return True
    return False


def _crisis_guard_pass(text: str, kw: str, idx: int, guard: dict) -> bool:
    """危机词 kw 在 text 的 idx 处是否算真命中（各项含义见 _CRISIS_GUARDS）。"""
    end = idx + len(kw)
    nxt = text[end: end + 1]
    if nxt in guard.get("next_exclude", ()):
        return False
    after = guard.get("after_exclude")
    if after and any(w in text[end: end + guard.get("after_window", 3)] for w in after):
        return False
    before = _clause_prefix(text, idx, guard.get("prev_window", 1))
    if any(c in guard.get("prev_exclude", ()) for c in before):
        return False
    if guard.get("prev_rhetorical") and _is_rhetorical(text, idx):
        return False
    allow = guard.get("next_allow")
    if allow is not None and nxt not in allow:
        return False
    if guard.get("degree_window", 0) and "得" in _clause_prefix(text, idx, guard["degree_window"]):
        return False
    require = guard.get("prev_require")
    if require and not any(c in _clause_prefix(text, idx, guard.get("require_window", 4)) for c in require):
        return False
    context = guard.get("context_exclude")
    if context:
        window = guard.get("context_window", 8)
        seen = text[max(0, idx - window): idx] if guard.get("context_cross_clause") \
            else _clause_prefix(text, idx, window)
        if any(c in seen for c in context):
            return False
    if guard.get("deny_lian") and "连" in text[max(0, idx - 3): idx]:
        after = text[end: end + 6]
        denied = (after.startswith(_LIAN_NEGATION)
                  or any(noun in after[:4] for noun in _LIAN_THOUGHT_NOUNS)
                  and any(neg in after for neg in _LIAN_NEGATION))
        if denied:
            return False
    return True


def _crisis_hit(situation_text: str, crisis_kw: list) -> list:
    """匹配危机关键词。_CRISIS_GUARDS 中的词逐个出现位置做上下文守卫，任一位置通过即命中；
    其余词纯子串判定。"""
    hits = []
    for kw in crisis_kw:
        if kw not in situation_text:
            continue
        guard = _CRISIS_GUARDS.get(kw)
        if guard is None:
            hits.append(kw)
            continue
        start = 0
        while True:
            idx = situation_text.find(kw, start)
            if idx == -1:
                break
            if _crisis_guard_pass(situation_text, kw, idx, guard):
                hits.append(kw)
                break
            start = idx + 1
    return hits


def _exhaustion_hit(situation_text: str, exhaustion_kw: list) -> list:
    """匹配耗竭关键词，对'崩溃'做上下文排除：若紧邻技术/市场词则不判耗竭。"""
    hits = []
    for kw in exhaustion_kw:
        if kw not in situation_text:
            continue
        if kw == "崩溃":
            # 遍历所有命中位置：任一非技术语境的命中即判个人耗竭
            start = 0
            personal_hit = False
            while True:
                idx = situation_text.find("崩溃", start)
                if idx == -1:
                    break
                window = situation_text[max(0, idx - _BENGKUI_WINDOW): idx + 2 + _BENGKUI_WINDOW]
                if not any(ctx in window for ctx in _BENGKUI_TECH_CONTEXT):
                    personal_hit = True
                    break
                start = idx + 1
            if personal_hit:
                hits.append(kw)
        else:
            hits.append(kw)
    return hits


# 量化尾缀透明：『没多少存款』『没什么存款』『没有一点存款』的否定落在 window 之外，隔着一个量词照样是否定
_NEG_QUANTIFIER_TAILS = ("多少", "什么", "一点", "半点", "一分")


def _has_negation_prefix(text: str, idx: int, window: int = 2) -> bool:
    """D1: 检查 idx 前 window 字符内是否含否定词（没/无/不/未/还没）。

    "还没" 整体优先（2字），其次逐字符检查单字否定。
    window=2 覆盖『没结婚』(前1字)和『不想结婚』『没有孩子』(前2字含否定)。
    前缀以量化尾缀（多少/什么/一点/半点/一分）结尾时，尾缀视为透明、窗口顺延其长度：
    『没多少存款』『没什么存款』判否定；『还有多少存款』仍为肯定。
    """
    prefix = text[max(0, idx - window): idx]
    for tail in _NEG_QUANTIFIER_TAILS:
        if prefix.endswith(tail):
            prefix = text[max(0, idx - window - len(tail)): idx]
            break
    if "还没" in prefix:
        return True
    negation_1char = {"没", "无", "不", "未"}
    return any(c in negation_1char for c in prefix)


def _kw_in_text(kw: str, text_lower: str) -> bool:
    """D5: 关键词是否命中文本（text_lower 为小写化后的文本）。

    ASCII 短键用边界正则防子串误命中；中文键直接子串匹配。
    """
    if kw in _ASCII_BOUNDARY_KEYS:
        return bool(_ASCII_BOUNDARY_RE[kw].search(text_lower))
    return kw in text_lower


def _wants_partner(before: str) -> bool:
    """『想找对象 / 想找个对象 / 去找个对象 / 想有个对象』——想要而还没有。

    『刚找了个对象 / 找到了对象』里的『找』带完成标记，不算。before 是关键词前同小句的若干字。
    """
    i = before.rfind("找")
    seeking = i != -1 and not any(c in before[i + 1:] for c in "了到着")
    return seeking or "想" in before


def _wants_child(before: str) -> bool:
    """『要孩子 / 想要个 / 打算要 / 准备要 / 生孩子 / 想生个』——想要而还没有。

    『我要带孩子 / 想给亲生孩子… / 想再要一个』字面相近但已经有了，不算。
    """
    if "亲生" in before:
        return False
    return (before.endswith("要") or "想要" in before or "算要" in before or "备要" in before
            or before.endswith("生") or "生个" in before)


# ── 处境词的「现状」守卫 ──────────────────────────────────────────────────────
# 处境词只在说的是当事人自己的现状时才算数。下面每一张表都是一种「不算」的情形；
# 一律从严（宁可不记，不捏造），每张表在 tests/test_hard_times.py 里都配了真信号孪生句。
# 向前看处境词所在的整个小句（_clause_prefix 遇标点即截断）；被动标记『被』『了』透明。
_CUE_WHOLE_CLAUSE = 400   # 只要一个不换气的长句
_CUE_RECENT = 12          # 担心 / 传闻只看这么近，再远的与处境词无关
_CUE_LOOKAFTER = 14       # 处境词之后看这么远（可跨标点）：否认、已翻篇的迹象
_CUE_PREV_CLAUSE = 30     # 紧邻的前两个小句各看这么长：假设词可以落在那里
_CUE_NEGATION_NEAR = re.compile(r"[没未不]")              # 最近 4 字内：『不考虑关店』『没说过会裁员』；『没法经营只能关店』里的『没』离得远，不算
_CUE_NEGATION_ADJACENT = re.compile(
    r"别(?:老|再|总|总是|去|成天|一天到晚|跟着|一直|老是|天天)?(?:想着?|打算|考虑|提|劝|催|逼)(?:我(?:们)?(?:把|替|帮|给|跟)?)?$"
    r"|(?:劝|求)我(?:们)?(?:千万|绝对|再三|一直)?(?:别|不用|不必)?(?:把|替|帮|给|跟)?$"
    r"|(?:叫|让)我(?:们)?(?:千万|绝对)?(?:别|不用|不必)$|无$|非$|非得$|非要$")  # 只认紧邻：『无法经营只能关店』里的『无』不算
_CUE_NEGATION_IDIOM = re.compile(r"不(愉快|错|好|幸|满|利|安)$")     # 这些『不』是形容词的一部分：『工作不愉快被裁员了』不是否认
_CUE_REDUP_QUESTION = re.compile(r"(.)不\1")              # 『要不要』『关不关』是两难 / 疑问，不是否认
_CUE_NEAR_MISS = re.compile(r"(差点儿?|差一(?:点儿?)?|险些|几乎|好在|幸亏|幸好|(?<!没)躲过|逃过).{0,2}$")
# 躲过了这一轮：『躲过』离处境词再远也算近失；『我没躲过』不算
_CUE_ESCAPE = re.compile(r"(?<!没)(?:躲过|逃过|幸免|免于|幸亏|好在|幸好|差点儿?|差一(?:点儿?)?|险些)")
_CUE_WORRY = re.compile(r"怕|担心|害怕|担忧|焦虑")
# 担心成了真：『担心了很久，终于失业了』是现状，『担心真的会裁员』还只是担心
_CUE_REALIZED = re.compile(r"结果|终于|果然|应验|怕什么来什么|真的(?!会|要|将|可能)")
# 假设词可以落在紧邻的前两个小句里——『如果店里继续亏下去，只能关店了』『万一疫情再反复，订单往下掉，工厂只能倒闭了』；
# 本小句已经回到现实的除外——『如果不行我就回老家，现在只能关店了』。
# 取舍与打算也是还没发生：『与其被裁，不如主动走』『宁愿降薪也不辞职』『到时候被裁员了怎么办』
_CUE_HYPOTHETICAL = re.compile(r"如果|要是|万一|一旦|即使|哪怕|假如|倘若|若是|就算|即便|假设|倘使|纵使|设若|真到了|与其|宁愿|宁可|宁肯|到时候|真要|除非|说不定|早晚")
_CUE_REALITY = re.compile(r"现在|如今|今年|这次|真的|确实|其实|到底|最终还是|后来|已经|眼下|当下|目前|毕竟|结果|终于|果然")
# 传闻、媒体：说的是外面的事，不是我身上事。『网上开店』『做新闻的』是职业，不算
_CUE_HEARSAY = re.compile(r"听说|据说|传闻|传言|(?<![做是干学跑采编当])新闻|网上(?!开|卖|做|接|直播|教|写|店|客|购|课)|报道|消息"
                          r"|都说|都在说|都在传|都在转(?!让|租|移|行)|视频里|群里|电视上说|电视里|报纸上|报上说|抖音上|抖音里|朋友圈|热搜|刷到|帖子里"
    r"|网传|(?:外面|身边|周围|到处)(?:都)?在|(?:好多|很多|不少)(?:公司|厂|店)(?:都)?在")
_CUE_HEARSAY_STRONG = re.compile(r"听说|据说|传闻|传言|新闻|网上|报道|消息|都说|都在说|都在传|都在转(?!让|租|移|行)|网传|视频里|群里|电视|报纸|热搜|刷到|帖子里")
_CUE_HEARSAY_REPORTING = re.compile(r"说|讲|传|报道|议论|晒|聊|发帖|转发")
# 『我在公司群里被通知裁员了』：我是被动的受事，同一个小句里的传闻词说的不是外面的事
_CUE_SELF_PASSIVE = re.compile(r"我(?!们)[^，。]{0,8}?被")   # 『我们公司被报道裁员了』里的『我们』不算
_CUE_HEARSAY_AFTER = re.compile(r"^的?(新闻|消息|报道|传闻|传言|风声|风险|几率|概率|可能性)"
                                 r"|^的事[^，。]{0,4}(?:听说|听讲|知道了|看到了|刷到|网上看|新闻里)"
                                 r"|^的事[^，。]{0,6}(?:谁没|见得多|听多了|天天有|常有|多了去了|多了|有的是|不稀奇|很常见|太常见)"
                                 r"|^的事[^，。]{0,4}(?:再想想|再考虑|再说|再议|还没定|没定|先放一放|放一放|先不定)")      # 『裁员新闻』『倒闭的消息』『被裁员的风险』
# 『丢了工作证』丢的是证件；『被辞退了证都开了』不是。『失业证明怎么开』『失业证该怎么办』是打听怎么办证，
# 与『失业保险怎么领』同一待遇；『失业证办不下来』说的是办不下来这件事，照常算
_CUE_AFTER_CERTIFICATE = re.compile(
    r"^了?证(?:明|件|券)?(?:$|怎么|如何|该|能不能|哪里|在哪|去哪|需要|好不好办|办不办|好办|难办"
    r"|(?:能|可以)(?:办|开|领|申请|补|代办))")
# 受事写在处境词后面：『被裁员的是我朋友』『失业了，说的是我哥』；『被裁员的确实是我朋友』『被裁的名单里有我爸』
_CUE_POSTPOSED = re.compile(r"^(?:了?[，,]?(?:说|讲|指)?的是|了?的(?!事))")
_CUE_PATIENT_UNKNOWN = re.compile(r"不知道(?:是)?谁|不知(?:道)?(?:是)?谁|还不知道$")   # 『被裁员的还不知道是谁』
_CUE_PATIENT_LIST = re.compile(r"^(?:[^，。]{0,6}?(?:里|上|当中|之中|中间))?(?:就|也|都|还)?(?:是|有|包括)")   # 『被欠薪的有我哥』『名单上有我爸』
# 『被裁员的是我朋友』是分裂句（……的是 X）；后面没点到人的（『被裁员的是运营部』）不是我的事。
# 『被裁员的人是我』『失业的同学是我学姐』『倒闭的那家店是我常去的』是判断句：主语里有人称的看主语，否则看表语
_CUE_CLEFT_AFTER = re.compile(r"^了?[，,]?(?:说|讲|指)?的是")
_CUE_PREDICATE_IS = re.compile(r"^(?P<subject>[^，。]{0,8}?)(?:就|也|正|确实|真正|其实)?(?:的)?是")
_CUE_PREDICATE_IS_MINE = re.compile(   # 表语说的是我或我的店：『是我』『是我开的』『是我们家开的』；『是我常去的』不是
    r"^我(?:们)?(?:家)?(?:$|[，。！？；、]|的|开|做|办|经营|合伙|一起|俩|几个|自己|一个|跟|和)")
# 光秃秃的『的』后面是话题加评述：『失业的同学我昨天碰到了』『倒闭的那家店我上周还去过』——话题不是我，
# 后半句的『我』就不是受事。只有话题是我自己（『被裁员的我不知道怎么办』）才算我的事
_CUE_TOPIC_IS_ME = re.compile(r"^我(?:们)?")
_CUE_TOPIC_MY_GROUP = re.compile(r"^我(?:们)?(?:的)?(?:公司|店|厂|单位|部门|团队|组|班|学校|小区|村|镇|市|国|这边|那边|这里|那边)")
_CUE_COMMENT_ABOUT_OTHERS = re.compile(   # 『被裁员的我也认识几个』：后半句说的是我认识的别人
    r"^我(?:们)?(?:也|都|还|只|就|以前|之前|原来|早|倒)?(?:认识|见过|碰到|碰见|遇见|遇到|听说|帮过|劝过|安慰过|扶过|救过|陪过|照顾过)")
_CUE_STATE_CUES = ("撑不住", "撑不下去")   # 『快撑不住了』是正在恶化的现状；『快倒闭了』是还没发生
# 未然：『公司要裁员』『我快失业了』『老板要给我降薪了』『这样下去会失业』『眼看要关店了』；
# 『公司面临裁员』『公司或将裁员』『店迟早倒闭』
_CUE_UNREALIZED = re.compile(r"(准备|计划|打算|想要|即将|将要|将会|可能|也许|说不定|预计|眼看|快要|面临|或将|迟早|濒临|酝酿|着手|急着|想|要|会|快)"
                             r"(?:给|把|让|叫|被|是|又|都|也|再|还|我|们|要|快)*$")
_CUE_OPEN_CHOICE = re.compile(r"(?:会|要|能不能|会不会)[^，。]{0,8}还是$")   # 『老板会给我涨薪还是降薪』——还没定
# 不带『会 / 要』的两难（『是给我升职还是降薪』『调岗还是降薪』）要句子里另有『还没定』一类的未定标记才算；
# 『最后还是被裁员了』没有未定标记，是既成事实
_CUE_OPEN_CHOICE_BARE = re.compile(r"[^，。]{0,10}还是$")
_CUE_UNDECIDED = re.compile(r"还没定|没定|没想好|没决定|待定|没敲定|没说定|没说法|没个准信|没准信|二选一|两选一|犹豫|纠结|两难|拿不定")
_CUE_OPEN_CHOICE_AFTER = re.compile(r"^还是[^，。]{0,8}")   # 『是降薪还是走人』——处境词是第一个选项
_CUE_NOT_AN_ADVERB = re.compile(r"[愉轻明欢爽痛凉]快$")   # 『工作不愉快被裁员了』：这个『快』是形容词的一部分
_CUE_INFORMATIONAL = re.compile(r"(想了解|了解|咨询|问问|打听|查|想知道|研究|帮|帮人|给人|替|替人|做|办"
                                 r"|负责|拟定|牵头|参与|组织)(一下|下)?$")
# 问手续的句子，问号也可以落在处境词前面：『被裁了怎么申请失业金』『在哪里可以领失业金』
_CUE_QUESTION_BEFORE = re.compile(
    r"(?:怎么|如何|在哪里|在哪|去哪|哪里|哪能)(?:可以|能|才能|去|要|得)?(?:申请|领|办|办理|写|开|拿|转移|退|补|查|注册|填)$")
# 处境词之后：否认可以隔一个标点（『我们公司裁员了但我没事』）；打听、话题性的说法不隔标点
_CUE_AFTER_DENIAL = re.compile(
    r"^吗|^么|没有我|名单上没|没轮到|轮不到|没轮上|没我|不是我|不包括我|不包含我|我没事|跟我没关系|跟我无关|与我无关|没我的事|不关我的事"
    r"|没裁到|没裁着|没落到|没波及|没影响|我没降|我没被|我没裁|我没失业|我没走"
    r"|了没|了吗|了嘛|了么|就不提|先不提|不提了|先不说|就别提|别提了|别再提|就别说了|别再说了"
    r"|想多了|多虑了|多心了|自己吓自己|吓自己"
    r"|先放一放|先放放|先搁|以后再说|改天再说|下次再说"
    r"|(?<!没)(?:躲过|幸免|逃过)")
# 打听与话题：赔偿怎么算、名单、流程、替公司办这件事的 HR 立场（通知、协议、职工）；
# 『怎么申请 / 怎么领 / 在哪里办 / 申领 / 关系转移』是问手续，与『怎么办』『怎么维权』（问处境本身）不同；
# 『被裁员的事让我睡不着』的『事』是自己的事，不是话题——『裁员的事就不提了』由否认那一表去挡。
# 『裁员名单上有我』：名单里点到我的照常记
_ME_END = r"(?=$|[，。！？；、,.!?;:…—]|也|都|就|一个|的|和|跟|与|还有|以及|及)"   # 『名单里有我哥』不是我
_WE_END = r"(?=$|[，。！？；、,.!?;:…—]|几个|俩|仨|的)"                          # 『通知了我们组长』是组长
_CUE_COUNT_NAMES_ME = re.compile(
    r"我(?:们)?(?:仨|俩|几个|两(?:个)?)?就是其中|我是其中|其中一个是我|其中之一是我|包括我|就有我|也有我"
    r"|(?:名单里(?:有|包括)我|通知了我)" + _ME_END
    + r"|(?:名单里(?:有|包括)我们|通知了我们)" + _WE_END
    + r"|我在名单(?:上|里|中|内)(?!之|外|以)"
    r"|(?:我|我们)(?:仨|俩|几个|两(?:个)?)?(?:也|都)?(?:收到了?|接到|被通知|被约谈|被叫去|被谈话)")
_CUE_LIST_HAS_ME = re.compile(r"^了?名单(?:里|上|中|之中|当中)?(?:也|都|就)?(?:有|包括)(?:我" + _ME_END + r"|我们" + _WE_END + r")")
# 『公司又在裁员了』『公司在裁员』『公司开始裁员了』：公司 / 厂 / 部门正在裁，句子里没点到我的，不是我的现状
_CUE_COMPANY_ACTOR = re.compile(
    r"(?:公司|集团|企业|单位|厂里?|部门|车间|门店|银行|学校|医院|总部|分行|支行|分部|事业部|网点|校区|院区|基地|站点|分站|网站|[\u4e00-\u9fff]{1,4}部)"
    r"(?:又|也|都|还|在|正在|开始|已经开始|又开始|已经在|又要在)+[^，。]{0,3}$")
_CUE_AFTER_TOPICAL = re.compile(
    r"^了?(赔偿|补偿|怎么算|怎么赔|如何赔|赔多少|能赔|政策|标准|职工|人员|员工|职员|工人|学生|客户|一批人|名单|流程|方案"
    r"|着落|的套路|谈判|面谈|沟通|谈话|学籍|党籍|N\+1|潮|率"
    r"|^了?(?:[一二两三四五六七八九十百千\d]+(?:多|几)?个(?:人|员工|同事|职员|工人)?"
    r"|[一二两三四五六七八九十百千\d]+(?:多|几)(?:人|员工|同事|职员)?"
    r"|[一二两三四五六七八九十百千\d]+(?:人|员工|同事|职员|工人)|人)$"
    r"|^了?(?:一半|半数|过半|大半)(?:的)?(?:人|同事|员工|职员|工人)"
    r"|通知(?:书)?(?:怎么|如何|长什么样|什么样|丢了|模板|格式|范本|样本|在哪|哪里|要|需要)|申请书|协议|条款|资格|材料|手续"
    r"|怎么(?:申请|领|写|办理|转移|操作|填|开|拿|查|注销|转|补|退|续)"
    r"|如何(?:申请|领|写|办理|转移|操作|填|开|拿|查)"
    r"|(?:在哪里|在哪|去哪|哪里|哪能)(?:办|领|申请|开|拿|退)"
    r"|(?:能不能|可不可以|可以|能)(?:领|申请|提前领|代领|补领)"
    r"|申领|需要什么|要什么|什么材料|什么条件|什么流程"
    r"|(?:救济金|补助金|补助|保险|金|登记|补贴|救济)(?:的)?(?:关系)?(?:怎么|如何|哪里|哪能|在哪里|在哪|去哪|能不能|能|可以|需要|申领|领|申请|转移|办|流程|条件|政策|标准|手续))")
# 过去的事：『去年被裁员，三个月后就找到新工作了』。只有过去时间词还不够——
# 『去年被裁员，至今没找到工作』人还在难处里；要同时出现『已经翻篇』的迹象才不算现状。
# 『后来』『如今』本身不算迹象：『去年失业了，如今很迷茫』说的还是眼下的难处。
# 过去时间词加上定语的（『之前失业的时候』『去年倒闭的那家店』）说的是一段往事
_CUE_PAST = re.compile(r"去年|前年|往年|上一年|早先|以前|之前|从前|曾经|曾|当年|那年|当初|早年|前几年|头几年|那时候|那会儿|那阵子|上家|前东家|上一家|上次|上回|原先|原来那")
_CUE_PAST_NOUN = re.compile(r"^(?:的时候|那段|那阵子|那时|那会儿|的日子)|^的(?!我)")
_CUE_BOUNDED_DURATION = re.compile(r"^(了)?(?:大约|差不多|快|将近|总共|一共)?[一二两三四五六七八九十百\d]+个?(?:月|年|周|星期|天)(?!了)")
_CUE_RESOLVED_AFTER = re.compile(
    r"已经(?:找到|上岸|入职|再就业|结清|想通|走出来|翻篇|好转|回暖|恢复|当上)|总算"
    r"|就(?:找到|上岸|入职|缓过来|熬过去)|(?:又|重新)(?:找到了|上岗|入职|开张|开|做|干|创业|租)|上岸了"
    r"|(?<![想要盼])找到(?:了|一份|新)"
    r"|(?<![没不])考上|开了一家|开起了?|做起了?|做了点|干起了?|跳槽|解脱|新工作|涨回来|换了一家|换了家|另起炉灶|翻了身"
    r"|去(?:了)?(?:竞争对手|别家|新公司|大厂|新东家)|自己(?:开|做|干|当)(?:了|起|上)?"
    r"|(?<![没还不])(?:恢复了|回暖|好转|好多了|好起来了|缓过来了|熬过来了|走出来了|结清了|还清了|讨回来了|补回来了|翻篇)")
_CUE_RESOLVED_PREV = re.compile(r"刚(?:入职|找到|上岗|开张|换)|已经(?:找到|上岸|入职|再就业|缓过来)")
_CUE_STILL_AFTER = re.compile(r"现在还|至今|到现在|一直|仍然|仍旧|还是没|仍未")
_CUE_RELAPSE = re.compile(r"又(?:亏|赔|倒|关|失败|黄|砸|裁|失业|降薪|丢|没|被|丢掉)|又.{0,6}又")
# 人称：小句里离处境词最近的人称词是他称，说的才是别人的事
_CUE_SELF = re.compile(r"我们|我|本人|自己")
_CUE_OTHER_PERSON = (
    # 平辈、同伴
    "朋友", "闺蜜", "同事", "同学", "战友", "发小", "室友", "邻居", "隔壁", "亲戚", "家人", "亲人", "家里人",
    "人家", "别人", "对方", "客户", "甲方", "合伙人", "上司", "下属", "班主任", "师傅", "徒弟", "老师", "学生",
    # 伴侣（含从前的）
    "老公", "老婆", "爱人", "先生", "太太", "丈夫", "妻子", "媳妇", "老伴", "伴侣", "恋人", "男友", "女友",
    "男朋友", "女朋友", "对象", "未婚妻", "未婚夫", "前夫", "前妻", "前任",
    # 长辈、晚辈
    "爸爸", "妈妈", "父亲", "母亲", "爸妈", "父母", "儿子", "女儿", "孩子", "小孩", "孙子", "孙女", "侄子",
    "侄女", "外甥", "儿媳", "女婿", "爷爷", "奶奶", "姥爷", "姥姥", "外公", "外婆", "公公", "婆婆", "岳父",
    "岳母", "丈母娘", "老丈人", "叔叔", "阿姨", "姑姑", "舅舅", "姨妈", "婶婶", "伯伯", "继父", "继母",
    "老爸", "老妈", "咱爸", "咱妈", "亲家", "舅妈", "姑父", "姨父", "小舅子", "大姑姐", "外孙", "外孙女",
    # 兄弟姐妹及其配偶
    "哥哥", "姐姐", "弟弟", "妹妹", "兄弟", "姐妹", "表哥", "表弟", "表姐", "表妹", "堂哥", "堂弟", "堂姐",
    "堂妹", "嫂子", "姐夫", "妹夫", "表嫂", "堂嫂", "弟妹",
    # 口语的短称
    "我爸", "我妈", "我哥", "我姐", "我弟", "我妹", "我叔", "我舅", "我姨", "我姑", "我姥", "我爷", "我奶",
    # 职场上的他称与代词
    "领导", "老板", "他们", "她们", "他", "她", "你", "您", "你们",
    # 师承、学缘、同乡同伴
    "师兄", "师姐", "师弟", "师妹", "学长", "学姐", "学弟", "学妹", "同门", "师叔", "师伯", "徒孙",
    "同乡", "同行", "队友", "网友", "搭档", "伙伴", "同桌", "同屋",
    # 干亲、继养
    "干爹", "干妈", "干爸", "干娘", "干哥", "干姐", "干儿子", "干女儿", "继子", "继女", "养父", "养母", "养子", "养女",
    # 远房与姻亲
    "表舅", "堂叔", "表叔", "堂舅", "表姨", "堂姨", "表姑", "堂姑", "表侄", "侄媳", "孙媳", "曾孙", "重孙", "曾祖母",
    "亲家母", "亲家公", "大伯", "大妈", "小叔", "小舅", "小姨", "大姑", "小姑", "连襟", "妯娌", "小叔子", "大伯哥", "小姑子",
    # 职务称谓（『我们组长被辞退了』『我们会计失业了』）
    "组长", "主管", "经理", "会计", "主任", "科长", "处长", "店长", "队长", "班长", "出纳", "领班", "包工头", "工头", "书记",
    "厂长", "校长",
    # 生意上的第三方与从前的东家（『供应商倒闭了』『上家倒闭了』）
    "供应商", "合作方", "合作商", "上游", "下游", "上家", "前东家", "老东家", "上一家",
)
_CUE_OTHER = re.compile("|".join(map(re.escape, sorted(_CUE_OTHER_PERSON, key=len, reverse=True))))
# 『我是老师』『我是修车师傅』『刚当了爸爸』——他称词在这里说的是我自己，不算他称；
# 『我是替朋友问的』『我是帮朋友咨询的』是替别人打听，不算
_CUE_SELF_DESCRIPTION = re.compile(
    r"(?:我(?:就|也|现在|刚|之前|原来)?(?:是|当|做了|当了|成为|成了)(?:一个|个|做|干|当|一名)?[^，。]{0,4}"
    r"|我(?:就|也|现在|刚|之前|原来)?(?:做|干|学)(?:过|了|起)?[^，。]{0,6}"
    r"|刚(?:刚)?(?:当|做)(?:了|过)?(?:一个|个|做)?[^，。]{0,2})$")
_CUE_ASKING_FOR = re.compile(r"[替帮为给]$")
_CUE_ASKING_FOR_PREV = re.compile(r"替|帮")   # 前一个小句里的『替 / 帮 + 别人 + 问』
_CUE_ASKING = re.compile(r"问|打听|咨询|了解|查")
_CUE_JOINT_SUBJECT = re.compile(r"^我(?:们)?(?:和|跟|与|还有)")   # 『我和同事一起被裁员了』
_CUE_JOINT_LIST = ("我", "我们", "我俩", "我们俩", "本人", "我自己")   # 『我、我老婆都失业了』——顿号是小句边界，前一个小句只有『我』
# 别人的店 / 公司：『我家楼下的店倒闭了』『和我们合作的那家公司倒闭了』『楼下面馆倒闭了』『小区门口的水果店倒闭了』
# 『我们小区那家健身房倒闭了』——方位词（可隔『门口 / 旁边 / 的』）加店种名词。
# 店是『我开的 / 我盘下的 / 我的 / 我们公司的』时不算（那些写法里过不了『的』）
_CUE_OTHER_PLACE = re.compile(
    r"(?:楼[下上]?|对面|旁边|附近|小区|村子?(?:里|口|头)?|村口|村头|街口|街上|路口|巷口|路边|桥头|街角|合作|房东|邻居|门口"
    r"|镇上|县城|县里|写字楼|商场|工业园(?:区)?|园区|车站|菜市场)"
    r"(?:的|门口|旁边|楼下|附近|里面|下面|那边|这边|里|中){0,2}(?:那|这)?(?:家|间|个)?[^，。的]{0,5}"
    r"(?:店|馆|房|公司|厂|企业|铺子?|商行|摊|档口|门面|门市|作坊|吧|市|场|中心|室|厅|酒店|宾馆|旅馆|宿|站|所|院|园|台|柜|部)"
    r"(?:(?:都|也|已经|早就)?(?:关门|停业|歇业|转让|开不下去|撑不下去|撑不住|倒闭|关店|关了))?$")
_CUE_SELF_OBJECT = re.compile(r"(?:把|让|叫|给)我$")                   # 『老板把我裁了』——宾语是我
# 『老板辞退了我』：动词后的『了我』，后面接的是句读或承接词；『辞退了我弟』不是我
_CUE_ME_AFTER = re.compile(r"^(了|掉了)我(?:们)?(?:$|[，。！？；、,.!?;:…—]|以后|之后|才|就|也|都|还|现在|到|连|的时候|这事|这件事)")
# 『领导劝退我』『老板辞退我』：动词后直接带『我』就收尾——只在小句里没有『别人被…』的时候才算
_CUE_ME_BARE_AFTER = re.compile(r"^我(?:们)?(?:$|[，。！？；、,.!?;:…—]|我)")
_CUE_WAGE_CUES = ("欠薪", "拖欠工资", "工资拖欠", "发不出工资", "工资发不出",
                  "欠工资", "没发工资", "不发工资", "工资没发", "拖欠我们工资")
_CUE_WAGE_AGENT = ("老板", "领导", "包工头", "经理", "主管", "厂长")   # 欠薪类线索里的他称词，只有是欠钱的一方时（『老板欠薪三个月』）才算我的事；
                                      # 『表哥没发工资』『朋友被欠薪』是别人的事
# 『被优化了』既可以是裁员的委婉语，也可以是流程 / 代码 / 简历真的被改好了——宾语不是人就不算处境
_CUE_NOT_A_PERSON = ("流程", "代码", "系统", "方案", "结构", "算法", "模型", "页面", "性能",
                     "链路", "步骤", "路径", "逻辑", "配置", "架构", "接口", "简历", "话术",
                     "提示词", "文案", "文本", "标题", "脚本", "程序", "函数", "模块", "参数",
                     "排版", "内容", "段落", "句子", "措辞", "表达", "绩效", "考核")
# 『裁』的另一个意思——剪掉、砍掉：这些名词在句子里时，『被裁 / 裁了 / 裁掉』说的不是人
_CUE_CUT_OBJECTS = _CUE_NOT_A_PERSON + ("预算", "经费", "照片", "图片", "视频", "文件", "篇幅", "文章", "镜头", "画面", "价格",
                                      "费用", "开支", "成本", "面积", "尺寸", "菜单", "订单", "项目", "编制", "名额", "人员",
                                      "布料", "图纸", "片段", "时长", "字数", "课时", "文稿", "稿子", "文字", "台词", "歌词")
_CUE_CUT_OBJECT_AFTER = re.compile(r"^(?:一块|一张|一段|一截|一节|一页|一件)(?:布|纸|照片|视频|料|肉|蛋糕)")
# 被字句里『被』之前的主语：是人、是单位、是时间，说的才可能是当事人的裁员（『我被裁了』『我们部门被裁了』『上个月被裁了』）；
# 『年终奖被裁了』『班车被裁了』『一半人被裁了』的主语不是——黑名单枚举不完，改看这一条
_CUE_EMPLOYER_WORDS = re.compile(r"公司|单位|厂|企业|集团|部门|团队|组|车间|编制|岗位|职员|员工|同事|工友|人事|HR|客服|前台|后厨|班组|科室")
_CUE_TIME_SUBJECT = re.compile(
    r"^(?:上|下|这|那|前|去|今|当|明)?(?:个|半)?[^，。]{0,3}(?:月|年|周|星期|天|季度|初|底|末|时候|期间|以来)$"
    r"|^(?:刚|刚刚|已经|早就|前段时间|前不久|年前|年初|年底|试用期|实习期|头一年|第一年|年后|年后回来|年前)$")


_CUE_BEFORE_PASSIVE_ADVERB = re.compile(
    r"(?:还是|现在|如今|最后|果然|终究|终于|真的|已经|早就|刚刚|结果|后来|当年|当初|注定|难免|恐怕|可能|思来想去|想来想去"
    r"|早晚|迟早|到底|竟然|居然|偏偏|反正|总归|好像|似乎|肯定|确实|的确|其实|本来|原本|原来|怕什么来什么|仍然|依旧|照样"
    r"|说不定|一下子|常常|经常|总是|就是|真是|又|也|都|就|才|再|刚|真|却|竟|早|晚|总|老|仍|是|得|会|要)$")


def _cut_is_not_a_layoff(clause: str, cue: str, after: str) -> bool:
    """裸『被裁 / 裁了 / 裁掉』裁的是不是钱、物、服务，而不是人。"""
    if cue not in ("被裁", "裁了", "裁掉"):
        return False
    if any(n in clause for n in _CUE_CUT_OBJECTS) or _CUE_CUT_OBJECT_AFTER.match(after):
        return True
    patient = clause.split("被")[0] if "被" in clause else (clause if cue.startswith("被") else "")
    while True:   # 『现在还是被裁了』——剥掉状语，剩下的才是被裁的对象
        m = _CUE_BEFORE_PASSIVE_ADVERB.search(patient)
        if not m:
            break
        patient = patient[:m.start()]
    if patient and not _has_person_marker(patient) and not _CUE_EMPLOYER_WORDS.search(patient) \
            and not _CUE_TIME_SUBJECT.match(patient):
        return True   # 『年终奖被裁了』『一半人被裁了』
    m = re.search(r"把([^，。]{1,8})$", clause)
    if m and not _has_person_marker(m.group(1)) and not _CUE_EMPLOYER_WORDS.search(m.group(1)):
        return True   # 『把裤脚裁掉了』
    return False
# 『炒』的另一个意思：这些词在句子里时，『被炒了』说的是菜
_CUE_STIR_FRY = re.compile(r"(?:菜|饭|鸡蛋|蛋|肉|虾|面|米粉|河粉|牛河|花生|瓜子|豆|栗子|酱|馅|鱿鱼)$")


def _clause_suffix(text: str, pos: int, window: int) -> str:
    """pos 之后同小句的文字（遇标点即截断，最多 window 字）——_clause_prefix 的镜像。"""
    parts = _CLAUSE_BREAK_RE.split(text[pos: pos + window])
    return parts[0] if parts else ""


def _is_wage_cue(cue: str) -> bool:
    return cue in _CUE_WAGE_CUES or (cue.endswith("工资") and cue[:1] in ("欠", "拖"))


def _has_person_marker(clause: str) -> bool:
    return bool(_CUE_SELF.search(clause) or _CUE_OTHER.search(clause))


def _describes_the_speaker(text: str, start: int) -> bool:
    """text[start:] 处的他称词，是不是说话人对自己的描述：『我是老师』『刚当了爸爸』。
    『我是替朋友问的』是替别人打听，不算。"""
    if not _CUE_SELF_DESCRIPTION.search(text[:start]):
        return False
    return not (_CUE_ASKING_FOR.search(text[:start]) and _CUE_ASKING.search(text))


def _nearest_person(text: str):
    """text 里离末尾最近的人称词：(是不是自称, 这个词)；没有人称词时为 None。

    结束位置相同的取他称：『我爸』里的『我』不是自称。『我是老师』『刚当了爸爸』里的他称词
    说的是我自己，跳过。
    """
    last = None
    for pattern, is_other in ((_CUE_SELF, False), (_CUE_OTHER, True)):
        for m in pattern.finditer(text):
            if is_other and _describes_the_speaker(text, m.start()):
                continue
            if last is None or m.end() > last[0] or (m.end() == last[0] and is_other):
                last = (m.end(), is_other, m.group())
    return None if last is None else (not last[1], last[2])


def _postposed_is_other(cue: str, after: str, rest: str):
    """处境词后面『的 + rest』说的是谁：True = 别人，False = 我，None = 没点到人（回到前缀判断）。

    三种写法：
      分裂句、判断句——『被裁员的是我朋友』『被裁员的人是我』『失业的同学是我学姐』：主语里有人称的看主语，否则看表语；
      列举——『被欠薪的有我哥』『名单里有我爸也有我』：看最后一个；
      话题加评述——『失业的同学我昨天碰到了』『倒闭的那家店我上周还去过』：话题不是我，就不是我的事。
    欠薪类线索里『的』后面多半是欠钱的一方（『没发工资的老板跑了』），只有分裂句和列举句才看后置片段。
    """
    if _CUE_PATIENT_UNKNOWN.search(rest):
        return True   # 『被裁员的还不知道是谁』
    if _CUE_CLEFT_AFTER.match(after):
        named = _nearest_person(rest)
        return True if named is None else not (named[0] or _CUE_JOINT_SUBJECT.match(rest))
    copula = _CUE_PREDICATE_IS.match(rest)
    if copula and not _is_wage_cue(cue):
        subject, predicate = rest[:copula.end("subject")], rest[copula.end():]
        who = _nearest_person(subject)
        if who is None:
            who = _nearest_person(predicate)
            if who is not None and who[0]:
                return not bool(_CUE_PREDICATE_IS_MINE.match(predicate))
        return who is None or not who[0]
    listed = _CUE_PATIENT_LIST.match(rest)
    if listed:
        named = _nearest_person(rest)
        if named is None:
            return None   # 『被裁员的都是临时工』：回到前缀判断
        if _CUE_COMMENT_ABOUT_OTHERS.match(rest[listed.end():]):
            return True   # 『失业的同学里我也认识几个』
        return not (named[0] or _CUE_JOINT_SUBJECT.match(rest))
    if _is_wage_cue(cue) or _nearest_person(rest) is None:
        return None
    return not _postposed_topic_is_mine(rest)


def _postposed_topic_is_mine(rest: str) -> bool:
    """话题加评述里，话题是不是我自己：『被裁员的我不知道怎么办』是；
    『失业的同学我昨天碰到了』『被裁员的我们公司就有好几个』『被裁员的我也认识几个』不是。"""
    return bool(_CUE_TOPIC_IS_ME.match(rest) and not _CUE_TOPIC_MY_GROUP.match(rest)
                and not _CUE_COMMENT_ABOUT_OTHERS.match(rest))


def _cue_is_about_someone_else(clause: str, cue: str, after: str, prev_clause: str) -> bool:
    """处境词所在的小句，说的是不是别人的事。

    看小句里离处境词最近的人称词：是他称才算别人的事——『我朋友被裁员了』是朋友的事，
    『连我妈都知道我被裁员了』是我的事。受事写在处境词后面的也看：『被裁员的是我朋友』是朋友的事，
    『被裁员的是我』是我的事。他称词在句子里、受事却是我 的几种句式不算：
    把字句（『老板把我裁了』）、省略受事的被字句（『被老板辞退了』『结果被老板裁员了』）、
    动词后带『了我』或『我』（『老板辞退了我』『领导劝退我』）、联合主语（『我和同事一起被裁员了』『我、我老婆都失业了』）；
    欠薪类线索里他称词是老板 / 领导时读作欠钱的一方（『老板三个月没发工资』），『表哥没发工资』『朋友被欠薪』是别人的事。
    """
    post = _CUE_POSTPOSED.match(after)
    if post:
        rest = _CLAUSE_BREAK_RE.split(after[post.end():])[0]
        verdict = _postposed_is_other(cue, after, rest)
        if verdict is not None:
            return verdict
        # 『被裁员的都是临时工』：后置片段里没有人称，回到前缀判断
    # 处境词自己带着店名（『楼下的店关了』『我们楼的店关了』）：把『店』接回去再认是不是别人的店
    head = next((n for n in ("公司", "店", "厂") if cue.startswith(n)), "")
    place = _CUE_OTHER_PLACE.search(clause + head)
    if place and "被" not in clause[:place.start()] and not _CUE_SELF.search(clause, place.start()):
        return True
    nearest = _nearest_person(clause)
    if nearest is not None and nearest[0]:
        return False
    if nearest is None:
        # 『我是帮朋友咨询的，失业了怎么办』：处境词所在的小句没有人称，前一个小句在替别人打听——不是我的事
        asking_for_other = (_CUE_ASKING_FOR_PREV.search(prev_clause) and _CUE_ASKING.search(prev_clause)
                            and _nearest_person(prev_clause) is not None and not _nearest_person(prev_clause)[0])
        return bool(asking_for_other)
    passive_patient_other = "被" in clause and _has_person_marker(clause.split("被")[0])
    me_after = (_CUE_ME_AFTER.match(after)
                or (not passive_patient_other and _CUE_ME_BARE_AFTER.match(after)))
    if ("我" in cue or _CUE_JOINT_SUBJECT.match(clause) or prev_clause in _CUE_JOINT_LIST
            or _CUE_SELF_OBJECT.search(clause)
            or (not cue.startswith("被") and me_after)):   # 『同事被裁了｜我怕下一个是我』不是我
        return False
    if "被" in clause and not passive_patient_other:
        return False
    if _is_wage_cue(cue):
        agent = nearest[1] in _CUE_WAGE_AGENT
        before_agent = clause[:clause.rfind(nearest[1])]
        others_before = any(not _describes_the_speaker(clause, m.start()) for m in _CUE_OTHER.finditer(before_agent))
        return not agent or others_before   # 『朋友公司的老板欠薪』是朋友的老板，不是我的
    return True


def _cue_is_over(text: str, cue: str, idx: int, before: str, after: str, prev_clause: str) -> bool:
    """处境词说的是一段已经翻篇的往事吗（『去年失业过一次，后来上岸了』『之前失业的时候』）。"""
    if (after.startswith("过") and not after.startswith("过了") and not _CUE_STILL_AFTER.search(after)
            and not re.search(r"(?:从来|从|一直|还|总|老)没", before + cue)):   # 『工资从来没发过』『工资一直没发过』是持续态
        return True
    if not _CUE_PAST.search(before) or _CUE_STILL_AFTER.search(after):
        return False
    if _CUE_RELAPSE.search(after):   # 『后来做了点小生意，又亏了，现在很迷茫』——人还在难处里
        return False
    if _CUE_PAST_NOUN.match(after) and not _CUE_SELF.search(after):
        return True
    return bool(after.startswith("过")
                or _CUE_BOUNDED_DURATION.match(_clause_suffix(text, idx + len(cue), 12))
                or _CUE_RESOLVED_AFTER.search(after) or _CUE_RESOLVED_PREV.search(prev_clause))


def _cue_is_current(text: str, cue: str, idx: int) -> bool:
    """处境词在这里说的是当事人自己的现状吗。

    不算的情形：否认 / 打消（前后都查）、担心、假设（含紧邻前两个小句里的假设词）、传闻、近失（差点）、
    他人、已翻篇的往事、未然、打听，以及宾语不是人的『被优化』。
    两难（『要不要关店』『关不关店』）与被动处境（『不得不关店』）照常算现状。
    """
    clause = _clause_prefix(text, idx, _CUE_WHOLE_CLAUSE)
    before = clause.rstrip("被了")
    recent = before[-_CUE_RECENT:]
    cue_end = idx + len(cue)
    after = text[cue_end: cue_end + _CUE_LOOKAFTER]
    clause_start = idx - len(clause)
    prev1 = _clause_prefix(text, clause_start - 1, _CUE_PREV_CLAUSE) if clause_start >= 1 else ""
    pos = clause_start - 1 - len(prev1) - 1
    prev2 = _clause_prefix(text, pos, _CUE_PREV_CLAUSE) if pos >= 0 else ""

    if (cue.startswith("被优化") or re.match(r"被[^，。]{1,4}优化", cue)) and before.endswith(_CUE_NOT_A_PERSON):
        return False
    # 『预算被裁了一半』『我把视频裁掉了一段』『我裁了一块布』：裁的不是人（『被公司裁了』『我们部门被裁了一半』才是）
    if _cut_is_not_a_layoff(clause, cue, after):
        return False
    if cue in ("被炒了", "被炒鱿鱼", "把我炒了") and _CUE_STIR_FRY.search(clause):
        return False   # 『菜被炒了』『饭被炒了』
    if cue == "裁了我" and idx > 0 and text[idx - 1] == "被":
        return False   # 『被裁了我才知道』是被字句加『了』，不是『老板裁了我』；由『被裁』那一处去记
    suffix = _clause_suffix(text, cue_end, 10)
    if (_CUE_AFTER_DENIAL.search(after)
            or (_CUE_AFTER_TOPICAL.match(suffix) and not _CUE_LIST_HAS_ME.match(suffix)
                and not _CUE_COUNT_NAMES_ME.search(text[cue_end: cue_end + 24]))
            or (cue.endswith("没发") and re.match(r"^(货|票|生|现)", after))   # 『工资没发货款』
            or _CUE_HEARSAY_AFTER.match(_clause_suffix(text, cue_end, 6))
            or _CUE_AFTER_CERTIFICATE.match(_clause_suffix(text, cue_end, 8))):
        return False
    if re.match(r"^就" + re.escape(cue), after) or (clause.endswith("就") and text.startswith(cue, idx - len(cue) - 1)):
        return False   # 『被裁就被裁吧』『失业就失业吧』是认命的说法，不是陈述（两处处境词都不记）
    if before.endswith("会不会"):          # 对将来的不确定：『会不会被裁员，谁也说不准』
        return False
    if before.endswith("离") and after.startswith("不远"):   # 『离倒闭不远了』——还没发生
        return False
    # 两难：『要不要关店』；处境词的首字补全了正反问——『关不』+『关店』——是真在为难，不是否认
    if _CUE_REDUP_QUESTION.search(before[-3:]) or _CUE_REDUP_QUESTION.fullmatch(before[-2:] + cue[:1]):
        return True
    # 否认。否定式的线索（『找不到工作』『工资没发过』『没发工资』）本身就是现状，前面的『一直没 / 从来没』不是对它的否认
    if not re.search(r"[没无不]", cue):
        tail = _CUE_REDUP_QUESTION.sub("", before[-4:].replace("不得不", ""))
        if (_CUE_NEGATION_NEAR.search(tail) and not _CUE_NEGATION_IDIOM.search(before)) or _CUE_NEGATION_ADJACENT.search(before):
            return False
    if _CUE_NEAR_MISS.search(before[-5:]) or _CUE_ESCAPE.search(before):
        return False
    if _CUE_WORRY.search(recent) and not _CUE_REALIZED.search(recent):
        return False
    hypothetical = _CUE_HYPOTHETICAL.search(clause) or (
        not _CUE_REALITY.search(clause) and _CUE_HYPOTHETICAL.search(prev2 + " " + prev1))
    # 传闻看整个小句；前一个小句在转述（『大家都说今年行情差，裁员的多』）而本小句没点到我的，也不算
    # 前一个小句只有『外面在 / 好多店都在』这种弱说法时，还要有转述动词才算传闻（『外面在下雨，店里生意不好』不是）
    prev_hearsay = _CUE_HEARSAY.search(prev1) and (
        _CUE_HEARSAY_STRONG.search(prev1) or _CUE_HEARSAY_REPORTING.search(prev1))
    hearsay = (_CUE_HEARSAY.search(before) and not _CUE_SELF_PASSIVE.search(clause)) or (
        prev_hearsay and not _CUE_SELF.search(clause) and "我" not in cue)
    if hypothetical or hearsay:
        return False
    if _cue_is_over(text, cue, idx, before, after, prev1):
        return False
    if _cue_is_about_someone_else(clause.rstrip("了"), cue, after, prev1):
        return False
    if (not _is_wage_cue(cue) and "我" not in cue and not _CUE_SELF.search(text)
            and (_CUE_COMPANY_ACTOR.search(before) or before.startswith("开始"))):
        return False   # 『公司又在裁员了』：公司在裁，句子里没点到我的
    not_yet = _CUE_OPEN_CHOICE.search(before) or (
        _CUE_OPEN_CHOICE_BARE.search(before) and _CUE_UNDECIDED.search(text)) or (
        cue not in _CUE_STATE_CUES and _CUE_UNREALIZED.search(before) and not _CUE_NOT_AN_ADVERB.search(before))
    if not_yet or _CUE_OPEN_CHOICE_AFTER.match(after) and _CUE_UNDECIDED.search(text):
        return False
    if _CUE_INFORMATIONAL.search(before) or _CUE_QUESTION_BEFORE.search(before):
        return False
    return True


def _hard_times_cues(situation_text: str) -> list:
    """命中的处境线索（裁员 / 失业 / 降薪 / 关店 / 欠薪…），按 YAML 顺序。

    只报最长的那一条：『被裁员了』同时含『被裁员』『被裁』『裁员』，报三遍是噪音。
    每一次出现都单独过 _cue_is_current：『同事被裁员了，我也被裁了』前一处不算，后一处算。
    同一处出现有长短两种写法时（『被裁』『被裁员』），按最长的写法判断——
    『被裁员的是我朋友』里的『被裁』跟着『被裁员』一起不算，不能绕过去。
    """
    cues = _HARD_TIMES.get("cues", [])
    found = []   # (起点, 终点, 线索)，按 YAML 顺序
    for c in cues:
        for m in re.finditer(re.escape(c), situation_text):
            longer = [o for o in cues if o != c and o.startswith(c) and situation_text.startswith(o, m.start())]
            if _cue_is_current(situation_text, max(longer, key=len) if longer else c, m.start()):
                found.append((m.start(), m.start() + len(c), c))
    for pattern, label in _CUE_PATTERNS:
        for m in pattern.finditer(situation_text):
            if _cue_is_current(situation_text, m.group(), m.start()):
                found.append((m.start(), m.end(), label))
    # 两处线索在文字上重叠时只留一处：长的留，一样长留先开始的（『被裁了』里的『被裁』与『裁了』），
    # 区间完全相同的留词表里的那条（『工资一直没发』既有词表条目、又有模式条目）
    def superseded(i):
        s0, e0, c = found[i]
        return any(j != i and d != c and s0 < e1 and s1 < e0
                   and (e1 - s1 > e0 - s0 or (e1 - s1 == e0 - s0 and (s1 < s0 or (s1 == s0 and j < i))))
                   for j, (s1, e1, d) in enumerate(found))

    matched = [c for i, (s0, e0, c) in enumerate(found) if not superseded(i)]
    return list(dict.fromkeys(c for c in matched if not any(c != o and c in o for o in matched)))


# 启发库检索打分用的处境词：固定几个能出现在转译正文里的通用词，加上用户话里出现的处境词
# 换算成文章里的说法（『被优化了』『空窗期』这类口语不会写在文章里，但『拖欠工资』的文章写法是『欠薪』）
_HARD_TIMES_SCORING_WORDS = ["裁员", "失业", "降薪", "关店", "欠薪", "生意难做", "寒冬"]
_CUE_SCORING_BRIDGE = {"拖欠工资": "欠薪", "工资拖欠": "欠薪", "发不出工资": "欠薪", "工资发不出": "欠薪",
                       "被裁": "裁员", "把我裁了": "裁员", "被优化": "裁员", "被辞退": "裁员", "辞退": "裁员",
                       "被解雇": "裁员", "解雇": "裁员", "被开除": "裁员", "开除": "裁员", "把我辞退了": "裁员",
                       "把我开除了": "裁员", "把我优化掉": "裁员", "下岗": "失业", "空窗期": "失业",
                       "倒闭": "关店", "生意惨淡": "生意难做", "没订单": "生意难做", "没有订单": "生意难做",
                       "经济寒冬": "寒冬", "行业寒冬": "寒冬", "寒冬期": "寒冬",
                       "丢了工作": "失业", "没了工作": "失业", "工作没了": "失业", "劝退": "裁员",
                       "逼我辞职": "裁员", "逼着辞职": "裁员", "逼人辞职": "裁员", "被迫辞职": "裁员", "变相裁员": "裁员",
                       "要求主动辞职": "裁员", "让我主动辞职": "裁员", "被要求辞职": "裁员", "要求我们主动辞职": "裁员",
                       "裁了我": "裁员", "裁了我们": "裁员",
                       "欠工资": "欠薪", "没发工资": "欠薪", "不发工资": "欠薪", "工资没发": "欠薪", "拖欠我们工资": "欠薪",
                       "工资一直没发": "欠薪", "工资也没发": "欠薪", "工资还没发": "欠薪", "工资没发过": "欠薪",
                       "店关了": "关店", "关了店": "关店", "把店关了": "关店", "关掉店": "关店", "把店关掉": "关店",
                       "生意不好做": "生意难做", "生意不好": "生意难做", "生意冷清": "生意难做",
                       "裁了": "裁员", "裁掉": "裁员", "把我裁掉": "裁员", "把我炒了": "裁员", "被炒了": "裁员", "被炒鱿鱼": "裁员", "被迫离职": "裁员", "把我优化了": "裁员", "优化掉了我": "裁员", "炒我鱿鱼": "裁员",
                       "生意越来越差": "生意难做", "没生意": "生意难做"}


def _hard_times_bridge_pairs(situation: str) -> list:
    """换算表里在用户话中出现的那几条。打分时比固定词多加一档：『工资一直没发』要靠换算过来的『欠薪』
    才排得过同样写着『工资』的旧篇目，系列才带得出来。"""
    pairs = [(cue, word) for cue, word in _CUE_SCORING_BRIDGE.items() if cue in situation]
    for pattern, label in _CUE_PATTERNS:   # 『工资三个月没发了』记作『工资没发』——规范形不是用户话里的字面，按模式认
        if label in _CUE_SCORING_BRIDGE:
            pairs += [(m.group(), _CUE_SCORING_BRIDGE[label]) for m in pattern.finditer(situation)]
    return pairs


def _hard_times_pattern_labels(situation: str) -> set:
    return {label for pattern, label in _CUE_PATTERNS if pattern.search(situation)}


def _hard_times_scoring_pairs(situation: str) -> list:
    """(用户话里的词, 文章里的词)——用户说『拖欠工资』，去查文章里写了『欠薪』的。"""
    return [(w, w) for w in _HARD_TIMES_SCORING_WORDS] + _hard_times_bridge_pairs(situation)


# 字面词表枚举不完的说法按模式找，记成规范写法：『工资三个月没发了』『工资拖了两个月没发』记作『工资没发』；
# 『没发货款 / 没发票 / 没发生』不是。现状判断照常走 _cue_is_current
# 『店…关了』『公司…关了』：『关了 / 关门了』得落在小句末尾，后面只许接时长或『以后 / 至今』——『店里关了灯』『在公司关了空调』不是关店
_CUE_CLOSED_TAIL = (r"(?:(?:[一二两三四五六七八九十百千半\d]+(?:多|几)?(?:年|个月|月|周|星期|天)了?|好几[年月天]))?"
                    r"(?=$|[，。！？；、,.!?;:…—]|以后|之后|以来|至今|到现在)")
_CUE_PATTERNS = ((re.compile(r"工资(?:[^，。]{0,6}?)没发(?![货票生现])"), "工资没发"),
                (re.compile(r"生意(?:[^，。]{0,3}?)冷清"), "生意冷清"),
                (re.compile(r"被[^，。]{1,4}炒了"), "被炒了"),            # 『被老板炒了』『被公司炒了』
                (re.compile(r"(?:老板|领导|经理|公司|单位)[^，。]{0,3}炒了我"), "把我炒了"),
                (re.compile(r"(?:欠|拖)(?:了|着|过)?(?:我|我们)?(?:的)?(?:[^，。发没不]{0,5}?)工资"), "欠工资"),   # 『老板欠我工资』
                (re.compile(r"工资(?:[^，。]{0,4}?)(?:拖着不发|迟迟不发|一直不发|迟迟没发|拖着没发|拖着不给|迟迟不给"
                            r"|就是不发|老是不发|一直不给)"), "工资没发"),                                # 『工资迟迟不发』
                (re.compile(r"生意(?:[^，。]{0,4}?)不好做"), "生意不好做"),                                  # 『生意一直不好做』
                (re.compile(r"生意(?:[^，。]{0,4}?)不好"), "生意不好"),                                      # 『生意最近不好』
                (re.compile(r"降(?:了|过)薪"), "降薪"),                                                        # 『领导给我降了薪』『被降了薪』
                (re.compile(r"工资(?:[^，。要会想可能]{0,3}?)降了(?![吗么呢没])"), "降薪"),                  # 『工资降了两成』；『工资降了吗』是问句
                (re.compile(r"店(?:[^，。要快将会想]{0,4}?)关(?:了|门了)" + _CUE_CLOSED_TAIL), "店关了"),       # 『店已经关了』『店还是关了』
                (re.compile(r"(?:公司|厂)(?:[^，。要快将会想]{0,4}?)关(?:了|门了)" + _CUE_CLOSED_TAIL), "倒闭"),  # 『公司已经关了』
                (re.compile(r"被[^，。]{1,4}优化(?:掉了?|了)"), "被优化了"),                                           # 『被公司优化了』『被厂里优化掉了』
                (re.compile(r"被[^，。]{1,4}优化掉"), "被优化掉"),
                (re.compile(r"被[^，。]{1,4}炒鱿鱼"), "被炒鱿鱼"))                                             # 『被公司炒鱿鱼了』


# 『寒冬重读』系列在启发库里的位置（path 相对于 inspiration/ 根目录）
_HARD_TIMES_SERIES_PREFIX = "inspiration_on_today_life/hard_times/"


def _hard_times_evidence(situation: str) -> bool:
    """用户话里有没有处境的说法——处境线索词表或检索换算表里的任何一个写法出现了就算。

    没有的话，系列不参加检索排序：系列开篇写着『开店 / 关店』，会靠 L 集群的泛化词『店』拿到集群分，
    把普通句（『我在小区门口开了家便利店，生意稳定，想再开一家分店』）原来排在前面的篇目挤掉。
    这里只看字面、不过现状守卫：检索只是给可读的篇目，不替当事人断定处境。
    """
    low = (situation or "").lower()
    words = _HARD_TIMES.get("cues", []) + _HARD_TIMES_SCORING_WORDS + list(_CUE_SCORING_BRIDGE)
    return any(w.lower() in low for w in words) or bool(_hard_times_pattern_labels(low))


# 财务流失限定：『存款快见底』『存款不多』『钱快花光了』『存款亏光了』——有是有一点，但正在见底，
# 不是『有结余』。先看关键词之后同小句的文字（遇标点即停，最多 12 字）；小句里没有，
# 再看紧接的下一小句是不是直接接着说钱的状态（『有点存款，快花光了』）——
# 下一小句另起了主语（『存款三万，信用卡花光了』）就不算。
# 限定词在关键词前面的也算（『花光了存款』『掏空了存款付首付』）：钱已经没了。
# 同一个词在前在后要一个结果：『赔光了存款』与『存款赔光了』都是紧张。
# 第七轮终审补的一族：钱在赔掉、缩水、被套住、越花越少、花在了别处——没有一样是能拿来试错的钱。
# 只是话题的单字不算：『存款里有首付的钱』『存款零头不算』『存款透支额度』『存款转走了一部分』
_FINANCE_TIGHT_AFTER = ("快见底", "见底", "见了底", "不多", "不多了", "快没了", "没了", "花光", "用光", "花完", "用完",
                        "所剩无几", "掏空", "告急", "只剩", "就剩", "一点点", "勉强", "快用完",
                        "亏光", "赔光", "败光", "输光", "烧光", "骗光", "很少了", "够呛",
                        "亏了", "亏掉", "赔了", "赔掉", "赔进", "折了", "折进", "缩水", "套牢", "套住", "套在", "被套",
                        "打水漂", "打了水漂", "去掉了一半", "去掉大半", "去了一半", "去了大半", "得差不多", "没剩多少", "血本无归",
                        "越来越少", "越存越少", "越花越少", "越用越少", "越取越少", "越赔越多", "越亏越多", "一年比一年少",
                        "清零", "归零", "贴进", "垫进", "垫付", "搭进", "填进", "砸手里", "取不出", "被冻结", "冻结了", "烧完",
                        "透支了", "被骗", "骗走", "被转走", "借出", "借给", "还债", "还账",
                        "付首付", "付了首付", "付个首付", "交首付", "交了首付", "凑首付", "凑了首付", "还首付",
                        "剩个零头", "剩零头",
                        # 第八轮终审：钱不够用、空了、耗尽、只够撑——与『快见底』同族
                        "不够用", "不够花", "不够生活", "不够吃饭", "不够养家", "不够糊口", "不够交", "不够还",
                        "不够治病", "不够看病", "不够付房租", "不够租房", "不太够", "不大够", "只够", "仅够", "就够", "光够",
                        "不够", "不足",
                        "撑不住", "撑不了", "撑不到", "撑不过", "空了", "清空", "耗尽", "不剩多少", "没剩下多少", "紧张")
_FINANCE_TIGHT_BEFORE = ("花光", "用光", "花完", "用完", "掏空", "赔光", "亏光", "败光", "输光",
                         "亏了", "亏掉", "赔了", "赔掉", "赔进", "折进", "套牢", "贴进", "垫进", "搭进", "填进", "透支了")
_FINANCE_TIGHT_OWN_SUBJECT = ("利息", "收益", "分红", "利率")   # 『存款利息花光了』——花光的是利息；『利率归零』说的是利率
_FINANCE_TIGHT_WINDOW = 12
# 这几个不被后面的缓和说法抵消。『就剩』只在后面是『一点 / 这么点 / 个零头』时才算强
_FINANCE_TIGHT_STRONG = ("只剩", "就剩一点", "就剩这么", "就剩这些", "就剩个零头", "告急", "勉强", "所剩无几")
# 缓和说法：『存款不多，但够用三年』。前面的『不 / 没 / 不太 / 只 / 仅 / 就 / 光』不算（『不多，不够用』『存款只够吃饭』），『够呛』不算，
# 反问也不算（『不多，怎么够花』）；『还债之后还剩不少』『用了不少，还有大半』也是缓和
_FINANCE_TIGHT_RELIEF = re.compile(r"(?<![不没只仅就光])(?<!不太)(?<!不大)够(?!呛)|还(?:剩|有)(?:不少|很多|好多|大半|多半|多数)")
_FINANCE_NO_RELIEF = re.compile(r"(怎么|哪|咋|凭什么|拿什么)$")
# 钱又回来了（『存款亏了又赚回来了』『存款被骗过，现在又攒回来了』）：与缓和说法同一待遇，只抵消弱限定词
# 『解套』要是既成事实（『还没解套』『希望早点解套』不算）；『就还』是『下个月就还』这种已经说定了的，
# 『就还剩一点』『下个月就还房贷』不算；『会还 / 能还』只是打算，一律不算
_FINANCE_RECOVERED = re.compile(
    r"(?<![不没等盼])(?<!要是)(?<!如果)(?<!一旦)(?<!什么时候)(?:攒回来了|赚回来了|挣回来了|补回来了|还回来了"
    r"|回本了|翻本了|回血了|已经回本|后来回本|终于回本|解套了|已经解套|后来解套|终于解套)"
    r"|(?:下个月|这个月|月底|下周|星期|明年|年后|过几天|过两天|很快|回头|一发工资)[^，。]{0,3}就还(?:$|[，。！？；、,.!?;:…—])")
# 下一小句说的是别的钱：信用卡、贷款、利息，还有股票 / 基金 / 门店的亏损（『存款有二十万，股票亏了一半』）
_FINANCE_OTHER_SUBJECT = ("信用卡", "房贷", "车贷", "工资", "奖金", "花呗", "网贷", "外债", "借款", "利息", "理财",
                         "股票", "A股", "基金", "期货", "证券", "股市", "币", "门店", "店", "公司", "生意", "投资", "黄金")
_FINANCE_QUESTION_AFTER = re.compile(r"^(了吗|了没|了没有|了么|了嘛|吗|嘛|么)")   # 『存款花光了吗』『存款亏了吗』是问句，不是陈述
_FINANCE_QUESTION_END = re.compile(r"(吗|[?？])$")                               # 『存款赔了不少吗』整句是问


def _negated_at(text: str, pos: int) -> bool:
    # 紧挨着的『没 / 不 / 未』，中间隔『有 / 被』（一个或两个）也算：『存款没花完』『存款没有缩水』『存款没有被冻结』
    return re.search(r"[没不未](?:被|有){0,2}$", text[:pos]) is not None


def _tight_hits(clause_text: str) -> list:
    """clause_text 里『正在见底』的说法。被否定的（没花完）、近失的（差点花光）、问句里的（花光了吗）都不算。"""
    hits = []
    for t in _FINANCE_TIGHT_AFTER:
        for m in re.finditer(re.escape(t), clause_text):
            if (_negated_at(clause_text, m.start())
                    or _CUE_NEAR_MISS.search(clause_text[max(0, m.start() - 6): m.start()])
                    or _FINANCE_QUESTION_AFTER.match(clause_text[m.end():])
                    or _FINANCE_QUESTION_END.search(clause_text)
                    or (t.startswith("不") and m.start() > 0 and clause_text[m.start() - 1] == t[1])   # 『够不够』
                    # 裸『不够 / 不足』只在小句末尾才算钱不够：『存款不够稳定』『不够房租』（另起主语）说的不是存款见底
                    or (t in ("不够", "不足") and clause_text[m.end():] != "")):
                continue
            hits.append(t)
    if clause_text.endswith("很少"):        # 『存款很少』；『存款很少动』说的是没怎么动用
        hits.append("很少")
    return hits


def _has_relief(span: str) -> bool:
    for m in _FINANCE_TIGHT_RELIEF.finditer(span):
        if not _FINANCE_NO_RELIEF.search(span[:m.start()]):
            return True
    return False


def _finance_is_tight(text: str, idx: int, kw: str) -> bool:
    """存款 / 结余 / 攒 前后，是不是钱正在见底的说法。"""
    after = idx + len(kw)
    own_clause = _clause_suffix(text, after, _FINANCE_TIGHT_WINDOW)
    # 限定词在前面：『花光了存款』
    before = _clause_prefix(text, idx, 6)
    for t in _FINANCE_TIGHT_BEFORE:
        p = before.find(t)
        if p >= 0 and not _negated_at(before, p) and not _CUE_NEAR_MISS.search(before[max(0, p - 6): p]):
            return True
    # 限定词在后面，同一小句里；限定词之前另起了主语（『存款利息花光了』——花光的是利息）的不算
    hits = [t for t in _tight_hits(own_clause)
            if not any(s in own_clause[:own_clause.find(t)] for s in _FINANCE_TIGHT_OWN_SUBJECT)]
    nxt = after + len(own_clause)
    while nxt < len(text) and _CLAUSE_BREAK_RE.fullmatch(text[nxt]):
        nxt += 1
    if not hits:
        next_clause = _clause_suffix(text, nxt, 12)
        # 『A股亏了一半』『我买的基金赔了一半』『我在股票上亏了』——主语落在前 6 个字里就算别的钱
        if next_clause and not any(s in next_clause[:6] for s in _FINANCE_OTHER_SUBJECT):
            hits = _tight_hits(next_clause)
    if not hits:
        return False
    if any(t in hits for t in _FINANCE_TIGHT_STRONG):
        return True
    # 缓和说法可以在同小句里，也可以在紧接的下一小句：『存款不多但够用三年』『存款不多，但利息够生活』
    return not (_has_relief(text[after: nxt + 12]) or _FINANCE_RECOVERED.search(text[after: nxt + 12]))


# Industry keyword -> cluster mapping
_INDUSTRY_KEYWORDS = {
    # A
    "集成电路": "A-先进制造与硬科技", "半导体": "A-先进制造与硬科技", "芯片": "A-先进制造与硬科技",
    "工业母机": "A-先进制造与硬科技", "数控": "A-先进制造与硬科技", "cnc": "A-先进制造与硬科技",
    "高端装备": "A-先进制造与硬科技", "新材料": "A-先进制造与硬科技", "基础软件": "A-先进制造与硬科技",
    "生物制造": "A-先进制造与硬科技", "嵌入式": "A-先进制造与硬科技", "硬件": "A-先进制造与硬科技",
    "光模块": "A-先进制造与硬科技", "光通信": "A-先进制造与硬科技", "光器件": "A-先进制造与硬科技",
    "硅光": "A-先进制造与硬科技", "先进封装": "A-先进制造与硬科技", "光子": "A-先进制造与硬科技",
    "cpo": "A-先进制造与硬科技", "eml": "A-先进制造与硬科技",
    "hbm": "A-先进制造与硬科技", "mlcc": "A-先进制造与硬科技",
    # B
    "人工智能": "B-数字与智能产业", "ai": "B-数字与智能产业", "算力": "B-数字与智能产业",
    "软件开发": "B-数字与智能产业", "编程": "B-数字与智能产业", "程序员": "B-数字与智能产业",
    "数据": "B-数字与智能产业", "工业互联网": "B-数字与智能产业", "平台": "B-数字与智能产业",
    "前端": "B-数字与智能产业", "后端": "B-数字与智能产业", "java": "B-数字与智能产业",
    "python": "B-数字与智能产业", "互联网": "B-数字与智能产业",
    # C
    "光伏": "C-绿色能源全链", "风电": "C-绿色能源全链", "水电": "C-绿色能源全链",
    "核电": "C-绿色能源全链", "储能": "C-绿色能源全链", "电网": "C-绿色能源全链",
    # D5: 裸'碳'已删（会误命中'碳水'）；改用下列复合键覆盖真实场景
    "碳排放": "C-绿色能源全链", "碳中和": "C-绿色能源全链", "碳达峰": "C-绿色能源全链",
    "碳市场": "C-绿色能源全链", "碳交易": "C-绿色能源全链", "碳资产": "C-绿色能源全链",
    "低碳": "C-绿色能源全链",
    "氢能": "C-绿色能源全链", "新能源": "C-绿色能源全链",
    "电力": "C-绿色能源全链", "电气": "C-绿色能源全链", "电工": "C-绿色能源全链",
    "电池": "C-绿色能源全链", "动力电池": "C-绿色能源全链", "锂电": "C-绿色能源全链",
    "充电桩": "C-绿色能源全链", "换电": "C-绿色能源全链",
    # D
    "农业": "D-农业与乡村振兴", "种植": "D-农业与乡村振兴", "养殖": "D-农业与乡村振兴",
    "种业": "D-农业与乡村振兴", "农机": "D-农业与乡村振兴", "农技": "D-农业与乡村振兴",
    "农产品": "D-农业与乡村振兴", "农村": "D-农业与乡村振兴",
    # E
    "养老": "E-民生服务", "银发": "E-民生服务", "托育": "E-民生服务", "育婴": "E-民生服务",
    "医疗": "E-民生服务", "健康": "E-民生服务", "护理": "E-民生服务", "护士": "E-民生服务",
    "创新药": "E-民生服务", "家政": "E-民生服务", "医药": "E-民生服务",
    "医生": "E-民生服务", "大夫": "E-民生服务",
    # F
    "网文": "F-文化创意与出海", "游戏": "F-文化创意与出海", "影视": "F-文化创意与出海",
    "短剧": "F-文化创意与出海", "动漫": "F-文化创意与出海", "文化": "F-文化创意与出海",
    "内容创作": "F-文化创意与出海", "出海": "F-文化创意与出海",
    # G
    "交通": "G-基建物流房地产", "物流": "G-基建物流房地产", "快递": "G-基建物流房地产",
    "建筑": "G-基建物流房地产", "房地产": "G-基建物流房地产", "物业": "G-基建物流房地产",
    "低空": "G-基建物流房地产", "无人机": "G-基建物流房地产", "外卖": "G-基建物流房地产",
    "骑手": "G-基建物流房地产", "配送": "G-基建物流房地产",
    # H
    "机器人": "H-新兴未来产业", "具身智能": "H-新兴未来产业", "商业航天": "H-新兴未来产业",
    "量子": "H-新兴未来产业", "聚变": "H-新兴未来产业", "6g": "H-新兴未来产业",
    # I
    "煤矿": "I-传统矿业与资源开采", "矿业": "I-传统矿业与资源开采", "矿工": "I-传统矿业与资源开采",
    "油气": "I-传统矿业与资源开采", "金属矿": "I-传统矿业与资源开采",
    # J
    "纺织": "J-传统轻纺与日用制造", "服装": "J-传统轻纺与日用制造", "食品饮料": "J-传统轻纺与日用制造",
    "家具": "J-传统轻纺与日用制造", "玩具": "J-传统轻纺与日用制造", "鞋帽": "J-传统轻纺与日用制造",
    # K
    "钢铁": "K-传统重化工与建材", "水泥": "K-传统重化工与建材", "化工": "K-传统重化工与建材",
    "玻璃": "K-传统重化工与建材", "陶瓷": "K-传统重化工与建材", "有色冶炼": "K-传统重化工与建材",
    # L
    "零售": "L-商贸零售与餐饮住宿", "超市": "L-商贸零售与餐饮住宿", "便利店": "L-商贸零售与餐饮住宿",
    "电商": "L-商贸零售与餐饮住宿", "餐饮": "L-商贸零售与餐饮住宿", "酒店": "L-商贸零售与餐饮住宿",
    "民宿": "L-商贸零售与餐饮住宿", "旅游": "L-商贸零售与餐饮住宿", "百货": "L-商贸零售与餐饮住宿",
    # M
    "银行": "M-金融与商务服务", "保险": "M-金融与商务服务", "证券": "M-金融与商务服务",
    "法律": "M-金融与商务服务", "会计": "M-金融与商务服务", "咨询": "M-金融与商务服务",
    "广告": "M-金融与商务服务", "财务": "M-金融与商务服务",
    # N
    "教育": "N-教育与培训", "教培": "N-教育与培训", "培训": "N-教育与培训",
    "老师": "N-教育与培训", "教师": "N-教育与培训", "教学": "N-教育与培训",
    # O
    "美容": "O-居民生活服务", "美发": "O-居民生活服务", "理发": "O-居民生活服务",
    "修理": "O-居民生活服务", "宠物": "O-居民生活服务", "健身": "O-居民生活服务",
    "婚庆": "O-居民生活服务", "汽修": "O-居民生活服务", "维修": "O-居民生活服务",
    # P
    "环卫": "P-公用事业与市政服务", "供水": "P-公用事业与市政服务", "燃气": "P-公用事业与市政服务",
    "市政": "P-公用事业与市政服务", "环保": "P-公用事业与市政服务", "公交": "P-公用事业与市政服务",
}

# Region keyword mapping
_REGION_KEYWORDS = {
    "①三大动力源": [
        "北京", "上海", "深圳", "广州", "杭州", "苏州", "天津", "南京", "无锡", "宁波",
        "东莞", "佛山", "珠海", "中山", "大湾区", "长三角", "京津冀", "珠三角",
        "宝安", "南山", "福田", "浦东", "海淀", "朝阳",
    ],
    "②新兴增长极": [
        "成都", "重庆", "武汉", "长沙", "合肥", "西安", "郑州", "南昌",
        "成渝", "长江中游", "中部",
    ],
    "③战略腹地与西部": [
        "新疆", "西藏", "青海", "甘肃", "宁夏", "内蒙古", "南宁", "兰州", "乌鲁木齐",
        "西部", "西北", "西南", "昆明", "贵阳", "云南", "贵州", "广西",
    ],
    "④东北老工业基地": [
        "黑龙江", "吉林", "辽宁", "哈尔滨", "长春", "沈阳", "大连", "东北",
    ],
    "⑤县域与乡村": [
        "县", "乡镇", "村", "农村", "老家", "返乡", "回乡", "县城",
    ],
}


def triage(situation_text: str) -> dict:
    """Main routing function: analyze user text and return triage result."""
    text_lower = situation_text.lower()

    # Step 1: Crisis check (highest priority)
    crisis_signals = _METHODOLOGY.get("crisis_signals", {})
    crisis_kw = crisis_signals.get("危机", [])
    exhaustion_kw = crisis_signals.get("耗竭", [])

    crisis_hit = _crisis_hit(situation_text, crisis_kw)
    exhaustion_hit = _exhaustion_hit(situation_text, exhaustion_kw)

    if crisis_hit:
        return {
            "special_handling": "crisis",
            "message": (
                "检测到情绪危机信号。此时不做任何职业判断。\n"
                "如果你正在经历困难，请拨打24小时心理援助热线：400-161-9995 或北京心理危机研究与干预中心：010-82951332。\n"
                "你不是一个人。状态不对时做的决策不可靠，先照顾好自己。"
            ),
            "route_to": [],
        }

    # Step 2: Intent identification
    intent_keywords = _METHODOLOGY.get("intent_keywords", {})
    detected_intents = []
    for intent, keywords in intent_keywords.items():
        # D4: kw.lower() 使大写 ASCII 关键词（如 YAML 中的'AI会不会'）匹配小写输入；
        # 对纯中文 kw 无副作用（.lower() 对 CJK 是 no-op）
        hits = [kw for kw in keywords if kw.lower() in text_lower]
        if hits:
            detected_intents.append({"intent": intent, "matched_keywords": hits})

    # 处境线索：裁员 / 失业 / 降薪 / 关店…——记进 extracted_info.hard_times_cues，analyze 据此注入寒冬打法；
    # 对路由的作用只有一个：下面『既无意图又无行业』时不再空转。已有路由的句子不受影响
    hard_cues = _hard_times_cues(situation_text)

    # 路由优先级：困境/耗竭先置 problem-diagnosis（情绪/处境优先），
    # 其余意图按 intent_keywords 出现序去重追加；无显式优先级表（行序即意图）。
    # Determine routing priority
    route_to = []
    has_exhaustion = bool(exhaustion_hit)
    has_confusion = any(i["intent"] == "困境迷茫" for i in detected_intents)

    if has_exhaustion or has_confusion:
        route_to.append("problem-diagnosis")

    # Add other intents (deduplicated)
    for item in detected_intents:
        skill_map = {
            "困境迷茫": "problem-diagnosis",
            "行业判断": "industry-scan",
            "创业意向": "startup-feasibility",
            "成长需求": "growth-planner",
            "协作需求": "collaboration-match",
            "趋势前瞻": "opportunity-radar",
        }
        skill = skill_map.get(item["intent"])
        if skill and skill not in route_to:
            route_to.append(skill)

    # If no intent detected, check if we at least have an industry → default to industry-scan
    if not route_to:
        # Pre-scan for industry to decide if we can still help
        # D5: 用 _kw_in_text 做 ASCII 边界匹配（text_lower 已在作用域）
        has_industry = any(_kw_in_text(kw, text_lower) for kw in _INDUSTRY_KEYWORDS)
        if has_industry:
            route_to.append("industry-scan")
        elif hard_cues:
            # 既无意图又无行业，但话里带着裁员 / 失业 / 降薪 / 关店这类处境 →
            # 不空转去追问行业岗位，按困境诊断接住（v1.8.1 及之前这里直接 need_more_info）
            detected_intents.append({"intent": "困境迷茫", "matched_keywords": hard_cues})
            route_to.append("problem-diagnosis")
        else:
            return {
                "special_handling": "need_more_info",
                "message": (
                    "我想更好地帮你。你能告诉我：\n"
                    "1. 你目前在做什么行业/岗位？\n"
                    "2. 你在哪个城市？\n"
                    "3. 你最想了解什么——行业前景？创业？学习成长？还是遇到了什么困难？"
                ),
                "route_to": [],
            }

    # Step 3: Extract structured info
    extracted = {
        "industry": None,
        "cluster": None,
        "region": None,
        "region_name": None,
        "age": None,
        "finances": None,
        "family": None,
        "emotional_state": "正常",
        # 处境线索（新增键，纯增量）：analyze 据此注入寒冬打法卡片
        "hard_times_cues": hard_cues,
    }

    # Industry — D2: 前置短表先于通用扫描；D5: ASCII 边界守卫
    _cluster_matched = False
    for compound_kw, priority_cluster in _CLUSTER_COMPOUND_PRIORITY:
        if compound_kw in situation_text:  # 中文复合词：直接子串匹配
            extracted["industry"] = compound_kw
            extracted["cluster"] = priority_cluster
            _cluster_matched = True
            break
    if not _cluster_matched:
        for kw, cluster in _INDUSTRY_KEYWORDS.items():
            if _kw_in_text(kw, text_lower):  # D5: ASCII 边界守卫
                extracted["industry"] = kw
                extracted["cluster"] = cluster
                break

    # Region
    for region, keywords in _REGION_KEYWORDS.items():
        for kw in keywords:
            if kw in situation_text:
                extracted["region"] = region
                extracted["region_name"] = region[1:] if region[:1] in "①②③④⑤" else region
                break
        if extracted["region"]:
            break

    # Age — D3: finditer 遍历所有岁数，取首个落在 14-80 区间者；跳过越界值（如孩子12岁）
    # 亲属称谓紧邻岁数之前 → 说的是家人不是本人（『我爸65岁，我30岁』取 30）
    for age_match in re.finditer(r'(?<!\d)(\d{1,3})\s*岁', situation_text):
        age_val = int(age_match.group(1))
        # 『30岁的我』是自称——称呼语（老公，…）之后的岁数仍是本人的
        is_self = situation_text[age_match.end(): age_match.end() + 2] == "的我"
        if 14 <= age_val <= 80 and (is_self or not _is_kinship_age(situation_text, age_match.start())):
            extracted["age"] = age_val
            break

    # Finances — D1: 否定守卫（没/无/不/未/还没 紧邻前 1-2 字）
    # 防『没存款』→有结余、『没有存款』→有结余 等捏造优势
    finance_kw = {"月光": "月光", "负债": "负债", "结余": "有结余", "存款": "有结余",
                  "房贷": "有房贷", "攒": "有结余"}
    for kw, status in finance_kw.items():
        idx = situation_text.find(kw)
        if idx == -1 or _has_negation_prefix(situation_text, idx):
            continue
        # 『攒不下钱』『攒不到』——『攒』的否定在动词之后，同样不是有结余
        if kw == "攒" and situation_text[idx + 1: idx + 2] in ("不", "没", "无", "未"):
            continue
        # 后置限定：有是有一点，但正在见底——『存款快见底』不是『有结余』，更不是『经济缓冲』这种优势
        if kw in ("存款", "结余", "攒") and _finance_is_tight(situation_text, idx, kw):
            extracted["finances"] = "紧张"
            break
        extracted["finances"] = status
        break

    # Family — D1: 否定守卫 + 意愿守卫
    # 防『没结婚』→已婚、『没孩子』→有孩子 等捏造相反状态；
    # 也防『想找对象』『想结婚』『要孩子』『生孩子』——"想要而还没有"不是已有
    family_kw = {"妻子": "有伴侣", "老公": "有伴侣", "对象": "有伴侣",
                 "孩子": "有孩子", "父母": "有父母", "单身": "单身", "结婚": "已婚",
                 "相亲": "单身"}
    for kw, status in family_kw.items():
        idx = situation_text.find(kw)
        if idx == -1 or _has_negation_prefix(situation_text, idx):
            continue
        before = _clause_prefix(situation_text, idx, 4)  # 同小句向前 4 字——隔了标点就不算
        wanting = {
            "对象": _wants_partner(before) or "相亲" in before,  # 相亲对象不是已有伴侣
            "结婚": "想" in before,
            "孩子": _wants_child(before),
        }.get(kw, False)
        if wanting:
            continue
        extracted["family"] = status
        break

    # Emotional state
    if exhaustion_hit:
        extracted["emotional_state"] = "耗竭"
    # E4: 补显式变体——"压力很大/太大/好大/山大"不含子串"压力大"故需单列；
    # 勿用裸"压力"（会误伤"没压力/压力不大/想减压"）；勿纳入裸单字
    elif any(kw in situation_text for kw in [
        "焦虑", "压力大", "压力很大", "压力太大", "压力好大", "压力山大",
        "迷茫", "焦急", "怕来不及",
    ]):
        extracted["emotional_state"] = "焦虑/迷茫"
    # G1: 激活自责检测——明确自责短语（优先级排在 crisis/exhaustion 之后）
    # 收紧为明确形，勿用裸"后悔/早知道"（易误标）；仅注入语气，不改路由
    elif any(kw in situation_text for kw in ["都怪我", "怪我自己", "是我没用", "是我不好", "我太没用"]):
        extracted["emotional_state"] = "自责"

    # Step 4: Build result
    result = {
        "detected_intents": detected_intents,
        "route_to": route_to,
        "extracted_info": extracted,
    }

    if has_exhaustion:
        result["special_handling"] = "exhaustion"
        result["special_note"] = (
            "检测到明显的疲惫/耗竭信号。重要提醒：在疲惫状态下做重大决策容易后悔。"
            "建议先给自己2-4周「只恢复不决策」的时间——先照顾好自己，再处理职业问题。"
        )

    return result


def get_industry_signal(cluster: str) -> dict:
    """Get industry signal data for a cluster."""
    if not cluster or cluster not in _INDUSTRY:
        return {}
    data = _INDUSTRY[cluster]
    return {
        "cluster": cluster,
        "signal": data.get("signal", "未知"),
        "certainty": data.get("certainty", 0),
        "methodology": data.get("methodology", ""),
        "growth_roles": data.get("growth_roles", []),
        "shrink_roles": data.get("shrink_roles", []),
        "transition_from": data.get("transition_from", []),
        "notes": data.get("notes", ""),
    }


# ── 集群认知框架 ──
_FRAMEWORKS_DIR = Path(__file__).resolve().parent.parent / "methodology" / "cluster_frameworks"


def get_cluster_framework(cluster: str) -> str:
    """Get the cognitive framework text for a cluster.

    Returns the full markdown content of the framework file, or empty string if not found.
    These frameworks connect methodology (伟人思想) to specific industry clusters,
    giving workers a "how to think about your industry" cognitive layer.
    """
    if not cluster:
        return ""
    framework_path = _FRAMEWORKS_DIR / f"{cluster}.md"
    if not framework_path.exists():
        return ""
    return framework_path.read_text(encoding="utf-8")


# ── 马克思主义工具与启发 ──
_MARXISM_INSPIRATION_DIR = Path(__file__).resolve().parent.parent / "methodology" / "marxism" / "inspiration"


def get_marxism_tools_for_cluster(cluster: str) -> list:
    """Get the most relevant marxism thinking tools for a cluster.

    Returns a list of tool dicts with principle, one_liner, quote_source.
    """
    if not cluster:
        return []
    cluster_match = _MARXISM_TOOLS.get("cluster_match", {})
    tool_keys = cluster_match.get(cluster, [])
    all_tools = _MARXISM_TOOLS.get("tools", {})
    result = []
    for key in tool_keys:
        tool = all_tools.get(key, {})
        if tool:
            result.append({
                "name": key,
                "principle": tool.get("principle", ""),
                "one_liner": tool.get("one_liner", ""),
                "use_when": tool.get("use_when", ""),
                "quote_source": tool.get("quote_source", ""),
            })
    return result


def get_marxism_inspiration(situation: str, cluster: str = None, limit: int = 2) -> list:
    """Find the most relevant marxism inspiration files for a given situation.

    Scans the marxism inspiration directory, matches files by keyword relevance
    to the user's situation and cluster.
    Returns a list of {title, excerpt} dicts.
    """
    if not _MARXISM_INSPIRATION_DIR.exists():
        return []

    # Keywords derived from the situation text
    situation_lower = situation.lower() if situation else ""

    # Cluster-specific keyword boost
    cluster_keywords = {
        "A-先进制造与硬科技": ["工厂", "产线", "制造", "设备", "嵌入式", "技能"],
        "B-数字与智能产业": ["程序员", "代码", "AI", "互联网", "算法"],
        "C-绿色能源全链": ["光伏", "风电", "电站", "运维", "电工"],
        "D-农业与乡村振兴": ["农村", "返乡", "种植", "农业", "县城"],
        "E-民生服务": ["养老", "护理", "服务", "人"],
        "F-文化创意与出海": ["内容", "创作", "出海", "短剧"],
        "G-基建物流房地产": ["外卖", "骑手", "快递", "物流", "建筑"],
        "H-新兴未来产业": ["机器人", "无人机", "AI", "新兴"],
        "I-传统矿业与资源开采": ["矿", "矿工"],
        "J-传统轻纺与日用制造": ["纺织", "服装", "工厂"],
        "K-传统重化工与建材": ["钢铁", "水泥", "化工"],
        "L-商贸零售与餐饮住宿": ["店", "零售", "餐饮", "电商"],
        "M-金融与商务服务": ["银行", "金融", "工资", "保险"],
        "N-教育与培训": ["教师", "教育", "学习", "培训"],
        "O-居民生活服务": ["美容", "维修", "宠物", "汽修"],
        "P-公用事业与市政服务": ["环卫", "公交", "司机"],
    }

    scored_files = []
    for f in _MARXISM_INSPIRATION_DIR.rglob("*.md"):
        if f.name in ("README.md", "index.md"):
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        # Score by keyword matches in title + first 800 chars
        title = f.stem
        excerpt_zone = (title + " " + text[:800]).lower()
        score = 0

        # Situation keyword match — use meaningful 2+ char substrings
        situation_keywords = ["嵌入式", "开发", "深圳", "累", "工资", "前景", "行业",
                              "机器人", "养老", "护理", "外卖", "骑手", "快递", "矿工",
                              "纺织", "钢铁", "水泥", "化工", "程序员", "教师", "教育",
                              "焦虑", "迷茫", "转行", "创业", "开店", "副业", "考证",
                              "学习", "合作", "合伙", "未来", "趋势", "被替代", "AI",
                              "光伏", "风电", "农业", "返乡", "县城", "银行", "餐饮",
                              "汽修", "美容", "宠物", "环卫", "公交", "司机"]
        for word, written in [(w, w) for w in situation_keywords] + _hard_times_scoring_pairs(situation):
            if word in situation_lower and written in excerpt_zone:
                score += 2
        for word, written in _hard_times_bridge_pairs(situation):   # 用户话里的处境说法换算过来的：再加一档
            if word in situation_lower and written in excerpt_zone:
                score += 2

        # Cluster keyword boost
        if cluster and cluster in cluster_keywords:
            for kw in cluster_keywords[cluster]:
                if kw in excerpt_zone:
                    score += 5

        # Emotional state keywords
        for kw in ["累", "穷", "焦虑", "迷茫", "不想干", "压力", "加班", "被替代"]:
            if kw in situation_lower and kw in excerpt_zone:
                score += 3

        if score > 0:
            # Extract first meaningful paragraph as excerpt
            lines = text.split("\n")
            excerpt_lines = []
            for line in lines:
                stripped = line.strip()
                if stripped and not stripped.startswith("#") and not stripped.startswith(">") and not stripped.startswith("日期") and not stripped.startswith("原文对应") and not stripped.startswith("说明："):
                    excerpt_lines.append(stripped)
                    if len(excerpt_lines) >= 2:
                        break
            excerpt = " ".join(excerpt_lines)[:300]
            scored_files.append((score, title, excerpt, str(f.relative_to(_MARXISM_INSPIRATION_DIR))))

    scored_files.sort(key=lambda x: x[0], reverse=True)
    return [
        {"title": title, "excerpt": excerpt, "path": path}
        for _, title, excerpt, path in scored_files[:limit]
    ]


# ── 邓小平理论工具与启发 ──
_DENG_INSPIRATION_DIR = Path(__file__).resolve().parent.parent / "methodology" / "deng_xiaoping_theory" / "inspiration"


def get_deng_tools_for_cluster(cluster: str) -> list:
    """Get the most relevant deng xiaoping theory tools for a cluster."""
    if not cluster:
        return []
    cluster_match = _DENG_TOOLS.get("cluster_match", {})
    tool_keys = cluster_match.get(cluster, [])
    all_tools = _DENG_TOOLS.get("tools", {})
    result = []
    for key in tool_keys:
        tool = all_tools.get(key, {})
        if tool:
            result.append({
                "name": key,
                "principle": tool.get("principle", ""),
                "one_liner": tool.get("one_liner", ""),
                "use_when": tool.get("use_when", ""),
                "quote_source": tool.get("quote_source", ""),
            })
    return result


def get_deng_inspiration(situation: str, cluster: str = None, limit: int = 2) -> list:
    """Find the most relevant deng xiaoping theory inspiration files."""
    if not _DENG_INSPIRATION_DIR.exists():
        return []

    situation_lower = situation.lower() if situation else ""

    # G2: cluster 关键词加权（与 marxism/mao/xi 三系一致，命中 cluster_keywords 时 +5）
    cluster_keywords = {
        "A-先进制造与硬科技": ["工厂", "产线", "制造", "设备", "嵌入式", "技能"],
        "B-数字与智能产业": ["程序员", "代码", "AI", "互联网", "算法"],
        "C-绿色能源全链": ["光伏", "风电", "电站", "运维", "电工"],
        "D-农业与乡村振兴": ["农村", "返乡", "种植", "农业", "县城"],
        "E-民生服务": ["养老", "护理", "服务", "人"],
        "F-文化创意与出海": ["内容", "创作", "出海", "短剧"],
        "G-基建物流房地产": ["外卖", "骑手", "快递", "物流", "建筑"],
        "H-新兴未来产业": ["机器人", "无人机", "AI", "新兴"],
        "I-传统矿业与资源开采": ["矿", "矿工"],
        "J-传统轻纺与日用制造": ["纺织", "服装", "工厂"],
        "K-传统重化工与建材": ["钢铁", "水泥", "化工"],
        "L-商贸零售与餐饮住宿": ["店", "零售", "餐饮", "电商"],
        "M-金融与商务服务": ["银行", "金融", "工资", "保险"],
        "N-教育与培训": ["教师", "教育", "学习", "培训"],
        "O-居民生活服务": ["美容", "维修", "宠物", "汽修"],
        "P-公用事业与市政服务": ["环卫", "公交", "司机"],
    }

    scored_files = []
    for f in _DENG_INSPIRATION_DIR.rglob("*.md"):
        if f.name in ("README.md", "index.md"):
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        title = f.stem
        excerpt_zone = (title + " " + text[:800]).lower()
        score = 0

        situation_keywords = ["嵌入式", "开发", "深圳", "累", "工资", "前景", "行业",
                              "机器人", "养老", "护理", "外卖", "骑手", "快递", "矿工",
                              "纺织", "钢铁", "水泥", "化工", "程序员", "教师", "教育",
                              "焦虑", "迷茫", "转行", "创业", "开店", "副业", "考证",
                              "学习", "合作", "合伙", "未来", "趋势", "被替代", "AI",
                              "纠结", "犹豫", "不知道", "怎么选", "准备"]
        for word, written in [(w, w) for w in situation_keywords] + _hard_times_scoring_pairs(situation):
            if word in situation_lower and written in excerpt_zone:
                score += 2
        for word, written in _hard_times_bridge_pairs(situation):   # 用户话里的处境说法换算过来的：再加一档
            if word in situation_lower and written in excerpt_zone:
                score += 2

        # G2: cluster 关键词加权 +5（与其它三系一致）
        if cluster and cluster in cluster_keywords:
            for kw in cluster_keywords[cluster]:
                if kw in excerpt_zone:
                    score += 5

        emotional_kw = ["累", "穷", "焦虑", "迷茫", "不想干", "压力", "加班", "被替代",
                        "纠结", "犹豫", "害怕", "不敢"]
        for kw in emotional_kw:
            if kw in situation_lower and kw in excerpt_zone:
                score += 3

        if score > 0:
            lines = text.split("\n")
            excerpt_lines = []
            for line in lines:
                stripped = line.strip()
                if stripped and not stripped.startswith("#") and not stripped.startswith(">") and not stripped.startswith("日期") and not stripped.startswith("原文对应") and not stripped.startswith("说明："):
                    excerpt_lines.append(stripped)
                    if len(excerpt_lines) >= 2:
                        break
            excerpt = " ".join(excerpt_lines)[:300]
            scored_files.append((score, title, excerpt, str(f.relative_to(_DENG_INSPIRATION_DIR))))

    scored_files.sort(key=lambda x: x[0], reverse=True)
    return [
        {"title": title, "excerpt": excerpt, "path": path}
        for _, title, excerpt, path in scored_files[:limit]
    ]


# ── 毛泽东 / 习近平启发库（带缓存的实时检索）──
# 毛泽东启发库有 1500+ 篇，逐请求读盘代价高，因此用模块级缓存：
# 每个目录只在首次检索时读盘一次，之后在内存中按情境打分。
_MAO_INSPIRATION_DIR = Path(__file__).resolve().parent.parent / "methodology" / "mao_zedong_thought" / "inspiration"
_XI_INSPIRATION_DIR = Path(__file__).resolve().parent.parent / "methodology" / "xi_jinping_thought" / "inspiration"

_INSPIRATION_CACHE = {}


def _load_inspiration_dir(base_dir):
    """懒加载并缓存某启发库目录下所有文件的 (title, zone, excerpt, relpath)。

    zone = 小写的「标题 + 正文前 800 字」，用于关键词打分；
    excerpt = 前两段有意义的正文，用于展示。
    """
    key = str(base_dir)
    if key in _INSPIRATION_CACHE:
        return _INSPIRATION_CACHE[key]
    entries = []
    if base_dir.exists():
        for f in base_dir.rglob("*.md"):
            if f.name in ("README.md", "index.md"):
                continue
            try:
                text = f.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            title = f.stem
            zone = (title + " " + text[:800]).lower()
            excerpt_lines = []
            for line in text.split("\n"):
                stripped = line.strip()
                if stripped and not stripped.startswith("#") and not stripped.startswith(">") and not stripped.startswith("日期") and not stripped.startswith("原文对应") and not stripped.startswith("说明："):
                    excerpt_lines.append(stripped)
                    if len(excerpt_lines) >= 2:
                        break
            excerpt = " ".join(excerpt_lines)[:300]
            entries.append((title, zone, excerpt, str(f.relative_to(base_dir))))
    _INSPIRATION_CACHE[key] = entries
    return entries


def _score_cached_inspiration(base_dir, situation, cluster, limit):
    """从缓存的启发库条目里，按情境/集群/情绪关键词选出最相关的几篇。

    打分口径与 get_marxism_inspiration 一致（含集群关键词加权）。
    """
    situation_lower = situation.lower() if situation else ""
    series_eligible = _hard_times_evidence(situation)   # 『寒冬重读』系列只对带了处境说法的句子参加排序
    cluster_keywords = {
        "A-先进制造与硬科技": ["工厂", "产线", "制造", "设备", "嵌入式", "技能"],
        "B-数字与智能产业": ["程序员", "代码", "AI", "互联网", "算法"],
        "C-绿色能源全链": ["光伏", "风电", "电站", "运维", "电工"],
        "D-农业与乡村振兴": ["农村", "返乡", "种植", "农业", "县城"],
        "E-民生服务": ["养老", "护理", "服务", "人"],
        "F-文化创意与出海": ["内容", "创作", "出海", "短剧"],
        "G-基建物流房地产": ["外卖", "骑手", "快递", "物流", "建筑"],
        "H-新兴未来产业": ["机器人", "无人机", "AI", "新兴"],
        "I-传统矿业与资源开采": ["矿", "矿工"],
        "J-传统轻纺与日用制造": ["纺织", "服装", "工厂"],
        "K-传统重化工与建材": ["钢铁", "水泥", "化工"],
        "L-商贸零售与餐饮住宿": ["店", "零售", "餐饮", "电商"],
        "M-金融与商务服务": ["银行", "金融", "工资", "保险"],
        "N-教育与培训": ["教师", "教育", "学习", "培训"],
        "O-居民生活服务": ["美容", "维修", "宠物", "汽修"],
        "P-公用事业与市政服务": ["环卫", "公交", "司机"],
    }
    situation_keywords = ["嵌入式", "开发", "深圳", "累", "工资", "前景", "行业",
                          "机器人", "养老", "护理", "外卖", "骑手", "快递", "矿工",
                          "纺织", "钢铁", "水泥", "化工", "程序员", "教师", "教育",
                          "焦虑", "迷茫", "转行", "创业", "开店", "副业", "考证",
                          "学习", "合作", "合伙", "未来", "趋势", "被替代", "AI",
                          "光伏", "风电", "农业", "返乡", "县城", "银行", "餐饮",
                          "汽修", "美容", "宠物", "环卫", "公交", "司机"]
    emotional_kw = ["累", "穷", "焦虑", "迷茫", "不想干", "压力", "加班", "被替代"]

    scored = []
    for title, zone, excerpt, relpath in _load_inspiration_dir(base_dir):
        if not series_eligible and relpath.startswith(_HARD_TIMES_SERIES_PREFIX):
            continue   # 普通句：结果与加入系列之前一致
        score = 0
        for word, written in [(w, w) for w in situation_keywords] + _hard_times_scoring_pairs(situation):
            if word in situation_lower and written in zone:
                score += 2
        for word, written in _hard_times_bridge_pairs(situation):   # 用户话里的处境说法换算过来的：再加一档
            if word in situation_lower and written in zone:
                score += 2
        if cluster and cluster in cluster_keywords:
            for kw in cluster_keywords[cluster]:
                if kw in zone:
                    score += 5
        for kw in emotional_kw:
            if kw in situation_lower and kw in zone:
                score += 3
        if score > 0:
            scored.append((score, title, excerpt, relpath))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [{"title": t, "excerpt": e, "path": p} for _, t, e, p in scored[:limit]]


def get_mao_inspiration(situation: str, cluster: str = None, limit: int = 2) -> list:
    """Find the most relevant Mao Zedong thought inspiration files (cached)."""
    return _score_cached_inspiration(_MAO_INSPIRATION_DIR, situation, cluster, limit)


def get_xi_inspiration(situation: str, cluster: str = None, limit: int = 2) -> list:
    """Find the most relevant Xi Jinping thought inspiration files (cached)."""
    return _score_cached_inspiration(_XI_INSPIRATION_DIR, situation, cluster, limit)


# ── 习近平思想工具 ──

def get_xi_tools_for_cluster(cluster: str) -> list:
    """Get the most relevant xi jinping thought tools for a cluster."""
    if not cluster:
        return []
    cluster_match = _XI_TOOLS.get("cluster_match", {})
    tool_keys = cluster_match.get(cluster, [])
    all_tools = _XI_TOOLS.get("tools", {})
    result = []
    for key in tool_keys:
        tool = all_tools.get(key, {})
        if tool:
            result.append({
                "name": key,
                "principle": tool.get("principle", ""),
                "one_liner": tool.get("one_liner", ""),
                "use_when": tool.get("use_when", ""),
                "quote_source": tool.get("quote_source", ""),
            })
    return result


# ── 产业链卡点分析工具（Serenity 方法·战略库第二根源）──

def get_chain_tools_for_cluster(cluster: str) -> list:
    """Get the most relevant industrial-chain (Serenity 方法) tools for a cluster.

    Returns a list of tool dicts with principle, one_liner, use_when, quote_source.
    """
    if not cluster:
        return []
    cluster_match = _CHAIN.get("cluster_match", {})
    tool_keys = cluster_match.get(cluster, [])
    all_tools = _CHAIN.get("tools", {})
    result = []
    for key in tool_keys:
        tool = all_tools.get(key, {})
        if tool:
            result.append({
                "name": key,
                "principle": tool.get("principle", ""),
                "one_liner": tool.get("one_liner", ""),
                "use_when": tool.get("use_when", ""),
                "quote_source": tool.get("quote_source", ""),
            })
    return result


def get_policy_deduction_method() -> dict:
    """Get the evergreen economic-policy deduction method (six steps + honest boundaries).

    Universal macro-forecasting method distilled from strategy/economic_policy/06 —
    NOT cluster-specific. Returns {} if the data file is missing or empty.
    """
    if not _DEDUCTION:
        return {}
    steps = _DEDUCTION.get("method_steps", [])
    boundaries = _DEDUCTION.get("honest_boundaries", [])
    if not steps and not boundaries:
        return {}
    return {"method_steps": steps, "honest_boundaries": boundaries}


def get_hard_times_toolkit() -> dict:
    """Get the evergreen hard-times toolkit (mindset steps + reading map + honest boundaries).

    Distilled from the 寒冬重读 series (methodology/…/today_life/hard_times/) — NOT
    cluster-specific. Injected when the user's situation carries a hard-times cue
    (``extracted_info.hard_times_cues``). Returns {} if the data file is missing or empty.
    """
    steps = _HARD_TIMES.get("mindset_tools", [])
    if not steps:
        return {}
    return {
        "mindset_tools": steps,
        "reading_map": _HARD_TIMES.get("reading_map", {}),
        "honest_boundaries": _HARD_TIMES.get("honest_boundaries", []),
    }


def get_industry_forecast_for_cluster(cluster: str) -> dict:
    """Get the evergreen per-cluster industry-forecast card.

    Distilled from strategy/economic_policy/09-行业前景推演/<cluster>.md — slow-moving
    fields only (main_issue/tone/positioning/watch_indicators/one_liner/source); the
    time-sensitive specifics live in the knowledge file pointed to by `source`.
    Returns {} if cluster is empty or has no card.
    """
    if not cluster:
        return {}
    forecasts = _FORECAST.get("forecasts", {})
    card = forecasts.get(cluster, {})
    if not card:
        return {}
    return {
        "main_issue": card.get("main_issue", ""),
        "tone": card.get("tone", ""),
        "positioning": card.get("positioning", ""),
        "watch_indicators": card.get("watch_indicators", ""),
        "one_liner": card.get("one_liner", ""),
        "source": card.get("source", ""),
    }


def get_regional_context(region: str) -> dict:
    """Get evergreen regional knowledge for analyze injection. Returns {} if missing.

    region 形如 "②新兴增长极"（带圈号）；按首字符 ①②③④⑤ 从 opportunity_matrix 取该区域整列评分。
    注：regional_advice 为跨区域通用决策建议（非按 region 过滤）；若未来 YAML 改为按区域分组需同步本函数。
    """
    if not region:
        return {}
    regions = _REGIONAL.get("regions", {})
    profile = regions.get(region, {})
    if not profile:
        return {}
    region_key = region[0]  # ①②③④⑤
    matrix = _REGIONAL.get("opportunity_matrix", {})
    region_scores = {
        opp: scores[region_key]
        for opp, scores in matrix.items()
        if region_key in scores
    }
    return {
        "region_profile": profile,
        "region_scores": region_scores,
        "regional_advice": _REGIONAL.get("regional_advice", {}),
    }


def get_regional_score(opportunity: str, region: str) -> int:
    """Get the opportunity score for a region from the matrix.

    单格查询（机会×区域）。当前 analyze 经 get_regional_context 注入整列；
    本函数保留供未来按 cluster→机会 精确取分之需，勿删。
    """
    matrix = _REGIONAL.get("opportunity_matrix", {})
    opp_data = matrix.get(opportunity, {})
    region_key = region[0] if region else None  # First char: ①②③④⑤
    if region_key and region_key in opp_data:
        return opp_data[region_key]
    return 0


def assess_completeness(info: dict, route_to: list) -> dict:
    """Assess how complete the user's information is for the routed skills.

    Returns a dict with:
    - ready: bool — enough info to analyze
    - completeness_pct: 0-100
    - missing_fields: list of field names that are missing
    - next_question: the single most important question to ask next
    """
    # Define which fields each skill needs (critical/blocking fields only)
    # E5: industry-scan 的 region 是可选增强——cluster 已在场即可 ready_to_analyze；
    # region 降为"有则注入"，不再列为 critical 阻塞字段（instructions 层保留软追问）
    skill_needs = {
        "problem-diagnosis": [],  # works with free text, no required fields
        "industry-scan": ["cluster"],  # region preferred but not blocking (see E5)
        "startup-feasibility": ["finances", "family"],
        "growth-planner": ["age"],
        "collaboration-match": [],
        "opportunity-radar": [],
        "situation-triage": [],
    }

    # Collect all missing fields across routed skills
    missing = []
    for skill in route_to:
        for field in skill_needs.get(skill, []):
            if not info.get(field) and field not in missing:
                missing.append(field)

    # Calculate completeness
    total_possible = len({"cluster", "region", "age", "finances", "family", "industry"})
    filled = sum(1 for f in ["cluster", "region", "age", "finances", "family", "industry"] if info.get(f))
    pct = int(filled / total_possible * 100)

    # For problem-diagnosis-only routes, don't require extra fields
    if route_to == ["problem-diagnosis"] or not route_to:
        ready = True
        missing = []
    else:
        # Ready if no critical fields missing AND not too many fields missing overall.
        # Critical = cluster only (for industry-scan; region is preferred but not blocking per E5).
        # For startup-feasibility, finances+family matter for abort checks,
        # so allow at most 1 missing field before requiring more questions.
        critical = [f for f in missing if f == "cluster"]
        ready = len(critical) == 0 and len(missing) <= 1

    # Determine the single next question (priority order)
    next_question = None
    question_map = {
        "cluster": "你目前在做什么工作？不用很正式，说说你平时主要干些什么就行。",
        "region": "你在哪个地方？不同城市差别还挺大的，我帮你看看你那边的情况。",
        "age": "方便告诉我你大概多大了吗？不同年纪，能走的路确实不太一样。",
        "finances": "现在经济上压力大不大？比如有没有攒下一点备用金？这个会影响我给你的建议。",
        "family": "家里人对你现在想的事是什么态度？他们的支持挺重要的。",
    }
    for field in ["cluster", "region", "age", "finances", "family"]:
        if field in missing:
            next_question = question_map[field]
            break

    return {
        "ready": ready,
        "completeness_pct": pct,
        "missing_fields": missing,
        "next_question": next_question,
    }
