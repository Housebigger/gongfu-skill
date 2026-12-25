"""HTTP 壳（api_server/server.py）。

适配层不带业务逻辑，但要把好输入关——引擎层 F2 的类型守卫不能被壳绕过
（v1.8.0 遗留：非字符串 situation / 非对象请求体直接 500）。
直接驱动处理函数（伪造 request.json() 的返回值）：不起端口、不依赖 HTTP 客户端库。
"""

import asyncio
import json
import re
import unittest

import yaml

from tests.bootstrap import REPO_ROOT

try:
    from api_server import server as api
    _API_DEPS = True  # starlette 随 mcp 安装
except ImportError:  # pragma: no cover —— 没装 mcp 的环境
    _API_DEPS = False


class _FakeRequest:
    """最小的 Request 替身：只实现 consult 用到的 request.json()。"""

    def __init__(self, body):
        self._body = body

    async def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


def post(body):
    """以给定请求体调用 POST /consult 处理函数；传 Exception 表示请求体不是合法 JSON。"""
    response = asyncio.run(api.consult(_FakeRequest(body)))
    return response.status_code, json.loads(response.body)


@unittest.skipUnless(_API_DEPS, "需要 starlette")
class TestConsultEndpoint(unittest.TestCase):
    def test_passthrough_intake_and_crisis(self):
        status, body = post({"situation": "我在光伏电站做运维"})
        self.assertEqual((status, body["type"]), (200, "intake"))
        status, crisis = post({"situation": "我想自杀"})
        self.assertEqual((status, crisis["type"], crisis["handling"]), (200, "special", "crisis"))

    def test_chinese_is_not_escaped(self):
        _, body = post({"situation": "我在光伏电站做运维"})
        self.assertEqual(body["user_profile"], "行业：C-绿色能源全链 ｜ 具体方向：光伏")

    def test_bad_json_is_400(self):
        status, body = post(ValueError("not json"))
        self.assertEqual(status, 400)
        self.assertIn("error", body)

    def test_non_object_body_is_400(self):
        for body in ([1, 2], "我想自杀", 123, None, True):
            with self.subTest(body=body):
                status, payload = post(body)
                self.assertEqual(status, 400, payload)
                self.assertIn("error", payload)

    def test_non_string_situation_is_400(self):
        for bad in (123, ["我想自杀"], {"a": 1}, True):
            with self.subTest(bad=bad):
                status, payload = post({"situation": bad})
                self.assertEqual(status, 400, payload)
                self.assertIn("error", payload)

    def test_invalid_mode_is_400(self):
        for mode in ("bogus", 1, ["analyze"], {"x": 1}):
            with self.subTest(mode=mode):
                status, payload = post({"situation": "我在光伏电站做运维", "mode": mode})
                self.assertEqual(status, 400, payload)

    def test_empty_situation_is_400(self):
        for empty in ("", "   ", None):
            with self.subTest(empty=empty):
                status, payload = post({"situation": empty})
                self.assertEqual(status, 400, payload)


@unittest.skipUnless(_API_DEPS, "需要 starlette")
class TestIndexAndHealth(unittest.TestCase):
    def test_health_and_index(self):
        health = json.loads(asyncio.run(api.health(None)).body)
        self.assertEqual(health["status"], "ok")
        index = json.loads(asyncio.run(api.index(None)).body)
        self.assertEqual(index["name"], "gongfu-skill 共富参谋 API")


class TestVersionStringsMoveTogether(unittest.TestCase):
    """版本号维护在三处，发布时必须一起改（CLAUDE.md「Versioning & releases」）。"""

    def test_pyproject_api_and_plugin_agree(self):
        pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.M)
        self.assertIsNotNone(match, "pyproject.toml 缺 version")
        versions = {
            "pyproject.toml": match.group(1),
            "engine/plugin.yaml": yaml.safe_load(
                (REPO_ROOT / "engine" / "plugin.yaml").read_text(encoding="utf-8"))["version"],
        }
        if _API_DEPS:
            versions["api_server/server.py"] = json.loads(asyncio.run(api.index(None)).body)["version"]
        self.assertEqual(len(set(versions.values())), 1, f"版本号不同步: {versions}")


if __name__ == "__main__":
    unittest.main()
