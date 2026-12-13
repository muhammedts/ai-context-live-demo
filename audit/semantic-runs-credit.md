# Step 2 live runs

Started 2026-12-13T18:35:11. Model `qwen3.5:4b`, options {"temperature": 0, "seed": 42, "num_predict": 400, "num_ctx": 8192}, think False, step limit 6, Ollama http://127.0.0.1:11434. Questions: "How much did credit notes reduce revenue last quarter?". Pairs alternate which mode runs first. Rows are written as each run ends; scores come from `tests\score.py`. New = input tokens not served from Ollama's prompt cache + output tokens.

| # | Question | Mode | Answer (as given) | Figure | Period | Calc | Pass | Steps | Queries | Input | Output | Cached | New | Total | Seconds | Stop | Log |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | credit | context | The credit notes reduced revenue by 800,000 SAR (0.8 million SAR) in the last quarter (July 1, 2026 to September 30, 2026). This is calculated as the sum of all credit note amounts where the credit note date falls within Q3 2026. | yes | yes | yes | **PASS** | 2 | 1 | 2662 | 248 | 1228 | 1682 | 2910 | 87.57 | answer | 20261213-183511-273100-context.jsonl |
| 2 | credit | lost | Credit notes reduced revenue by 684,508 last quarter (October 1, 2025 to March 1, 2026), calculated as the sum of all credit note amounts in that period. | no | no | yes | **fail** | 2 | 1 | 2638 | 200 | 1436 | 1402 | 2838 | 66.97 | answer | 20261213-183638-846176-lost.jsonl |
| 3 | credit | lost | Credit notes reduced revenue by 684,508 last quarter (October 1, 2025 to March 1, 2026), calculated as the sum of all credit note amounts in that period. | no | no | yes | **fail** | 2 | 1 | 2638 | 200 | 2456 | 382 | 2838 | 39.19 | answer | 20261213-183745-815141-lost.jsonl |
| 4 | credit | context | The credit notes reduced revenue by 800,000 SAR (0.8 million SAR) in the last quarter (July 1, 2026 to September 30, 2026). This is calculated as the sum of all credit note amounts where the credit note date falls within Q3 2026. | yes | yes | yes | **PASS** | 2 | 1 | 2662 | 248 | 2456 | 454 | 2910 | 47.88 | answer | 20261213-183825-024088-context.jsonl |
| 5 | credit | context | The credit notes reduced revenue by 800,000 SAR (0.8 million SAR) in the last quarter (July 1, 2026 to September 30, 2026). This is calculated as the sum of all credit note amounts where the credit note date falls within Q3 2026. | yes | yes | yes | **PASS** | 2 | 1 | 2662 | 248 | 2456 | 454 | 2910 | 50.91 | answer | 20261213-183912-912420-context.jsonl |
| 6 | credit | lost | Credit notes reduced revenue by 684,508 last quarter (October 1, 2025 to March 1, 2026), calculated as the sum of all credit note amounts in that period. | no | no | yes | **fail** | 2 | 1 | 2638 | 200 | 2456 | 382 | 2838 | 39.31 | answer | 20261213-184003-824263-lost.jsonl |

Finished 2026-12-13T18:40:43.
