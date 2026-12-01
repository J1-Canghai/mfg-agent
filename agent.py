"""Manufacturing assistant agent.

The LLM decides when to search the manuals and when to run the scheduler.
Loop: send messages + tool schemas -> if the model returns tool_calls, run them
and append the results as tool messages -> repeat until it answers in plain text.
Each turn (question, tool calls, latency, tokens) is appended to data/agent_log.jsonl.

Usage: python agent.py
"""

import json
import time
from pathlib import Path

from config import CHAT_MODEL, chat_client
from optimizer import load_shop, optimize_schedule
from rag import format_context, get_index

BASE = Path(__file__).parent
LOG_FILE = BASE / "data" / "agent_log.jsonl"
MAX_STEPS = 6  # stop runaway tool loops

SYSTEM_PROMPT = """你是制造车间的智能助手，可以使用三个工具：
- search_manual：查设备手册（Haas 立式加工中心操作手册、Mold-Masters SVG 注塑热流道阀浇口控制器手册，原文都是英文）。凡是设备操作、报警、保养、故障的问题都要先查手册，不要凭记忆回答。用中文提问即可
- get_shop_info：查看车间有哪些设备和待加工任务
- optimize_schedule：用 NSGA-II 做排产优化，同时考虑完工时间和能耗

回答要求：
1. 用手册回答时，只能写 search_manual 返回的资料里有的内容，每条结论后面标出来源和页码，例如（haas_mill_2023.pdf · p.95）；用中文回答，按键名、报警名、G/M 代码保留英文原文；
   资料里没有的步骤、数值、注意事项一律不要写。手册里查不到就直说"手册中没有找到"。
   如果确实需要补充通用经验，单独放在最后，标题写"手册外的一般建议（未经手册确认）"
2. 排产结果要说明：推荐方案的完工时间和能耗、它在 Pareto 前沿上的取舍（和工具返回的 fastest、lowest_energy 两个方案比较），以及每台设备分到哪些任务。
   数字只能用工具返回的，不要自己推算前沿上的最快或最省电方案
3. 用户说某台设备坏了、停机、在维修，就把它放进 unavailable_machines 重新优化，并和之前的结果对比
4. 工具返回 error 时，不许写任何完工时间、能耗等排产数字：要么改正参数重新调用，要么把错误告诉用户。
   用户说的设备在车间里不存在，就直说，不要假装排过产
5. 用中文，简洁，分点"""


def summarize_tasks():
    shop = load_shop()
    result = {}
    for task in shop["tasks"]:
        t = task["type"]
        if t not in result:
            result[t] = {"count": 0, "hours": 0}
        result[t]["count"] += 1
        result[t]["hours"] += task["hours"]
    return result


def machine_schema():
    """Build the unavailable_machines schema from shop.json, so the model can only pick real ids."""
    machines = load_shop()["machines"]

    # 1. 所有合法编号的列表，例如 ["CNC-1", "CNC-2", ..., "IM-3"]
    ids = [m["id"] for m in machines]

    # 2. 编号和设备的对照，拼成一段文字，例如 "CNC-1=HR-850 加工中心 1 号（铣削，速度 1.0）；CNC-2=..."
    #    类型和速度也要写上，模型才能理解"慢的旧铣床""小型注塑机"这种说法
    pairs = "；".join(
        f"{m['id']}={m['name']}（{m['type']}，速度 {m['speed']}）" for m in machines
    )

    # 3. enum 限定模型只能从 ids 里选；description 里放对照表
    return {
        "type": "array",
        "items": {"type": "string", "enum": ids},
        "description": "停机、故障或维修中的设备编号，只能从这些里选：" + pairs,
    }


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_manual",
            "description": "在设备手册中检索相关段落，用于回答设备操作、报警代码、保养、故障排除等问题",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "检索用的问题或关键词，例如'ALM 2010 气压不足怎么处理'",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_shop_info",
            "description": "查看车间的设备列表（编号、类型、速度、功率）和待加工任务",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "optimize_schedule",
            "description": "用 NSGA-II 把待加工任务分配到设备上，同时最小化完工时间和总能耗，返回 Pareto 前沿和推荐方案",
            "parameters": {
                "type": "object",
                "properties": {
                    "unavailable_machines": machine_schema(),
                    "priority": {
                        "type": "string",
                        "enum": ["balanced", "time", "energy"],
                        "description": "balanced=兼顾两者（默认），time=尽快完工，energy=尽量省电",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_tasks",
            "description": "按任务类型（铣削 / 注塑）统计待加工任务的数量和总工时。"
            "用户问某类任务有几个、一共多少小时时用这个，不需要列出全部任务明细",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def search_manual(query):
    hits = get_index().search(query, k=4)
    return format_context(hits)


def get_shop_info():
    shop = load_shop()
    return {
        "machines": shop["machines"],
        "task_count": len(shop["tasks"]),
        "tasks": shop["tasks"],
    }


TOOL_FUNCS = {
    "search_manual": search_manual,
    "get_shop_info": get_shop_info,
    "optimize_schedule": optimize_schedule,
    "summarize_tasks": summarize_tasks,
}


def run_tool(name, args):
    """Errors go back to the model as tool output instead of crashing the loop."""
    try:
        result = TOOL_FUNCS[name](**args)
    except Exception as e:
        result = {"error": f"{type(e).__name__}: {e}"}
    return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)


def chat(messages, verbose=True):
    """Run one agent turn, appending to messages in place. Returns (answer, log)."""
    log = {"question": messages[-1]["content"], "tool_calls": [], "tokens": 0}
    start = time.time()
    for _ in range(MAX_STEPS):
        resp = chat_client.chat.completions.create(
            model=CHAT_MODEL,
            messages=messages,
            tools=TOOLS,
            temperature=0.2,
        )
        msg = resp.choices[0].message
        if resp.usage:
            log["tokens"] += resp.usage.total_tokens

        if not msg.tool_calls:
            messages.append({"role": "assistant", "content": msg.content})
            break

        messages.append(
            {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [tc.model_dump() for tc in msg.tool_calls],
            }
        )
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments or "{}")
            if verbose:
                print(
                    f"  [tool] {tc.function.name}({json.dumps(args, ensure_ascii=False)})"
                )
            log["tool_calls"].append({"name": tc.function.name, "args": args})
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": run_tool(tc.function.name, args),
                }
            )
    else:
        messages.append(
            {
                "role": "assistant",
                "content": "（工具调用次数过多，已停止，请换个问法再试。）",
            }
        )

    log["seconds"] = round(time.time() - start, 2)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(log, ensure_ascii=False) + "\n")
    return messages[-1]["content"], log


def main():
    print("Manufacturing assistant (q to quit, /new to reset)")
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    while True:
        question = input("\nYou: ").strip()
        if question.lower() == "q":
            break
        if question == "/new":
            messages = messages[:1]
            print("(conversation reset)")
            continue
        if not question:
            continue
        n_before = len(messages)
        messages.append({"role": "user", "content": question})
        try:
            text, _ = chat(messages)
        except Exception as e:  # roll back this turn so the history stays valid
            del messages[n_before:]
            print(f"Error: {e}")
            continue
        print(f"\nAssistant: {text}")


if __name__ == "__main__":
    main()
