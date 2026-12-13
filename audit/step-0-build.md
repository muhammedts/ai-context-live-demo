# Step 0 build notes: setup and speed test

Built 12 December 2026 by Claude Code. Ready for the Codex audit of step 0.

## Result in one paragraph

Setup is complete: folder tree, `config.yaml`, pinned `requirements.txt`, a venv, Ollama 0.40.21 (system-wide, default location) and the model are in place. **Neither model reaches the 8 tokens per second in PLAN.md's decision rule on this laptop.** `qwen3.5:9b` generates at 3.6 tok/s. Following the rule, `config.yaml` was switched to `qwen3.5:4b`, which generates at 4.3 to 5.3 tok/s. Ollama runs on the CPU only: it found the Intel Iris Xe through Vulkan but drops integrated GPUs by default. A cold 1,810-token prompt takes 60 s to read on the 4B. When the prompt prefix is cached, that drops to under 0.5 s. Tarek needs to decide how to close the speed gap before step 2 (see "Open decision" at the end).

## Laptop

| Item | Value |
| --- | --- |
| Model | Lenovo 20TAS08J00 |
| RAM | 31.7 GB total (32 GB DIMM, 3200 MHz); about 11 GB free while the usual apps were open (PowerPoint, Chrome, ChatGPT, Claude) |
| CPU | 11th Gen Intel Core i7-1165G7 @ 2.80 GHz, 4 cores, 8 logical processors |
| GPU | Intel Iris Xe Graphics (integrated, shared memory; WMI reports 2 GB adapter RAM), driver 32.0.101.7085. No dedicated GPU, `nvidia-smi` absent |
| Windows | Windows 11 Business 10.0.26200, build 26200 |
| Power | Balanced scheme, on AC power during the tests |
| Free disk | C: 127.6 GB of 249.0 GB (before the model pull, which added 9.2 GB on C:); D: 223.3 GB of 226.0 GB |
| Python on the system | None. Only the Microsoft Store `python.exe` alias in WindowsApps; no `py` launcher |
| Python for the demo | 3.12.10, portable, inside `live-demo\tools\python-nuget\` (see Deviations) |

## Files created or changed inside `live-demo\`

| Path | Status | What it is |
| --- | --- | --- |
| `audit\baseline.txt` | created first, before any other change | SHA-256 and size of all 22 files in the parent event folder, excluding `live-demo\` |
| `tests\parent_hashes.ps1` | created | Writes or verifies `baseline.txt`. Office lock files (`~$*`) are listed but not hashed or compared, because PowerPoint holds them open and recreates them |
| `config.yaml` | created | model, Ollama host, step limit 6, demo date 2026-10-15, port 8765, temperature 0, seed 42, num_predict 400, keep_alive 2h, think false |
| `requirements.txt` | created | Every package pinned with `==`, transitive dependencies included (output of `pip freeze`) |
| `.venv\` | created | Virtual environment built from the portable Python 3.12.10 |
| `tools\python-nuget\` | created | Portable Python 3.12.10 from the PSF package on nuget.org, SHA-512 verified |
| `tools\dl\python.3.12.10.nupkg` | created | The downloaded package, kept so the hash can be rechecked |
| `tests\speed_test.py` | created | The step 0 speed test |
| `app\`, `web\`, `data\`, `replay\`, `tests\`, `audit\` | created | Empty folder tree from PLAN.md (`web\assets\` already existed) |
| `.gitignore` | changed | Added `.pytest_cache/`, `tools/`, `models/`, `*.gguf`, `*.safetensors`, `*.bin` (`.venv/` was already there) |
| `PLAN.md` | changed | Added Tarek's Ollama decision paragraph at the end of the first paragraph of "Setup scope" |

`PROMPT_CLAUDE_CODE.md`, `PROMPT_CODEX.md` and `web\assets\*.png` were not touched.

## Installed or changed outside `live-demo\`

Decision (12 December 2026): Tarek chose the normal system-wide install in Ollama's default location, with models in its default store, so he can use Ollama and the model in other projects too. Ollama is a laptop prerequisite, not part of the demo folder.

| What | Where |
| --- | --- |
| Ollama 0.40.21 (`winget install --id Ollama.Ollama -e`, installer hash verified by winget) | `C:\Users\MuhammedSoudi\AppData\Local\Programs\Ollama\` (3.36 GB) |
| Ollama's own side effects of a default install | Start-up shortcut `Ollama.lnk` in the user's Startup folder; user PATH entry for the install folder; HKCU uninstall entry "Ollama version 0.40.21"; app data and logs in `%LOCALAPPDATA%\Ollama\`; a new key pair `%USERPROFILE%\.ollama\id_ed25519` that Ollama generates on first start; the Ollama tray app is running |
| Model store (default, no `OLLAMA_MODELS` override) | `C:\Users\MuhammedSoudi\.ollama\models\` (9.20 GB, both models) |
| `qwen3.5:9b` | digest `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`, 6,550,825,550 bytes, 9.0B parameters, Q4_K_M, capabilities completion, vision, tools, thinking. License: **Apache License 2.0** (ollama.com/library/qwen3.5:9b and `ollama show`) |
| `qwen3.5:4b` (pulled under the decision rule) | digest `d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04`, 3,324,173,934 bytes, 4.2B parameters, Q4_K_M, same capabilities. License: **Apache License 2.0** |

Apache 2.0 allows commercial use, including a live demo at a conference.

Nothing else was installed or changed outside `live-demo\`. I did not set `OLLAMA_IGPU_ENABLE` or any other environment variable.

## Deviations from PLAN.md

1. **Python was not installed on the laptop.** The approval covered only Ollama and its model store. To keep everything else inside `live-demo\`, I used the official portable Python 3.12.10 package published by the Python Software Foundation on nuget.org. I checked its SHA-512 against the nuget.org catalog, unpacked it into `live-demo\tools\python-nuget\` and built `.venv` from it. I chose 3.12 over the newest 3.15.3 so that wheels exist for duckdb and pandas. `tools\` is in `.gitignore`. The venv's `pyvenv.cfg` points at `tools\python-nuget\tools`, so `tools\` must stay next to `.venv\`.
2. **Two models are in the store, not one.** `qwen3.5:9b` failed the 8 tok/s rule, so `qwen3.5:4b` was pulled as the rule says. The 9B (6.6 GB) can be removed with `ollama rm qwen3.5:9b` if Tarek does not want it for other projects. I have not removed it.
3. **`think: false` was added to `config.yaml`.** Qwen3.5 has a thinking mode. With it on, the model would spend output tokens on hidden reasoning, which would slow every step and blur the token counters. Both tabs read the same setting.
4. **The speed test prompt is 1,810 tokens by Ollama's count**, slightly above the target of about 1,500. The prompt is fixed text and has nothing to do with the demo data.

## Exact commands

From `live-demo\` in PowerShell:

```powershell
# Rebuild the venv (only if .venv is lost; tools\python-nuget must exist)
& "tools\python-nuget\tools\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Speed test, 3 runs; --cold unloads the model first so run 1 is cold (added in Fixes); --model overrides config.yaml
.\.venv\Scripts\python.exe tests\speed_test.py --runs 3 --cold
.\.venv\Scripts\python.exe tests\speed_test.py --runs 3 --cold --model qwen3.5:9b

# Loopback and proxy checks (added in Fixes)
.\.venv\Scripts\python.exe -m pytest tests\test_local_client.py -v -p no:cacheprovider

# Verify the parent folder against the baseline
powershell -NoProfile -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify

# Ollama facts
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" --version
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" list
```

To make run 1 really cold, unload the model first: `Invoke-RestMethod -Method Post http://127.0.0.1:11434/api/generate -Body '{"model":"qwen3.5:4b","keep_alive":0}'`. I did this before the 4B test. The 9B test was the first load after the pull.

## Speed test output (verbatim)

### qwen3.5:9b (first model, fails the 8 tok/s rule)

```text
Ollama 0.40.21 at http://127.0.0.1:11434  model=qwen3.5:9b  options={'temperature': 0, 'seed': 42, 'num_predict': 400}  keep_alive=2h  think=False
prompt length: 9239 characters
--- run 1 ---
model (reply)            : qwen3.5:9b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 105   (eval_count)
cached prompt tokens     : 0   (prompt_eval_cached_count)
prompt eval speed        : 18.68 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 3.62 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 7.88 s / 96.90 s / 28.98 s
total_duration           : 133.81 s   wall clock 133.81 s   first token 104.82 s
done_reason              : stop
answer (first 160 chars) : The regional billing system comprises five distinct modules located in different regions: invoicing (Western), credit control (Eastern), bank reconciliation (No
raw final chunk          : {"model": "qwen3.5:9b", "created_at": "2026-12-12T11:43:34.0631962Z", "done": true, "done_reason": "stop", "total_duration": 133806926100, "load_duration": 7880093700, "prompt_eval_count": 1810, "prompt_eval_cached_count": 0, "prompt_eval_duration": 96904288000, "eval_count": 105, "eval_duration": 28977396000}
--- run 2 ---
model (reply)            : qwen3.5:9b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 105   (eval_count)
cached prompt tokens     : 1806   (prompt_eval_cached_count)
prompt eval speed        : 3,869.14 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 3.67 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 0.02 s / 0.47 s / 28.58 s
total_duration           : 29.10 s   wall clock 29.10 s   first token 0.52 s
done_reason              : stop
answer (first 160 chars) : The regional billing system comprises five distinct modules located in different regions: invoicing (Western), credit control (Eastern), bank reconciliation (No
raw final chunk          : {"model": "qwen3.5:9b", "created_at": "2026-12-12T11:44:03.1620508Z", "done": true, "done_reason": "stop", "total_duration": 29096336900, "load_duration": 15990200, "prompt_eval_count": 1810, "prompt_eval_cached_count": 1806, "prompt_eval_duration": 467804000, "eval_count": 105, "eval_duration": 28579908000}
--- run 3 ---
model (reply)            : qwen3.5:9b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 105   (eval_count)
cached prompt tokens     : 1806   (prompt_eval_cached_count)
prompt eval speed        : 4,152.54 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 3.62 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 0.36 s / 0.44 s / 29.02 s
total_duration           : 29.85 s   wall clock 29.85 s   first token 0.84 s
done_reason              : stop
answer (first 160 chars) : The regional billing system comprises five distinct modules located in different regions: invoicing (Western), credit control (Eastern), bank reconciliation (No
raw final chunk          : {"model": "qwen3.5:9b", "created_at": "2026-12-12T11:44:33.016602Z", "done": true, "done_reason": "stop", "total_duration": 29852804300, "load_duration": 359274400, "prompt_eval_count": 1810, "prompt_eval_cached_count": 1806, "prompt_eval_duration": 435878000, "eval_count": 105, "eval_duration": 29017097000}
--- /api/ps (models Ollama has loaded) ---
name=qwen3.5:9b digest=56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90 size=6.19 GB size_vram=0.00 GB params=9.0B quant=Q4_K_M context=4096 expires_at=2026-12-12T16:44:33.016602+03:00
--- summary --- generation tok/s per run: 3.62, 3.67, 3.62   min 3.62
```

### qwen3.5:4b (after the switch, also below 8 tok/s; now in config.yaml)

```text
Ollama 0.40.21 at http://127.0.0.1:11434  model=qwen3.5:4b  options={'temperature': 0, 'seed': 42, 'num_predict': 400}  keep_alive=2h  think=False
prompt length: 9239 characters
--- run 1 ---
model (reply)            : qwen3.5:4b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 145   (eval_count)
cached prompt tokens     : 0   (prompt_eval_cached_count)
prompt eval speed        : 29.89 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 4.29 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 4.33 s / 60.55 s / 33.79 s
total_duration           : 98.69 s   wall clock 98.69 s   first token 64.90 s
done_reason              : stop
answer (first 160 chars) : The regional billing system consists of five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconc
raw final chunk          : {"model": "qwen3.5:4b", "created_at": "2026-12-12T11:51:32.6746679Z", "done": true, "done_reason": "stop", "total_duration": 98687649200, "load_duration": 4326785800, "prompt_eval_count": 1810, "prompt_eval_cached_count": 0, "prompt_eval_duration": 60546685000, "eval_count": 145, "eval_duration": 33785415999}
--- run 2 ---
model (reply)            : qwen3.5:4b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 145   (eval_count)
cached prompt tokens     : 1806   (prompt_eval_cached_count)
prompt eval speed        : 3,940.20 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 4.94 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 0.03 s / 0.46 s / 29.38 s
total_duration           : 29.93 s   wall clock 29.93 s   first token 0.55 s
done_reason              : stop
answer (first 160 chars) : The regional billing system consists of five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconc
raw final chunk          : {"model": "qwen3.5:4b", "created_at": "2026-12-12T11:52:02.6073276Z", "done": true, "done_reason": "stop", "total_duration": 29927158300, "load_duration": 27331500, "prompt_eval_count": 1810, "prompt_eval_cached_count": 1806, "prompt_eval_duration": 459367000, "eval_count": 145, "eval_duration": 29380644000}
--- run 3 ---
model (reply)            : qwen3.5:4b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 145   (eval_count)
cached prompt tokens     : 1806   (prompt_eval_cached_count)
prompt eval speed        : 4,781.55 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 5.33 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 0.02 s / 0.38 s / 27.20 s
total_duration           : 27.65 s   wall clock 27.65 s   first token 0.45 s
done_reason              : stop
answer (first 160 chars) : The regional billing system consists of five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconc
raw final chunk          : {"model": "qwen3.5:4b", "created_at": "2026-12-12T11:52:30.2590257Z", "done": true, "done_reason": "stop", "total_duration": 27648496800, "load_duration": 16450600, "prompt_eval_count": 1810, "prompt_eval_cached_count": 1806, "prompt_eval_duration": 378538000, "eval_count": 145, "eval_duration": 27203397000}
--- /api/ps (models Ollama has loaded) ---
name=qwen3.5:4b digest=d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04 size=3.15 GB size_vram=0.00 GB params=4.2B quant=Q4_K_M context=4096 expires_at=2026-12-12T16:52:30.2590257+03:00
--- summary --- generation tok/s per run: 4.29, 4.94, 5.33   min 4.29
```

`/api/ps` confirms that the model Ollama loads is the one named in `config.yaml` (`qwen3.5:4b`, digest `d8b0f5e9…`). `size_vram=0.00 GB` confirms CPU-only inference.

### Ollama compute discovery (from `%LOCALAPPDATA%\Ollama\server.log`)

```text
level=INFO source=runner.go:405 msg="dropping integrated GPU; to enable, set OLLAMA_IGPU_ENABLE=1" id=0 library=Vulkan compute=0.0 name=Vulkan0 description="Intel(R) Iris(R) Xe Graphics" pci_id=""
level=INFO source=types.go:50 msg="inference compute" id=cpu library=cpu compute="" name=cpu description=cpu libdirs=ollama driver="" pci_id="" type="" total="31.7 GiB" available="11.0 GiB"
```

## Observations that matter for later steps

- **Answer time on stage.** At about 5 tok/s, a 150-token answer takes about 30 s to generate. A question that needs two or three tool steps will take longer than the 30-second cutoff in PLAN.md unless output stays short or the hardware gets faster.
- **Prompt cache.** Reading a cold prompt of 1,810 tokens takes 60 s on the 4B. When the prompt prefix is already cached (`prompt_eval_cached_count` = 1806), it takes under 0.5 s. Step 2 should put the shared part of the prompt first and the `ctx_` text after it, so that both tabs reuse the cache. `run_demo.bat` should warm both tabs, as PLAN.md already says. The cached-token counter goes into the rehearsal report.
- **Context window.** Ollama loaded both models with `context=4096`. The Tab 2 prompt (schema plus three context sheets plus tool results) may exceed that, so step 2 should set `num_ctx` in `config.yaml` (the same value for both tabs) and log it.
- Both runs at temperature 0 with seed 42 gave identical output across runs 1 to 3, which is good for repeatability.

## Baseline check (verbatim)

```text
PS> powershell -NoProfile -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify
Baseline content files: 21   Current content files: 21
MATCH: every content file in the parent folder has the same size and SHA-256 as in baseline.txt
```

The 22nd entry in `baseline.txt` is `~$Modern_Data_Platforms_v8_Mixed.pptx`, PowerPoint's lock file for the open Mixed deck. PowerPoint held it open, so it is listed with its size but not hashed.

## Speed with integrated GPU

Added 12 December 2026 after the first report, to test option 1 below.

**How it was tested.** The plan was to set `OLLAMA_IGPU_ENABLE=1` as a user environment variable and restart Ollama. Claude Code's auto-mode safety check refused the permanent change. Instead I started a second, test-only Ollama server in a terminal tab, with both variables set for that one process only:

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11435'; $env:OLLAMA_IGPU_ENABLE = '1'; & "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" serve
```

It used the same Ollama binary and the same model store. Before the test I unloaded both models from the main server on port 11434. After the test I stopped the test server. **No environment variable, setting or file outside `live-demo\` changed in this test.** The main Ollama on port 11434 is still CPU-only. The user variable `OLLAMA_IGPU_ENABLE` is not set (checked: empty).

**Log evidence (test server).** The Iris Xe is detected and every layer is offloaded:

```text
msg="inference compute" id=0 filter_id=0 library=Vulkan compute=0.0 name=Vulkan0 description="Intel(R) Iris(R) Xe Graphics" libdirs=ollama,vulkan driver=0.0 pci_id="" type=iGPU total="15.9 GiB" available="15.1 GiB"
load_tensors: offloading output layer to GPU
load_tensors: offloading 31 repeating layers to GPU
load_tensors: offloaded 33/33 layers to GPU
load_tensors:   CPU_Mapped model buffer size =   497.31 MiB
load_tensors:      Vulkan0 model buffer size =  2515.44 MiB
```

(That load was the 4B. For the 9B, `/api/ps` shows `size_vram` equal to `size`, so it was fully offloaded too.)

**Summary**

| Model | Device | Cold prompt read (tok/s) | Generation tok/s, runs 1 / 2 / 3 | Warm answer time |
| --- | --- | --- | --- | --- |
| qwen3.5:4b | CPU | 29.9 | 4.29 / 4.94 / 5.33 | 27.7 to 29.9 s |
| qwen3.5:4b | Iris Xe | 72.3 | 5.75 / 5.84 / 5.82 | 25.1 to 25.2 s |
| qwen3.5:9b | CPU | 18.7 | 3.62 / 3.67 / 3.62 | 29.1 to 29.9 s |
| qwen3.5:9b | Iris Xe | 52.8 | 2.89 / 2.78 / 2.60 | 46.6 to 50.0 s |

- The iGPU makes reading a cold prompt 2.4 to 2.8 times faster for both models.
- For the 4B it also makes generation slightly faster and steadier (5.8 tok/s against 4.3 to 5.3).
- For the 9B it makes generation **slower** (2.6 to 2.9 tok/s against 3.6).
- No model reaches 8 tok/s on either device. Following the decision, `config.yaml` stays on `qwen3.5:4b`, and `qwen3.5:9b` stays in the store.
- No instability was seen: six runs and two model loads, all with `done_reason=stop`. Outputs matched across runs.

### qwen3.5:4b on the Iris Xe (verbatim)

```text
Ollama 0.40.21 at http://127.0.0.1:11435  model=qwen3.5:4b  options={'temperature': 0, 'seed': 42, 'num_predict': 400}  keep_alive=2h  think=False
prompt length: 9239 characters
--- run 1 ---
model (reply)            : qwen3.5:4b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 145   (eval_count)
cached prompt tokens     : 0   (prompt_eval_cached_count)
prompt eval speed        : 72.25 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 5.75 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 18.94 s / 25.05 s / 25.21 s
total_duration           : 69.22 s   wall clock 69.23 s   first token 44.02 s
done_reason              : stop
answer (first 160 chars) : The regional billing system consists of five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconc
raw final chunk          : {"model": "qwen3.5:4b", "created_at": "2026-12-12T11:59:23.5784886Z", "done": true, "done_reason": "stop", "total_duration": 69223716100, "load_duration": 18943257700, "prompt_eval_count": 1810, "prompt_eval_cached_count": 0, "prompt_eval_duration": 25053254000, "eval_count": 145, "eval_duration": 25208348000}
--- run 2 ---
model (reply)            : qwen3.5:4b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 145   (eval_count)
cached prompt tokens     : 1806   (prompt_eval_cached_count)
prompt eval speed        : 7,013.06 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 5.84 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 0.01 s / 0.26 s / 24.84 s
total_duration           : 25.14 s   wall clock 25.14 s   first token 0.30 s
done_reason              : stop
answer (first 160 chars) : The regional billing system consists of five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconc
raw final chunk          : {"model": "qwen3.5:4b", "created_at": "2026-12-12T11:59:48.7192267Z", "done": true, "done_reason": "stop", "total_duration": 25138363900, "load_duration": 14499100, "prompt_eval_count": 1810, "prompt_eval_cached_count": 1806, "prompt_eval_duration": 258089999, "eval_count": 145, "eval_duration": 24840288000}
--- run 3 ---
model (reply)            : qwen3.5:4b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 145   (eval_count)
cached prompt tokens     : 1806   (prompt_eval_cached_count)
prompt eval speed        : 7,089.87 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 5.82 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 0.02 s / 0.26 s / 24.91 s
total_duration           : 25.20 s   wall clock 25.20 s   first token 0.30 s
done_reason              : stop
answer (first 160 chars) : The regional billing system consists of five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconc
raw final chunk          : {"model": "qwen3.5:4b", "created_at": "2026-12-12T12:00:13.9234714Z", "done": true, "done_reason": "stop", "total_duration": 25202059700, "load_duration": 16855300, "prompt_eval_count": 1810, "prompt_eval_cached_count": 1806, "prompt_eval_duration": 255294000, "eval_count": 145, "eval_duration": 24907064000}
--- /api/ps (models Ollama has loaded) ---
name=qwen3.5:4b digest=d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04 size=3.14 GB size_vram=3.14 GB params=4.2B quant=Q4_K_M context=4096 expires_at=2026-12-12T17:00:13.9240319+03:00
--- summary --- generation tok/s per run: 5.75, 5.84, 5.82   min 5.75
```

### qwen3.5:9b on the Iris Xe (verbatim)

```text
Ollama 0.40.21 at http://127.0.0.1:11435  model=qwen3.5:9b  options={'temperature': 0, 'seed': 42, 'num_predict': 400}  keep_alive=2h  think=False
prompt length: 9239 characters
--- run 1 ---
model (reply)            : qwen3.5:9b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 128   (eval_count)
cached prompt tokens     : 0   (prompt_eval_cached_count)
prompt eval speed        : 52.78 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 2.89 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 18.57 s / 34.29 s / 44.23 s
total_duration           : 97.11 s   wall clock 97.11 s   first token 52.88 s
done_reason              : stop
answer (first 160 chars) : The regional billing system comprises five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconcil
raw final chunk          : {"model": "qwen3.5:9b", "created_at": "2026-12-12T12:02:00.2012618Z", "done": true, "done_reason": "stop", "total_duration": 97109111500, "load_duration": 18566871100, "prompt_eval_count": 1810, "prompt_eval_cached_count": 0, "prompt_eval_duration": 34290767000, "eval_count": 128, "eval_duration": 44230052000}
--- run 2 ---
model (reply)            : qwen3.5:9b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 128   (eval_count)
cached prompt tokens     : 1806   (prompt_eval_cached_count)
prompt eval speed        : 3,867.99 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 2.78 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 0.01 s / 0.47 s / 46.03 s
total_duration           : 46.55 s   wall clock 46.55 s   first token 0.51 s
done_reason              : stop
answer (first 160 chars) : The regional billing system comprises five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconcil
raw final chunk          : {"model": "qwen3.5:9b", "created_at": "2026-12-12T12:02:46.7514242Z", "done": true, "done_reason": "stop", "total_duration": 46547889900, "load_duration": 11903900, "prompt_eval_count": 1810, "prompt_eval_cached_count": 1806, "prompt_eval_duration": 467943000, "eval_count": 128, "eval_duration": 46028061000}
--- run 3 ---
model (reply)            : qwen3.5:9b
input tokens             : 1810   (prompt_eval_count)
output tokens            : 128   (eval_count)
cached prompt tokens     : 1806   (prompt_eval_cached_count)
prompt eval speed        : 3,078.15 tok/s   (prompt_eval_count / prompt_eval_duration)
generation speed         : 2.60 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 0.05 s / 0.59 s / 49.30 s
total_duration           : 50.02 s   wall clock 50.05 s   first token 0.73 s
done_reason              : stop
answer (first 160 chars) : The regional billing system comprises five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconcil
raw final chunk          : {"model": "qwen3.5:9b", "created_at": "2026-12-12T12:03:36.7746008Z", "done": true, "done_reason": "stop", "total_duration": 50017028800, "load_duration": 46337400, "prompt_eval_count": 1810, "prompt_eval_cached_count": 1806, "prompt_eval_duration": 588015000, "eval_count": 128, "eval_duration": 49304726000}
--- /api/ps (models Ollama has loaded) ---
name=qwen3.5:9b digest=56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90 size=5.61 GB size_vram=5.61 GB params=9.0B quant=Q4_K_M context=4096 expires_at=2026-12-12T17:03:36.7746008+03:00
--- summary --- generation tok/s per run: 2.89, 2.78, 2.60   min 2.60
```

`tests\speed_test.py` gained a `--host` option for this test (no other change). Baseline re-checked after the test: `MATCH`, 21 of 21 content files.

To make the iGPU permanent for the main Ollama (the 4B gets a little faster), Tarek can set the variable himself and restart Ollama from the tray icon:

```powershell
[Environment]::SetEnvironmentVariable('OLLAMA_IGPU_ENABLE','1','User')
```

To undo it: `[Environment]::SetEnvironmentVariable('OLLAMA_IGPU_ENABLE',$null,'User')`, then restart Ollama.

## Open decision for Tarek (before step 2)

Both models are below the 8 tok/s rule on this laptop. Options, cheapest first:

1. **Turn on the Iris Xe GPU for Ollama**: tested, see "Speed with integrated GPU". The 4B reaches 5.8 tok/s, the 9B gets slower, and prompt reading is 2.4 times faster. Making it permanent is Tarek's step (command above).
2. **Performance conditions**: Windows power mode "Best performance", on AC power, with Chrome, ChatGPT and other heavy apps closed. Rerun the test.
3. **Smaller model**: `qwen3.5:2b` (2.7 GB, Apache 2.0, supports tools). Faster, but weaker at writing SQL.
4. **Another presentation laptop**, ideally with a dedicated GPU. The code does not change.
5. **Accept about 5 tok/s** and design for it: short answers, a lower `num_predict`, warmed caches, and rely on the replay fallback.

## Fixes (after audit 0: FAIL)

Codex's report was copied unchanged from `C:\Users\MuhammedSoudi\AppData\Local\Temp\RC-live-demo-audits\step-0-audit.md` to `audit\step-0-audit.md` (now `audit\archive\step-0-audit.md`). Its SHA-256 equals the original's.

### Decisions on the findings

| # | Severity | Finding | Decision | Reason |
| --- | --- | --- | --- | --- |
| 1 | High | `speed_test.py` fails under an inherited SOCKS proxy; `--host` accepts non-loopback addresses | **ACCEPT** | Reproduced: `ImportError: Using SOCKS proxy, but the 'socksio' package is not installed`. A localhost call must never depend on proxy settings, and the demo must never talk to another machine |
| 2 | Medium | Prompt is 1,810 tokens; PLAN.md says 1,500 | **ACCEPT** | Calibrated to 25 notes. Ollama now reports 1,515 prompt tokens |
| 3 | Medium | The warm "prompt eval speed" divides cached tokens by the uncached time, which inflates it to thousands of tok/s | **ACCEPT** | Correct. The speed now uses uncached tokens only, and the uncached count is printed on its own line |
| 4 | Medium | Notes give no reproducible expected NuGet digest | **ACCEPT** | Catalog URL, expected value, computed value and signature check are recorded below |
| 5 | Medium, before live release | Ollama reports `Ollama cloud disabled: false`; offline operation is not yet proven | **ACCEPT, deferred to steps 4 and 5** | Nothing in step 0 calls the cloud. The fix belongs in `run_demo.bat`: start Ollama with `OLLAMA_NO_CLOUD=1` set for that process only, with no permanent setting. Step 4 already requires an end-to-end test with the network off. Recorded here so step 5 cannot miss it |

### Changes

- `tests\speed_test.py`
  - **Proxy:** all Ollama calls go through `local_client()`. It is an `httpx.Client` with `trust_env=False`, so `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` and `NO_PROXY` are ignored.
  - **Loopback:** `require_loopback()` refuses any host that is not `localhost` or a loopback IP (127.0.0.0/8, ::1). `0.0.0.0` and names like `127.0.0.1.example.com` are also refused.
  - **Prompt size:** `NOTE_COUNT = 25` (was 30).
  - **Prompt speed:** now `(prompt_eval_count − prompt_eval_cached_count) / prompt_eval_duration`, with the uncached count printed.
  - **Cold start:** new `--cold` flag that unloads the model before run 1, so the documented command always measures a cold start.
- `tests\test_local_client.py` (new): 12 tests for the loopback rule and the proxy rule, including one that shows a default `httpx.Client` fails under the same proxy.
- **Rule for all later app code** (`app\server.py` and the rest): every call to Ollama uses an `httpx` client with `trust_env=False` and a loopback-only base URL. The server binds to 127.0.0.1. Step 3's audit already checks the binding.
- No change to `config.yaml`, `requirements.txt`, the venv, Ollama or anything outside `live-demo\`.

### Portable Python: what is verified and what cannot be

| Check | Result |
| --- | --- |
| NuGet catalog entry (HTTPS, api.nuget.org) | `https://api.nuget.org/v3/catalog0/data/2025.04.08.14.01.15/python.3.12.10.json`, authors "Python Software Foundation", SHA512 `u9pNz2iKlCEbYtUJaKkbOPMF0LjR7NkCafdKhvigpPzrt8oWKgdTpHaR6z3wyWQAm9PYGUxv0Zr66NX9AeHMDw==` |
| The same value in hex | `BBDA4DCF688A94211B62D50968A91B38F305D0B8D1ECD90269F74A86F8A0A4FCEBB7CA162A0753A47691EB3DF0C964009BD3D8194C6FD19AFAE8D5FD01E1CC0F` |
| SHA-512 of `tools\dl\python.3.12.10.nupkg` | `BBDA4DCF…01E1CC0F`, identical. **Match: True.** Codex computed the same value |
| NuGet repository signature (`.signature.p7s`), checked with Windows `SignedCms` | Signer `CN=NuGet.org Repository by Microsoft`, issuer `DigiCert Trusted G4 Code Signing RSA4096 SHA384 2021 CA1`, valid 2024-02-23 to 2027-05-19. Signature math **VALID**. Certificate chain **VALID** against the Windows trust store |
| Hash inside the signature | SHA-256 `8CjkGa79OunWFK6fJefTawlG40vuIxF2w/E4+7IcXt0=`, which is `f028e419…5edd` in hex. That is the value Codex reconstructed from the unsigned archive, so the signature covers this exact package |
| python.org published value | **Not available.** python.org's 3.12.10 release page has no entry for the NuGet package (a search for "nuget" on the page finds nothing). Its hashes cover the installers and source archives only. So there is no python.org value to compare, and the trust chain is: Microsoft's NuGet.org repository signature, plus the PSF as the package author named in the catalog |
| Not verified | No author signature from the PSF itself was checked (the `.p7s` holds the repository signature). Note: 3.12.10 is the last 3.12 release with Windows binaries. Later 3.12.x releases are security fixes in source form only |

The original archive is kept at `tools\dl\python.3.12.10.nupkg`.

### Cold start, recorded honestly

Codex measured a cold run of **105.24 s** on the 4B. My cold runs were 98.69 s (1,810 tokens, CPU) and, after the fix, 71.33 s (1,515 tokens, CPU). A cold model is far beyond the 30-second stage cutoff in every measurement. Warm runs with a cached prompt take 22 to 31 s. That backs PLAN.md's rule to start `run_demo.bat` 10 minutes early and ask each tab's question once before the talk.

Generation speed on the CPU varies with what else the laptop is doing: 4.29 to 5.33 tok/s in my first run, 4.75 to 5.32 in Codex's, and 6.28 to 6.37 now. All are below 8 tok/s.

### Speed decision

On 12 December 2026 Tarek chose on a decision card: **keep `qwen3.5:4b` on this laptop and allow 60 s per answer**. Answers stay short, he narrates the live steps as they appear, the cutoff in rehearsal and on stage becomes 60 s, and the recording stays as the backup. This closes the "Open decision" above.

- `PLAN.md`: a decision paragraph was added before "Settings that keep a live demo stable". The 30-second cutoff became 60 seconds in step 6's "Done when" (now "warm model"), in step 6's audit text and in the on-stage safeguard ("If an answer takes more than 60 seconds, press R.").
- `config.yaml`: new key `stage_cutoff_seconds: 60`. `model` stays `qwen3.5:4b`.

### Rerun output (verbatim)

Run from `live-demo\` in a PowerShell process with SOCKS proxy variables set, the same condition that failed in the audit:

```text
PS> proxy env in this shell: ALL_PROXY=socks5://127.0.0.1:1080 HTTP_PROXY=socks5://127.0.0.1:1080 HTTPS_PROXY=socks5://127.0.0.1:1080
PS> .\.venv\Scripts\python.exe tests\speed_test.py --runs 3 --cold
Ollama 0.40.21 at http://127.0.0.1:11434  model=qwen3.5:4b  options={'temperature': 0, 'seed': 42, 'num_predict': 400}  keep_alive=2h  think=False  cold_start=True
prompt length: 7729 characters, 25 notes
--- run 1 ---
model (reply)            : qwen3.5:4b
input tokens             : 1515   (prompt_eval_count)
output tokens            : 138   (eval_count)
cached prompt tokens     : 0   (prompt_eval_cached_count)
uncached prompt tokens   : 1515   (prompt_eval_count - prompt_eval_cached_count)
prompt eval speed        : 36.79 tok/s   (uncached prompt tokens / prompt_eval_duration)
generation speed         : 6.33 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 8.32 s / 41.17 s / 21.80 s
total_duration           : 71.33 s   wall clock 71.33 s   first token 49.53 s
done_reason              : stop
answer (first 160 chars) : The regional billing system consists of five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconc
raw final chunk          : {"model": "qwen3.5:4b", "created_at": "2026-12-12T13:22:34.3689099Z", "done": true, "done_reason": "stop", "total_duration": 71331906800, "load_duration": 8323447900, "prompt_eval_count": 1515, "prompt_eval_cached_count": 0, "prompt_eval_duration": 41174972000, "eval_count": 138, "eval_duration": 21800686000}
--- run 2 ---
model (reply)            : qwen3.5:4b
input tokens             : 1515   (prompt_eval_count)
output tokens            : 138   (eval_count)
cached prompt tokens     : 1511   (prompt_eval_cached_count)
uncached prompt tokens   : 4   (prompt_eval_count - prompt_eval_cached_count)
prompt eval speed        : 15.45 tok/s   (uncached prompt tokens / prompt_eval_duration)
generation speed         : 6.37 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 0.30 s / 0.26 s / 21.67 s
total_duration           : 22.25 s   wall clock 22.25 s   first token 0.58 s
done_reason              : stop
answer (first 160 chars) : The regional billing system consists of five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconc
raw final chunk          : {"model": "qwen3.5:4b", "created_at": "2026-12-12T13:22:56.6218945Z", "done": true, "done_reason": "stop", "total_duration": 22250800800, "load_duration": 300084600, "prompt_eval_count": 1515, "prompt_eval_cached_count": 1511, "prompt_eval_duration": 258978000, "eval_count": 138, "eval_duration": 21671343000}
--- run 3 ---
model (reply)            : qwen3.5:4b
input tokens             : 1515   (prompt_eval_count)
output tokens            : 138   (eval_count)
cached prompt tokens     : 1511   (prompt_eval_cached_count)
uncached prompt tokens   : 4   (prompt_eval_count - prompt_eval_cached_count)
prompt eval speed        : 13.75 tok/s   (uncached prompt tokens / prompt_eval_duration)
generation speed         : 6.28 tok/s   (eval_count / eval_duration)
load / prompt / gen time : 0.01 s / 0.29 s / 21.98 s
total_duration           : 22.31 s   wall clock 22.31 s   first token 0.33 s
done_reason              : stop
answer (first 160 chars) : The regional billing system consists of five distinct modules located in different regions: Western (invoicing), Eastern (credit control), Northern (bank reconc
raw final chunk          : {"model": "qwen3.5:4b", "created_at": "2026-12-12T13:23:18.9350227Z", "done": true, "done_reason": "stop", "total_duration": 22311492900, "load_duration": 12860100, "prompt_eval_count": 1515, "prompt_eval_cached_count": 1511, "prompt_eval_duration": 290871000, "eval_count": 138, "eval_duration": 21983870000}
--- /api/ps (models Ollama has loaded) ---
name=qwen3.5:4b digest=d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04 size=3.15 GB size_vram=0.00 GB params=4.2B quant=Q4_K_M context=4096 expires_at=2026-12-12T18:23:18.9350227+03:00
--- summary --- generation tok/s per run: 6.33, 6.37, 6.28   min 6.28
```

Before the fix, the same proxy variables gave this with the old script:

```text
ImportError: Using SOCKS proxy, but the 'socksio' package is not installed. Make sure to install httpx using `pip
install httpx[socks]`.
```

Loopback and proxy tests:

```text
PS> .\.venv\Scripts\python.exe -m pytest tests\test_local_client.py -v -p no:cacheprovider
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.1:11434] PASSED [  8%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://localhost:11434] PASSED [ 16%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://[::1]:11434] PASSED [ 25%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.2:11434] PASSED [ 33%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://10.0.0.5:11434] PASSED [ 41%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://192.168.1.20:11434] PASSED [ 50%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[https://ollama.com] PASSED [ 58%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://127.0.0.1.example.com:11434] PASSED [ 66%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://0.0.0.0:11434] PASSED [ 75%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://:11434] PASSED [ 83%]
tests/test_local_client.py::test_inherited_socks_proxy_is_ignored PASSED [ 91%]
tests/test_local_client.py::test_inherited_proxy_would_break_a_default_client PASSED [100%]
============================= 12 passed in 1.20s ==============================
```

Baseline:

```text
PS> powershell -NoProfile -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify
Baseline content files: 21   Current content files: 21
MATCH: every content file in the parent folder has the same size and SHA-256 as in baseline.txt
```
