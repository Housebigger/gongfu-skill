"""已知问题（2026-12 接手体检确认）：行为确实不对，但修复需要设计决策，暂不以测试固化现状。

每条标记 expectedFailure——修好那天测试会"意外通过"而报错，届时把断言迁入
test_engine.py 正式回归并删掉本文件对应条目。条目只减不增。
"""

import unittest

from tests.bootstrap import router, triage


def extracted(text):
    result = triage(text)
    assert "extracted_info" in result, f"未预期进入特殊态 {result.get('special_handling')}: {text!r}"
    return result["extracted_info"]


class TestKnownIssues(unittest.TestCase):
    @unittest.expectedFailure
    def test_ki1_headline_example_is_hijacked_by_robot(self):
        """KI-1（P1）：README 招牌例句——『产线上了机器人』是威胁来源，不是用户的行业，
        现在被『机器人』抢走归属判成 H；用户本人是工厂工人（A）。需要 cluster 归属规则重设计。"""
        info = extracted("我30岁在工厂干了10年，最近产线上了机器人，我怕被替代")
        self.assertNotEqual(info["cluster"], "H-新兴未来产业")

    @unittest.expectedFailure
    def test_ki2_generic_repair_keyword_hijacks_specific_context(self):
        """KI-2（P1）：通用词『维修』先于语境命中，工业/医疗设备维修被判成 O-居民生活服务。"""
        self.assertNotEqual(extracted("我做工业设备维修，怕被替代")["cluster"], "O-居民生活服务")

    @unittest.expectedFailure
    def test_ki3_uppercase_ai_is_a_dead_key_in_inspiration_scoring(self):
        """KI-3（P2）：打分表里的 'AI' 永远匹配不到小写化文本——『ai』这个情境词在四系启发库里是死键。"""
        titles = [hit["title"] for hit in router.get_marxism_inspiration("ai", None, limit=1000)]
        self.assertIn("003-ai-is-the-weapon-capital-forged", titles)

    @unittest.expectedFailure
    def test_ki4_common_frontline_jobs_have_no_cluster(self):
        """KI-4（P2）：保安 / 货车司机 / 餐厅服务员 —— 一线劳动者的常见岗位没有集群归属。"""
        for text in ("我是保安，怕被替代", "我是开货车的司机，怕被替代", "我是餐厅服务员，怕被替代"):
            with self.subTest(text=text):
                self.assertNotEqual(triage(text)["special_handling"], "need_more_info")


if __name__ == "__main__":
    unittest.main()
