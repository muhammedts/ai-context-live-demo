PASS

# Step 0 re-audit · 12 December 2026

The benchmark and setup meet the Step 0 acceptance criteria. The first four findings are closed for the installed Ollama 0.40.21 configuration. Offline browser operation and cloud-disabled startup remain required before the live demo.

## Findings

| Severity | File and line | Issue | Fix |
| --- | --- | --- | --- |
| Medium · deferred release requirement | `audit/step-0-build.md:374`, `PLAN.md:251`, `PLAN.md:259` | The current Ollama server still logs `Ollama cloud disabled: false`. Step 4 already requires both tabs to work while disconnected. Step 5 owns the launch script, so the deferral is appropriate. | At Step 4, exercise both tabs with networking disabled and review the request log for non-loopback requests. At Step 5, ensure the Ollama process actually serving the demo starts with process-scoped `OLLAMA_NO_CLOUD=1`. Require the `Ollama cloud disabled: true` startup log, including when the default tray instance is already on the port. |
| Low · portability | `tests/speed_test.py:139` and `tests/speed_test.py:145` | If a runner omits `prompt_eval_cached_count`, the display calls the cache count unavailable but computes prompt speed as if the cache count were zero. Ollama 0.40.21 supplied the field in all three runs. | If either prompt counter is absent, show processed token count and prompt throughput as unavailable. Add a test for a final chunk without the cache counter if other runner versions are supported. |

## What I ran and verified

| Original finding | Re-audit result |
| --- | --- |
| 1. Proxy handling and loopback | From `live-demo`, ran `.\.venv\Scripts\python.exe -B tests\speed_test.py --runs 3 --cold` with the inherited proxy environment intact, including a SOCKS `ALL_PROXY`. Exit 0. All benchmark Ollama requests use the one client with `trust_env=False`. The CLI rejected `--host http://example.invalid:11434` with exit 1 before making a request. `.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider tests\test_local_client.py -q` passed all 12 tests, including the proxy regression. |
| 2. Prompt size | Ollama reported 1,515 input tokens and 138 output tokens in each raw final response. Input is within the requested 1,400–1,600 range. The script sends a fresh message list each run and takes the token counts from the response. |
| 3. Prompt and generation speed | Independently recomputed rates from Ollama's raw final responses. The cold run processed all 1,515 input tokens. Each warm run processed four and read 1,511 from cache. Cached and processed counts print separately, and only the processed tokens enter prompt throughput. Generation uses output count divided by generation duration. |
| 4. Portable Python provenance | Computed SHA-512 of the saved `.nupkg` and matched it to the Base64 catalog value recorded at `audit/step-0-build.md:392`. Verified the CMS signature, matched its certificate SHA-256 to Microsoft's published NuGet.org signing fingerprint, and verified the Windows code-signing chain with downloads and revocation checks disabled. Reconstructed the unsigned archive and matched its SHA-256 to the hash in the signed content. All 1,322 packaged tool files matched the extracted runtime. `.venv\pyvenv.cfg` and `--version` confirmed Python 3.12.10 under project-local `tools\`, which `.gitignore` covers. |
| 5. Cloud-off | Appropriately deferred to Steps 4 and 5. The Step 0 benchmark contacted `127.0.0.1:11434` and ran the installed local model. The active server log still shows that cloud features are enabled. |

### Independent timing versus the build notes

| Run | Input | Cached | Processed | Audit prompt tok/s | Audit generation tok/s | Build generation tok/s | Audit wall s | Build wall s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cold | 1,515 | 0 | 1,515 | 33.40 | 4.79 | 6.33 | 83.52 | 71.33 |
| Warm 1 | 1,515 | 1,511 | 4 | 12.35 | 5.07 | 6.37 | 27.87 | 22.25 |
| Warm 2 | 1,515 | 1,511 | 4 | 10.24 | 5.63 | 6.28 | 24.97 | 22.31 |

Model and counts matched the build notes. The audit ran slower on all three passes. The smaller-model retest required by `PLAN.md:215` is complete. Keep the slower observed timings for planning. The cold result exceeds the stage cutoff, so warm up both actual demo questions before speaking. Step 6 still has to show that the full warm-model workflow meets the 60-second cutoff.

### Setup scope and hard rules

- `/api/ps` loaded `qwen3.5:4b`, the configured tag, with digest `d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04` and 0 GB VRAM. The local `/api/show` license and Ollama tag page both show Apache-2.0, which permits this use. The build notes record RAM, CPU and GPU.
- Every one of the 31 `requirements.txt` entries uses an exact version pin and matched the installed version. `pip check --disable-pip-version-check` passed.
- The checked Ollama install directory and model manifests are in the approved default user locations. There is no process, user or machine setting for `OLLAMA_IGPU_ENABLE`, `OLLAMA_VULKAN`, `OLLAMA_HOST`, `OLLAMA_MODELS` or `OLLAMA_NO_CLOUD` in the inspected environment. The main runner was CPU-only and the test port `11435` did not respond to a localhost probe.
- Independently enumerated and SHA-256 hashed every content file under the parent event folder outside `live-demo`. All 21 paths, sizes and digests matched in both directions. The baseline records a transient PowerPoint lock file and it was absent at audit time. The supplied `tests\parent_hashes.ps1 -Mode verify` independently returned `MATCH`. Baseline SHA-256: `48ADF10D2B1DE1796ED57F1BDB6B8E49E697822959342F81574D7C9E3DDCBB08`.
- The benchmark prompt uses synthetic notes, and its answer preview and counters come from Ollama. `config.yaml:14` defines one shared `think: false` setting and the benchmark sent it. The tab UI and SQL path are not implemented at Step 0. Tab parity, the `ctx_`-only difference and read-only SQL must be checked when those paths exist.

## What I could not verify

- The NuGet catalog endpoint was inaccessible from the audit environment. I independently matched the archive to the value recorded in the notes and independently verified the package against the published repository signer. I did not refresh the catalog entry or check live certificate revocation or a separate Python Software Foundation author signature.
- The parent baseline covers the event folder. There is no before-state snapshot of the entire machine. The audit confirms the parent folder and the targeted prerequisite and iGPU checks above. It cannot rule out unrelated historical filesystem or registry changes elsewhere.
- Full network-disconnected operation and cloud-off startup remain Step 4 and Step 5 checks. Production timing remains a Step 6 check.

## References

- [Microsoft's NuGet.org signing certificate announcement](https://devblogs.microsoft.com/dotnet/the-nuget-org-repository-signing-certificate-will-be-updated-as-soon-as-april-8th-2024/)
- [NuGet Python 3.12.10 package](https://www.nuget.org/packages/python/3.12.10)
- [Ollama local-only mode](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)
- [Ollama Qwen3.5 4B model and license](https://ollama.com/library/qwen3.5:4b)

