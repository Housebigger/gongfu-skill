"""MCP 壳（mcp_server/server.py）：stdio 握手 → 工具清单 → 调用，走真实传输。

工具名 gongfu_consult 与参数 situation/mode 是对外稳定标识符（CHANGELOG 每版的兼容性承诺）。
整个文件只做一次握手（起一个子进程），所以只有一个测试方法。
"""

import asyncio
import json
import subprocess
import sys
import unittest

from tests.bootstrap import REPO_ROOT

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    _MCP_DEPS = True
except ImportError:  # pragma: no cover
    _MCP_DEPS = False


@unittest.skipUnless(_MCP_DEPS, "需要 mcp")
class TestMcpShell(unittest.TestCase):
    def test_handshake_tool_list_and_call(self):
        async def main():
            params = StdioServerParameters(
                command=sys.executable,
                args=[str(REPO_ROOT / "mcp_server" / "server.py")],
            )
            # errlog → DEVNULL：子进程的请求日志不混进测试输出
            async with stdio_client(params, errlog=subprocess.DEVNULL) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    listed = (await session.list_tools()).tools
                    crisis = await session.call_tool("gongfu_consult", {"situation": "我想自杀"})
                    bad = await session.call_tool("gongfu_consult", {"situation": 123})
                    return listed, json.loads(crisis.content[0].text), bad.isError

        listed, crisis, bad_is_error = asyncio.run(asyncio.wait_for(main(), timeout=60))

        self.assertEqual([t.name for t in listed], ["gongfu_consult"])
        props = listed[0].inputSchema["properties"]
        self.assertEqual(set(props), {"situation", "mode"})
        self.assertEqual(listed[0].inputSchema.get("required"), ["situation"])
        self.assertEqual((crisis["type"], crisis["handling"]), ("special", "crisis"))
        self.assertTrue(bad_is_error, "非字符串 situation 应被 MCP 层参数校验拒绝")


if __name__ == "__main__":
    unittest.main()
