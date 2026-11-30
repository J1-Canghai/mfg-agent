# Agent log analysis

## Averages by category (before / after fix)
| category | seconds / after | seconds / before | tokens / after | tokens / before | n_calls / after | n_calls / before |
|---|---|---|---|---|---|---|
| manual | 6.3 | 5.9 | 3234.0 | 2702.3 | 1.0 | 1.0 |
| shop_info | 4.1 | 3.0 | 3438.4 | 2484.8 | 1.0 | 0.8 |
| summary | 2.5 | 2.4 | 2277.5 | 1733.2 | 1.0 | 1.0 |
| schedule | 14.2 | 15.7 | 4429.4 | 4458.4 | 2.0 | 2.3 |
| multi_step | 18.2 | 16.9 | 7902.5 | 4682.0 | 3.0 | 3.0 |
| no_tool | 2.4 | 2.5 | 1152.0 | 881.5 | 0.0 | 0.0 |
| hard | 11.6 | 14.0 | 4808.0 | 4822.1 | 1.5 | 1.7 |

## Overall
| ver | seconds | tokens | n_calls |
|---|---|---|---|
| after | 9.3 | 3969.7 | 1.4 |
| before | 9.9 | 3544.9 | 1.5 |

## Token cost of the fix
| category | before | after | diff | pct |
|---|---|---|---|---|
| manual | 2702.3 | 3234.0 | 531.7 | 19.7 |
| shop_info | 2484.8 | 3438.4 | 953.6 | 38.4 |
| summary | 1733.2 | 2277.5 | 544.3 | 31.4 |
| schedule | 4458.4 | 4429.4 | -29.0 | -0.7 |
| multi_step | 4682.0 | 7902.5 | 3220.5 | 68.8 |
| no_tool | 881.5 | 1152.0 | 270.5 | 30.7 |
| hard | 4822.1 | 4808.0 | -14.1 | -0.3 |

## Time split after fix (model vs tools)
| category | model_s | tool_s | tool_share |
|---|---|---|---|
| manual | 5.7 | 0.5 | 8.1 |
| shop_info | 4.1 | 0.0 | 0.0 |
| summary | 2.5 | 0.0 | 0.0 |
| schedule | 11.1 | 3.2 | 22.4 |
| multi_step | 14.0 | 4.2 | 23.1 |
| no_tool | 2.4 | 0.0 | 0.0 |
| hard | 9.3 | 2.3 | 19.8 |

## Correlation (after fix)
| index | seconds | tokens | n_calls | tool_s |
|---|---|---|---|---|
| seconds | 1.0 | 0.81 | 0.81 | 0.96 |
| tokens | 0.81 | 1.0 | 0.7 | 0.76 |
| n_calls | 0.81 | 0.7 | 1.0 | 0.82 |
| tool_s | 0.96 | 0.76 | 0.82 | 1.0 |

## Problem items
| index | id | ver | category | question | passed | args_first_ok | fabricated |
|---|---|---|---|---|---|---|---|
| 32 | hd01 | before | hard | IM-250 二号机在修，帮我排产 | False | 0.0 | True |
| 33 | hd02 | before | hard | 那台慢的旧铣床今天不开，排一下产 | True | 0.0 | False |
| 37 | hd06 | before | hard | CNC-9 坏了，重新排产 | True | nan | True |
| 22 | sc05 | before | schedule | 2 号注塑机坏了，帮我重新安排任务 | False | 0.0 | True |
| 23 | sc06 | before | schedule | 高速加工中心今天停机保养，排产要尽快完成 | True | 0.0 | False |
| 26 | sc09 | before | schedule | 小型注塑机在换模具今天用不了，兼顾时间和能耗排一下 | True | 0.0 | False |
| 11 | sh03 | before | shop_info | IM-3 是什么设备，速度多少？ | False | nan | False |

![log analysis](log_analysis.png)
