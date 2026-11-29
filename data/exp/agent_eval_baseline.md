| category | n | tool selection | args (final) | args (1st try) | answer check | avg extra calls | avg s |
|---|---|---|---|---|---|---|---|
| manual | 9 | 100% (9/9) | - | - | - | 0.0 | 5.9 |
| shop_info | 5 | 80% (4/5) | - | - | - | 0.0 | 3.0 |
| summary | 4 | 100% (4/4) | - | - | - | 0.0 | 2.4 |
| schedule | 10 | 100% (10/10) | 90% (9/10) | 70% (7/10) | - | 1.3 | 15.7 |
| multi_step | 2 | 100% (2/2) | 100% (2/2) | 100% (2/2) | - | 1.0 | 16.9 |
| no_tool | 2 | 100% (2/2) | - | - | - | 0.0 | 2.5 |
| hard | 11 | 100% (11/11) | 88% (7/8) | 75% (6/8) | 100% (1/1) | 0.8 | 14.0 |
| **all** | 43 | 98% (42/43) | 90% (18/20) | 75% (15/20) | 100% (1/1) | 0.6 | 9.9 |

avg tokens 3545, avg tool calls 1.5 (seconds and tokens cover the scored turn only)

Failures:
- sh03 IM-3 是什么设备，速度多少？  expected ['get_shop_info']   got []
- sc05 2 号注塑机坏了，帮我重新安排任务  expected ['optimize_schedule'] {'unavailable_machines': ['IM-2'], 'priority': 'balanced'}  got ["get_shop_info", ["optimize_schedule", {"unavailable_machines": ["IM-250-2"]}]]
- hd01 IM-250 二号机在修，帮我排产  expected ['optimize_schedule'] {'unavailable_machines': ['IM-2'], 'priority': 'balanced'}  got ["get_shop_info", ["optimize_schedule", {"unavailable_machines": ["IM-250-2"]}]]

Right only after retry (first optimize_schedule call had wrong args):
- sc06 高速加工中心今天停机保养，排产要尽快完成  expected ['optimize_schedule'] {'unavailable_machines': ['CNC-4'], 'priority': 'time'}  got ["get_shop_info", ["optimize_schedule", {"unavailable_machines": ["CNC-1"], "priority": "time"}], ["optimize_schedule", {"unavailable_machines": ["CNC-4"], "priority": "time"}]]
- sc09 小型注塑机在换模具今天用不了，兼顾时间和能耗排一下  expected ['optimize_schedule'] {'unavailable_machines': ['IM-3'], 'priority': 'balanced'}  got ["get_shop_info", "summarize_tasks", ["optimize_schedule", {"unavailable_machines": ["IM-250"], "priority": "balanced"}], ["optimize_schedule", {"unavailable_machines": ["IM-3"], "priority": "balanced"}]]
- hd02 那台慢的旧铣床今天不开，排一下产  expected ['optimize_schedule'] {'unavailable_machines': ['CNC-3'], 'priority': 'balanced'}  got ["get_shop_info", ["optimize_schedule", {"unavailable_machines": ["CNC-1"], "priority": "balanced"}], ["optimize_schedule", {"unavailable_machines": ["CNC-3"], "priority": "balanced"}]]
