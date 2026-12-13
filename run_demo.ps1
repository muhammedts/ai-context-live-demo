# run_demo.ps1: the one-click start behind run_demo.bat (step 5).
#
#   run_demo.bat            start everything (or reuse what already runs) and open the page
#   run_demo.bat -Stop      stop the Ollama and the app that run_demo started
#
# What it does, in order:
#  1. Ollama, for this demo only, with cloud features off: OLLAMA_NO_CLOUD=1 is set inside this
#     script's own process and passed to the "ollama serve" it starts. Nothing system-wide changes.
#     The proof is that serving process's own log line "Ollama cloud disabled: true".
#     If the Ollama app (tray) already serves the port, it cannot be proven cloud-off (it starts with
#     cloud features on), so the script asks to close it and start the demo's own Ollama instead.
#  2. The app (python -m app.server) on 127.0.0.1, in its own minimized window.
#  3. Warm-up: the model is loaded for 2 hours and both modes' prompts are processed once
#     (python -m app.warm), so the first question on stage is not slower than the rest.
#  4. Opens the page in the default browser.
# Run it twice in a row: everything that already runs and belongs to the demo is reused.
# Logs and timings go to runs\ (not in Git).

param(
    [int]$OllamaPort = 0,           # default: the port in config.yaml ollama_host
    [int]$AppPort = 0,              # default: config.yaml port
    [ValidateSet('ask', 'yes', 'no')]
    [string]$StopTrayOllama = 'ask',
    [switch]$NoWarm,
    [switch]$NoBrowser,
    [switch]$Stop
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Runs = Join-Path $Root 'runs'
New-Item -ItemType Directory -Force $Runs | Out-Null
$StateFile = Join-Path $Runs 'run_demo-state.json'
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$Summary = Join-Path $Runs "run_demo-$Stamp.txt"
$T0 = Get-Date

function Write-Step([string]$text) {
    $s = '{0,6:N1} s  {1}' -f ((Get-Date) - $T0).TotalSeconds, $text
    Write-Host $s
    Add-Content -Path $Summary -Value $s -Encoding UTF8
}
function Stop-WithError([string]$text) {
    Write-Step "ERROR: $text"
    exit 1
}

# ---- settings from config.yaml (the same file the app reads)
$cfgText = Get-Content (Join-Path $Root 'config.yaml') -Raw
if ($OllamaPort -eq 0) {
    if ($cfgText -match '(?m)^ollama_host:\s*http://127\.0\.0\.1:(\d+)') { $OllamaPort = [int]$Matches[1] } else { $OllamaPort = 11434 }
}
if ($AppPort -eq 0) {
    if ($cfgText -match '(?m)^port:\s*(\d+)') { $AppPort = [int]$Matches[1] } else { $AppPort = 8765 }
}
$Model = if ($cfgText -match '(?m)^model:\s*(\S+)') { $Matches[1] } else { 'qwen3.5:4b' }
$OllamaUrl = "http://127.0.0.1:$OllamaPort"
$AppUrl = "http://127.0.0.1:$AppPort"

# ---- loopback HTTP without any proxy
Add-Type -AssemblyName System.Net.Http
$handler = New-Object System.Net.Http.HttpClientHandler
$handler.UseProxy = $false
$Http = New-Object System.Net.Http.HttpClient($handler)
$Http.Timeout = [TimeSpan]::FromSeconds(5)
function Get-Url([string]$url) {
    try {
        $r = $Http.GetAsync($url).GetAwaiter().GetResult()
        return @{ code = [int]$r.StatusCode; body = $r.Content.ReadAsStringAsync().GetAwaiter().GetResult() }
    } catch { return $null }
}
function Get-Listener([int]$port) {
    Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
}
function Get-Proc([int]$id) { Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue }
function Read-State {
    if (Test-Path $StateFile) { try { return Get-Content $StateFile -Raw | ConvertFrom-Json } catch { } }
    return $null
}
function Test-SameProcess($id, $created) {
    # true when the process with this id is still the one we started (ids can be reused)
    $p = Get-Process -Id $id -ErrorAction SilentlyContinue
    return ($null -ne $p) -and ($p.StartTime.ToString('o') -eq $created)
}
function Get-CloudLine([string]$log) {
    if ($log -and (Test-Path $log)) {
        $hit = Select-String -Path $log -Pattern 'Ollama cloud disabled: (true|false)' | Select-Object -Last 1
        if ($hit) { return $hit.Matches[0].Value }
    }
    return $null
}

$Python = Join-Path $Root '.venv\Scripts\python.exe'
$OllamaExe = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
if (-not (Test-Path $OllamaExe)) {
    $cmd = Get-Command ollama.exe -ErrorAction SilentlyContinue
    if ($cmd) { $OllamaExe = $cmd.Source }
}

# ---- -Stop: stop only what run_demo started (checked by process id and start time)
if ($Stop) {
    $st = Read-State
    if (-not $st) { Write-Step 'Nothing to stop: run_demo has not started anything.'; exit 0 }
    foreach ($k in 'app', 'ollama') {
        $e = $st.$k
        if ($e -and $e.started_by_run_demo -and (Test-SameProcess $e.pid $e.created)) {
            & taskkill.exe /PID $e.pid /T /F | Out-Null   # with its children (the interpreter and SQL worker)
            Write-Step "Stopped the demo's $k (pid $($e.pid))."
        } elseif ($e) {
            Write-Step "The demo's $k (pid $($e.pid)) is not running or was not started by run_demo; left alone."
        }
    }
    Remove-Item $StateFile -Force
    exit 0
}

Write-Step "run_demo: model $Model, Ollama $OllamaUrl, app $AppUrl"
if (-not (Test-Path $Python)) { Stop-WithError "The Python environment is missing ($Python). See README, Requirements." }
if (-not (Test-Path $OllamaExe)) { Stop-WithError 'Ollama is not installed (ollama.exe not found).' }

$state = Read-State
$newState = [ordered]@{ ollama = $null; app = $null }

# ================================================================ 1. Ollama, cloud features off
$cloud = 'not proven'
$listener = Get-Listener $OllamaPort
if ($listener) {
    $proc = Get-Proc $listener.OwningProcess
    $ours = $state -and $state.ollama -and $state.ollama.started_by_run_demo -and
            ($state.ollama.pid -eq $listener.OwningProcess) -and (Test-SameProcess $state.ollama.pid $state.ollama.created)
    if ($ours) {
        $line = Get-CloudLine $state.ollama.log
        Write-Step "Ollama: reusing the demo's own Ollama (pid $($listener.OwningProcess)), started earlier by run_demo. Its log: '$line'."
        if ($line -eq 'Ollama cloud disabled: true') { $cloud = "PROVEN: '$line' in $($state.ollama.log)" }
        $newState.ollama = $state.ollama
    } elseif ($proc -and $proc.Name -ieq 'ollama.exe') {
        $parent = Get-Proc $proc.ParentProcessId
        $byApp = $parent -and ($parent.Name -ieq 'ollama app.exe')
        $appLog = Join-Path $env:LOCALAPPDATA 'Ollama\server.log'
        $line = if ($byApp) { Get-CloudLine $appLog } else { $null }
        $who = if ($byApp) { 'the Ollama app (tray icon)' } else { 'another program' }
        Write-Step "Ollama: already running on port $OllamaPort, started by $who (pid $($proc.ProcessId))."
        if ($line) { Write-Step "  Its log says: '$line'." }
        Write-Step '  The demo needs its own Ollama with cloud features off, which this one cannot prove.'
        $answer = $StopTrayOllama
        if ($answer -eq 'ask' -and ([Console]::IsInputRedirected -or -not [Environment]::UserInteractive)) {
            # Nobody can answer (run from a script or a tool): never close the tray Ollama unasked.
            Write-Step '  No one can answer the question here (no console input), so the tray Ollama stays.'
            $answer = 'no'
        }
        if ($answer -eq 'ask') {
            $reply = Read-Host '  Close it now and start the demo''s own Ollama? [y/N]'
            $answer = if ($reply -match '^(y|yes)$') { 'yes' } else { 'no' }
        }
        if ($answer -eq 'yes') {
            $ollamaDir = Split-Path $OllamaExe -Parent
            foreach ($p in @($parent, $proc)) {
                if ($p -and $p.ExecutablePath -and ($p.ExecutablePath -like "$ollamaDir\*")) {
                    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
                    Write-Step "  Closed $($p.Name) (pid $($p.ProcessId))."
                }
            }
            for ($i = 0; $i -lt 40 -and (Get-Listener $OllamaPort); $i++) { Start-Sleep -Milliseconds 250 }
            if (Get-Listener $OllamaPort) { Stop-WithError "Port $OllamaPort is still in use after closing Ollama." }
            $listener = $null
        } else {
            Write-Step '  Using it as it is. Cloud-off is NOT proven for this run.'
            $cloud = "NOT proven: using Ollama started by $who" + $(if ($line) { " ('$line')" } else { '' })
        }
    } else {
        $name = if ($proc) { $proc.Name } else { 'an unknown program' }
        Stop-WithError "Port $OllamaPort is used by $name (pid $($listener.OwningProcess)), not by Ollama. Close it, then run again."
    }
}
if (-not $listener) {
    $errLog = Join-Path $Runs "ollama-demo-$Stamp.log"
    $outLog = Join-Path $Runs "ollama-demo-$Stamp.out.log"
    # These variables exist only in this script's process and the Ollama it starts.
    $env:OLLAMA_NO_CLOUD = '1'
    $env:OLLAMA_HOST = "127.0.0.1:$OllamaPort"
    $env:OLLAMA_KEEP_ALIVE = '2h'
    # Ollama drops the Iris Xe iGPU and runs on the CPU anyway; skipping the Vulkan probe saves the
    # 2 to 6 minutes its GPU discovery took on this laptop. Inference is the same (CPU) either way.
    $env:OLLAMA_VULKAN = '0'
    $p = Start-Process -FilePath $OllamaExe -ArgumentList 'serve' -WindowStyle Hidden -PassThru `
        -RedirectStandardError $errLog -RedirectStandardOutput $outLog
    Write-Step "Ollama: started the demo's own Ollama (pid $($p.Id)) with OLLAMA_NO_CLOUD=1, log $errLog"
    $up = $false
    for ($i = 0; $i -lt 120; $i++) {
        if ((Get-Url "$OllamaUrl/api/version") -ne $null) { $up = $true; break }
        if ($p.HasExited) { break }
        Start-Sleep -Milliseconds 250
    }
    if (-not $up) { Stop-WithError "Ollama did not start. See $errLog" }
    $line = $null
    for ($i = 0; $i -lt 20 -and -not $line; $i++) { $line = Get-CloudLine $errLog; if (-not $line) { Start-Sleep -Milliseconds 250 } }
    if ($line -eq 'Ollama cloud disabled: true') { $cloud = "PROVEN: '$line' in $errLog (pid $($p.Id))" }
    else { $cloud = "NOT proven: the log of pid $($p.Id) says '$line'" }
    Write-Step "Ollama: up. Its log says '$line'."
    $newState.ollama = [ordered]@{ pid = $p.Id; created = $p.StartTime.ToString('o'); port = $OllamaPort; log = $errLog; started_by_run_demo = $true }
}
$tags = Get-Url "$OllamaUrl/api/tags"
if (-not $tags -or $tags.body -notmatch [regex]::Escape("`"$Model`"")) {
    Stop-WithError "The model $Model is not in this Ollama. Pull it once with internet: ollama pull $Model"
}

# ================================================================ 2. the app
$appListener = Get-Listener $AppPort
if ($appListener) {
    $wb = Get-Url "$AppUrl/workbook"
    if ($wb -and $wb.code -eq 200 -and $wb.body -match '"sheets"') {
        Write-Step "App: already running on $AppUrl (pid $($appListener.OwningProcess)); reusing it."
        # the venv's python.exe starts the real interpreter as a child, which owns the port
        $appProc = Get-Proc $appListener.OwningProcess
        $ours = $state -and $state.app -and $state.app.started_by_run_demo -and (($state.app.pid -eq $appListener.OwningProcess) -or ($appProc -and $state.app.pid -eq $appProc.ParentProcessId))
        if ($ours) { $newState.app = $state.app }
        else { $newState.app = [ordered]@{ pid = $appListener.OwningProcess; started_by_run_demo = $false } }
    } else {
        $proc = Get-Proc $appListener.OwningProcess
        $name = if ($proc) { $proc.Name } else { 'an unknown program' }
        Stop-WithError "Port $AppPort is used by $name (pid $($appListener.OwningProcess)), not by the demo app. Close it, then run again."
    }
} else {
    $appLog = Join-Path $Runs "app-$Stamp.log"
    $appOut = Join-Path $Runs "app-$Stamp.out.log"
    $p = Start-Process -FilePath $Python -WorkingDirectory $Root -WindowStyle Minimized -PassThru `
        -ArgumentList @('-B', '-m', 'app.server', '--port', "$AppPort", '--ollama-host', $OllamaUrl) `
        -RedirectStandardError $appLog -RedirectStandardOutput $appOut
    $ok = $false
    for ($i = 0; $i -lt 240; $i++) {
        $wb = Get-Url "$AppUrl/workbook"
        if ($wb -and $wb.code -eq 200) { $ok = $true; break }
        if ($p.HasExited) { break }
        Start-Sleep -Milliseconds 250
    }
    if (-not $ok) { Stop-WithError "The app did not start. See $appLog" }
    Write-Step "App: started on $AppUrl (pid $($p.Id)), log $appLog"
    $newState.app = [ordered]@{ pid = $p.Id; created = $p.StartTime.ToString('o'); port = $AppPort; log = $appLog; started_by_run_demo = $true }
}
$newState | ConvertTo-Json | Set-Content -Path $StateFile -Encoding UTF8

# ================================================================ 3. warm-up
if (-not $NoWarm) {
    Write-Step 'Warm-up: loading the model and both prompts (about 1 to 2 minutes when cold)...'
    & $Python -B -m app.warm --ollama-host $OllamaUrl | ForEach-Object { Write-Step "  $_" }
}
$health = Get-Url "$AppUrl/health"
$ready = $health -and $health.code -eq 200
Write-Step ("Health: " + $(if ($ready) { 'model ready' } elseif ($health) { "not ready yet: $($health.body)" } else { 'no answer' }))

# ================================================================ 4. the page
if (-not $NoBrowser) {
    Start-Process "$AppUrl/"
    Write-Step "Page opened: $AppUrl/  (press F11 for full screen)"
}
$rec = Get-Url "$AppUrl/recorded"
$current = 0
if ($rec -and $rec.code -eq 200) { $current = ([regex]::Matches($rec.body, '"current":\s*true')).Count }
Write-Step "Recorded runs ready for R: $current"
Write-Step "Cloud features: $cloud"
Write-Step "Done in $([math]::Round(((Get-Date) - $T0).TotalSeconds, 1)) s. Summary: $Summary"
exit 0
