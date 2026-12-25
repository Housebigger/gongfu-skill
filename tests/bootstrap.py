"""测试引导——用与 mcp_server / api_server 完全相同的合成包方式加载引擎。

引擎是顶层 engine/ 目录（不是可导入的包），三个壳都通过合成包 gongfu_engine 加载；
测试沿用同一方式，保证测的就是线上跑的那份代码。运行方式见 CLAUDE.md「Commands」。
"""

import importlib
import json
import sys
import types
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
_ENGINE_DIR = REPO_ROOT / "engine"

if "gongfu_engine" not in sys.modules:
    _pkg = types.ModuleType("gongfu_engine")
    _pkg.__path__ = [str(_ENGINE_DIR)]
    sys.modules["gongfu_engine"] = _pkg

schemas = importlib.import_module("gongfu_engine.schemas")
router = importlib.import_module("gongfu_engine.router")
tools = importlib.import_module("gongfu_engine.tools")

# 对外承诺不变的热线（危机响应必须同时给出两条）
HOTLINES = ("400-161-9995", "010-82951332")


def triage(text: str) -> dict:
    """router.triage 的薄封装：把三种特殊态统一成可断言的形状。"""
    return router.triage(text)


def consult(text, mode: str = "intake") -> dict:
    """走 gongfu_consult 主入口并解析 JSON（mode 原样传入，便于测非法值）。"""
    return json.loads(tools.gongfu_consult({"situation": text, "mode": mode}))
