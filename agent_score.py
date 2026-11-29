"""Scoring for the agent eval: did the agent pick the right tools, and the right arguments?

Each eval item (one line of data/eval_agent.jsonl) looks like:
  {"question": "...",
   "expect_tools": ["search_manual", "optimize_schedule"],   # must ALL be called
   "allow_extra": ["get_shop_info"],                         # may be called, not required
   "expect_args": {"unavailable_machines": ["IM-2"], "priority": "balanced"}}  # only schedule questions

tool_calls is what agent.chat() logged, e.g.
  [{"name": "get_shop_info", "args": {}},
   {"name": "optimize_schedule", "args": {"unavailable_machines": ["IM-2"]}}]

Usage: python agent_score.py   (runs the self-tests below, no API calls)
"""


def score_tools(item, tool_calls):
    """True if every expected tool was called and nothing outside expect + allow_extra was called."""
    # 1. 取出实际调用过的工具名，做成集合（同一个工具调两次也只算一次）
    called = set(c["name"] for c in tool_calls)

    # 2. 期望必须调用的工具集合；允许出现的工具 = 期望的 + allow_extra
    expected = set(item["expect_tools"])
    allowed = expected | set(item["allow_extra"])

    # 3. 漏调用的 = 期望的里面没被调用的；多调用的 = 调用了但不在允许范围里的
    missing = expected - called
    extra = called - allowed

    # 4. 两个都为空才算对
    return not missing and not extra


def score_args(item, tool_calls):
    """Check optimize_schedule's arguments. Returns None if the item has no expect_args."""
    # 1. 不是排产题就不评参数
    if "expect_args" not in item:
        return None

    # 2. 找出所有 optimize_schedule 调用；一次都没有就算错
    calls = [c for c in tool_calls if c["name"] == "optimize_schedule"]
    if not calls:
        return False

    # 3. 用最后一次调用的参数（模型可能先排一次原方案、再排停机后的方案，最后那次才是答案）
    args = calls[-1]["args"]

    # 4. 模型没写某个参数时用工具的默认值：unavailable_machines 默认空列表，priority 默认 "balanced"
    #    停机设备比较集合（顺序无所谓）
    got_down = set(args.get("unavailable_machines", []))
    got_priority = args.get("priority", "balanced")

    exp = item["expect_args"]
    return got_down == set(exp["unavailable_machines"]) and got_priority == exp["priority"]


def score(item, tool_calls):
    return {
        "tools_ok": score_tools(item, tool_calls),
        "args_ok": score_args(item, tool_calls),
    }


if __name__ == "__main__":
    item = {
        "expect_tools": ["optimize_schedule"],
        "allow_extra": ["get_shop_info"],
        "expect_args": {
            "unavailable_machines": ["CNC-3", "IM-1"],
            "priority": "energy",
        },
    }
    ok = [
        {"name": "get_shop_info", "args": {}},
        {
            "name": "optimize_schedule",
            "args": {"unavailable_machines": ["IM-1", "CNC-3"], "priority": "energy"},
        },
    ]
    assert score(item, ok) == {"tools_ok": True, "args_ok": True}

    wrong_tool = [
        {"name": "search_manual", "args": {"query": "x"}},
        {
            "name": "optimize_schedule",
            "args": {"unavailable_machines": ["CNC-3", "IM-1"], "priority": "energy"},
        },
    ]
    assert score(item, wrong_tool) == {"tools_ok": False, "args_ok": True}

    missing_priority = [
        {
            "name": "optimize_schedule",
            "args": {"unavailable_machines": ["CNC-3", "IM-1"]},
        }
    ]
    assert score(item, missing_priority) == {
        "tools_ok": True,
        "args_ok": False,
    }  # defaults to balanced

    two_runs = [
        {"name": "optimize_schedule", "args": {}},
        {
            "name": "optimize_schedule",
            "args": {"unavailable_machines": ["CNC-3", "IM-1"], "priority": "energy"},
        },
    ]
    assert score(item, two_runs) == {"tools_ok": True, "args_ok": True}

    assert score({"expect_tools": [], "allow_extra": []}, []) == {
        "tools_ok": True,
        "args_ok": None,
    }
    assert score({"expect_tools": ["search_manual"], "allow_extra": []}, []) == {
        "tools_ok": False,
        "args_ok": None,
    }
    print("all self-tests passed")
