# Prompt cache probe (review item R2)

Run 2026-12-14T11:53:44, model `qwen3.5:4b`, Ollama http://127.0.0.1:11435, options {"temperature": 0, "seed": 42, "num_predict": 400, "num_ctx": 8192}. Each scenario primes Ollama, then makes one real run. Per step: prompt tokens / of which served from the cache.

| Scenario | Primed with | Run | Step 1 prompt / cached | Later steps | Run seconds | Answer (start) |
|---|---|---|---|---|---|---|
| exact repeat | lost: What was our revenue last quarter? | lost: What was our revenue last quarter? | 3,858 / 3,854 | 3,982 / 3,854 | 42.14 | Revenue last quarter was 8,757,851, calculated as the sum of AMT_LC fr |
| same question, no question mark | lost: What was our revenue last quarter? | lost: What was our revenue last quarter | 3,857 / 2,834 | 3,988 / 3,853 | 79.12 | Revenue last quarter was 1,603,932, calculated as the sum of all confi |
| another question, same mode | lost: What was our revenue last quarter? | lost: How much cash did we collect last quarter? | 3,860 / 2,834 | 3,991 / 3,856 | 80.36 | Total cash collected last quarter (2025-10-01 to 2026-03-31) was 13,77 |
| system prompt only primed | lost (system only) | lost: What was our revenue last quarter? | 3,858 / 2,836 | 3,989 / 3,854 | 75.35 | Revenue last quarter (2026-07-15 to 2026-10-14) was 1,763,072. This fi |
| other mode primed last (run_demo order: context, then lost) | context: What was our revenue last quarter?, then lost: What was our revenue last quarter? | context: What was our revenue last quarter? | 1,313 / 1,309 | 1,487 / 1,309 | 39.34 | The revenue last quarter (July 1, 2026 to September 30, 2026) was 9.2  |
| cache displaced by an unrelated prompt | no system prompt: Say OK. | lost: What was our revenue last quarter? | 3,858 / 3,854 | 3,989 / 3,854 | 38.9 | Revenue last quarter (2026-07-15 to 2026-10-14) was 1,763,072. This fi |
| all three questions primed, run the first | lost: What was our revenue last quarter?, then lost: How much cash did we collect last quarter?, then lost: How much did credit notes reduce revenue last quarter? | lost: What was our revenue last quarter? | 3,858 / 2,837 | 3,989 / 3,854 | 82.46 | Revenue last quarter (2026-07-15 to 2026-10-14) was 1,763,072. This fi |
| all three questions primed, run the second | lost: What was our revenue last quarter?, then lost: How much cash did we collect last quarter?, then lost: How much did credit notes reduce revenue last quarter? | lost: How much cash did we collect last quarter? | 3,860 / 2,837 | 3,991 / 3,856 | 82.59 | Total cash collected last quarter (2025-10-01 to 2026-03-31) was 13,77 |

Second run (the two "all three" rows): Run 2026-12-14T12:12:06, model `qwen3.5:4b`, Ollama http://127.0.0.1:11435, options {"temperature": 0, "seed": 42, "num_predict": 400, "num_ctx": 8192}. Each scenario primes Ollama, then makes one real run. Per step: prompt tokens / of which served from the cache.

## What this shows (review item R2)

Read from the rows above:

- **The demo's Ollama keeps one full prompt per system prompt.**
  - The context prompt stayed cached after the lost prompt was warmed: 1,309 of 1,313 tokens.
  - An unrelated prompt without a system prompt did not push the lost prompt out: 3,854 of 3,858.
- **Within one mode, only the last question warmed is fully cached.**
  - Any other question reuses only the shared system-prompt part: about 2,834 to 2,837 of about 3,858 tokens.
  - In "Data only" that costs about 1,020 more prompt tokens to process. The run takes 75 to 83 s instead of 39 to 42 s.
- **Warming every question makes things worse.** After warming all three questions, both the first and the second question got only 2,837 cached and took 82 s.
  - So `app\warm.py` keeps warming one question per mode: config.yaml's first question, context first, then lost (Tarek's decision of 14 Dec, "warm both").
  - The first question on stage then finds its whole prompt cached.
- **"Data + Context" barely depends on this.** Its whole first prompt is 1,313 tokens.
- **Data-only answers changed with the cache state.**
  - For the same question at temperature 0 and seed 42, Data only answered 8,757,851 with the prompt cached and 1,763,072 or 1,603,932 without it.
  - The context answer stayed 9.2M.
  - This is an observation and is kept as measured.
