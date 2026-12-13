FAIL

# Step 0 audit: setup and speed test

Audited 12 December 2026 on the conference laptop against `PLAN.md:199–216` and `audit/step-0-build.md`. The documented speed-test command failed in the audit session before inference. The same script produced real model telemetry when run with process-local proxy variables cleared for its loopback connection. The smaller-model decision was reproduced.

| Severity | File and line | Issue | How to fix |
|---|---|---|---|
| High | `tests/speed_test.py:161–172`; `audit/step-0-build.md:73–75`; `PLAN.md:212` | The documented command fails before contacting Ollama when the process inherits a SOCKS proxy. HTTPX tries to initialize the proxy and raises an `ImportError` for `socksio`, despite the configured loopback URL. The CLI also accepts a non-loopback `--host`. | Require a loopback endpoint and configure the local HTTPX client with `trust_env=False`. Rerun the documented command under the normal inherited environment, with no extra proxy package or desktop-wide change. |
| Medium | `PLAN.md:211`; `tests/speed_test.py:32–54`; `audit/step-0-build.md:62` | The plan calls for a 1,500-token prompt. The current fixture was consistently 1,810 input tokens, 310 tokens above the target. | Calibrate the fixture using the real configured model, or have the owner approve a revised prompt size in the plan. Preserve and record the actual count from Ollama. |
| Medium | `tests/speed_test.py:107–115, 131–133`; `audit/step-0-build.md:157, 169` | The warm `prompt eval speed` divides all prompt tokens by time spent evaluating uncached tokens. That is why a run with 1,806 of 1,810 tokens cached displays thousands of tokens per second. The output-generation speed calculation uses the proper fields. | Report warm prompt duration and cached count separately, or divide only uncached prompt tokens by their evaluation duration. |
| Medium | `audit/step-0-build.md:59`; `tools/dl/python.3.12.10.nupkg` | The build notes give no trusted expected NuGet catalog SHA-512 value, so their catalog comparison cannot be independently reproduced from the handoff. The archived package and extracted runtime passed the local byte checks below. | Record the expected digest and catalog URL, with the computed digest and comparison result. Preserve the original archive. |
| Medium · before live release | `config.yaml:3`; `PLAN.md:175–176`; local Ollama `server.log:7` | The active server is reachable on loopback and its log reports `Ollama cloud disabled=false`. This is a configuration observation. The audit observed local-model requests and did not establish that the finished demo works with outbound access unavailable. | Have the launch or rehearsal procedure ensure local-only operation and test the finished demo with the network disconnected. Preserve the authorized default install and avoid a permanent system setting change. |

### Reproduced CPU benchmarks

| Model | Build CPU generation (tok/s) | Audit CPU generation (tok/s) | Audit wall time, cold / warm / warm | Raw counts per run |
|---|---:|---:|---:|---|
| Configured `qwen3.5:4b` | 4.29 / 4.94 / 5.33 | **5.32 / 4.75 / 5.29** | 105.24 s / 30.94 s / 27.85 s | 1,810 input and 145 output; 0 / 1,806 / 1,806 cached |
| Initial `qwen3.5:9b` | 3.62 / 3.67 / 3.62 | **3.30 / 3.32 / 3.15** | 167.95 s / 32.44 s / 34.00 s | 1,810 input and 105 output; 0 / 1,806 / 1,806 cached |

All six calls returned `done_reason=stop`. Runtime token counts matched the build notes. The generation rates varied, and both models remained below 8 tok/s. Step 0’s decision rule was followed: the configuration switched from 9B to 4B and the 4B was benchmarked. The plan does not specify a second fallback when the 4B stays below 8 tok/s.

For independent arithmetic, the raw Ollama output durations were `27,267,934,000`, `30,552,412,000`, and `27,420,301,000` ns for 4B. They were `31,838,754,000`, `31,646,790,000`, and `33,332,816,000` ns for 9B.

The presenter should treat the 30-second cutoff in `PLAN.md:266–270` as a separate release gate. This synthetic benchmark cannot substitute for the three preset questions and their SQL tool loops.

### What I ran and verified

- Read the current plan, build notes, `config.yaml`, `requirements.txt`, `.gitignore`, `.venv/pyvenv.cfg`, `tests/speed_test.py`, `tests/parent_hashes.ps1`, and `audit/baseline.txt`.
- Ran the shipped `tests/speed_test.py --runs 3` in `.venv` with `-B`. The unmodified environment caused the proxy failure recorded above. Repeated it for the configured 4B and ran `tests/speed_test.py --runs 3 --model qwen3.5:9b` with proxy variables cleared only in the invoking process. Both requests used the existing `127.0.0.1:11434` service. Recomputed generation rates from Ollama’s final `eval_count` and `eval_duration`. Cold runs started with the relevant model unloaded. Afterward, unloaded the audit’s benchmark models to restore the initially unloaded state.
- Queried `/api/version`, `/api/tags`, `/api/show`, and `/api/ps` on the loopback service. Ollama reports **0.40.21**. The configured tag and loaded model were `qwen3.5:4b`, digest `d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04`. The fallback comparison used `qwen3.5:9b`, digest `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`. Local model metadata and both public entries identify **Apache 2.0**, which permits the planned conference use.
- Checked all **31 dependency pins** against `pip freeze`. No difference. `pip check` reported no broken requirements. The venv reports Python **3.12.10**, and its base interpreter resolves to `live-demo/tools/python-nuget/tools`. `.gitignore:1,8` covers `.venv/` and `tools/`. `git rev-parse` found no worktree, so there was no index to inspect.
- Independently calculated SHA-512 for `tools/dl/python.3.12.10.nupkg`: `BBDA4DCF688A94211B62D50968A91B38F305D0B8D1ECD90269F74A86F8A0A4FCEBB7CA162A0753A47691EB3DF0C964009BD3D8194C6FD19AFAE8D5FD01E1CC0F`. Compared all **1,322** extracted `tools/` files with the archive using SHA-512. All matched. Reconstructed the unsigned archive digest according to NuGet’s documented ZIP format. The independently computed SHA-256 matched the digest embedded in the signature member: `f028e419aefd3ae9d614ae9f25e7d36b0946e34bee231176c3f138fbb21c5edd`.
- Independently enumerated the parent event folder excluding `live-demo/` and checked each file’s size and SHA-256. **21 of 21 matched** `audit/baseline.txt:7–27`. No content files were added, removed, or changed. The PowerPoint `~$` lock file was present and excluded. The shipped `tests/parent_hashes.ps1 -Mode verify` also returned `MATCH`.
- Checked the visible setup footprint against `PLAN.md:201–207`. Observed Ollama’s executable in `%LOCALAPPDATA%/Programs/Ollama`, its default model store under `%USERPROFILE%/.ollama/models`, the user PATH entry, Startup shortcut, and expected Ollama data. Both model downloads were in the approved store. The observed install is the documented default **per-user** Windows installation. The plan’s approval explicitly names the default locations. No additional out-of-scope installation was identified by these checks.
- Checked `OLLAMA_IGPU_ENABLE`, `OLLAMA_VULKAN`, `OLLAMA_HOST`, and `OLLAMA_MODELS` in the visible process, user, and machine environment. No overrides were present. Port **11435** refused the loopback probe. The active server log reported CPU inference and `/api/ps` reported **0 VRAM**. These observations support that the temporary iGPU test left no persistent runtime change.
- Verified that the benchmark starts a fresh single-user-message conversation and sends `think: false` from `config.yaml:13`. The script reads token counters from Ollama’s final chunk. Its fixed synthetic prompt contains no demo answer. The build notes include the laptop’s RAM, CPU, and GPU as the plan requires.

### What I could not verify

- The catalog endpoint did not provide a retrievable reference digest. Automatic review rejected a certificate-related audit command because it could contact an unapproved external destination and expose execution metadata. I continued with offline file and embedded-digest checks. Publisher certificate trust and the claimed catalog hash comparison remain unverified.
- There was no before-install snapshot of the rest of Windows. The baseline independently verifies the parent event folder, and current-state checks corroborate the approved Ollama locations. They cannot establish a complete historical record of all changes elsewhere on the machine. CIM hardware queries were also unavailable in the audit session.
- The two tabs, their shared request path, the workbook, the SQL tool, and the offline end-to-end run belong to later steps. They were absent at this step. Equal `think: false` behavior across tabs, context isolation, enforced read-only SQL, and whole-demo offline operation remain open audit checks.
- iGPU benchmark speeds in the build notes were not independently rerun. This audit checked the absence of persistent iGPU settings and the current server state.

### References

- Ollama model listings and license: https://ollama.com/library/qwen3.5:4b and https://ollama.com/library/qwen3.5:9b. Apache license terms: https://www.apache.org/licenses/LICENSE-2.0.
- Ollama usage and Windows paths: https://docs.ollama.com/api/usage and https://docs.ollama.com/windows. Local-only operation: https://docs.ollama.com/faq.
- HTTPX proxy defaults: https://www.python-httpx.org/environment_variables/.
- NuGet package and integrity format: https://www.nuget.org/packages/python/3.12.10 and https://github.com/NuGet/Home/wiki/Package-Signatures-Technical-Details.

