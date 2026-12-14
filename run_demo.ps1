# run_demo.ps1: the one-click start behind run_demo.bat (step 5).
#
#   run_demo.bat            start everything (or reuse what already runs) and open the page
#   run_demo.bat -Stop      stop the Ollama and the app that run_demo started
#
# What it does, in order:
#  1. Ollama, for this demo only, with cloud features off: OLLAMA_NO_CLOUD=1 is set inside this
#     script's own process and passed to the "ollama serve" it starts. Nothing system-wide changes.
#     The proof is that serving process's own log line "Ollama cloud disabled: true".
#     It never serves live questions from an Ollama it cannot prove cloud-off: if the main port is
#     taken (the tray Ollama, or anything else), the demo's own Ollama runs on the demo port instead
#     (config port + 1, 11435), and the tray is left alone unless you answer "y" to close it.
#     If cloud-off still cannot be proven, the app starts REPLAY ONLY (recorded runs, no live answers).
#  2. The app (python -m app.server) on 127.0.0.1, in its own minimized window, pointed at that Ollama.
#  3. Opens the page at once: recorded runs (R) work immediately; the header shows "Model loading".
#  4. Warm-up: the model is loaded for 2 hours and both modes' prompts are processed once
#     (python -m app.warm); the header turns to "Model ready" when live answers are ready.
#     Both times are printed: "page ready" and "live answers ready".
# Run it twice in a row: what already runs and belongs to the demo is reused, never started twice.
# Logs and timings go to runs\ (not in Git).

param(
    [int]$OllamaPort = 0,           # default: the port in config.yaml ollama_host
    [int]$DemoOllamaPort = 0,       # used when $OllamaPort is taken (default: $OllamaPort + 1)
    [int]$AppPort = 0,              # default: config.yaml port
    [ValidateSet('ask', 'yes', 'no')]
    [string]$StopTrayOllama = 'ask',
    [switch]$NoWarm,
    [switch]$NoBrowser,
    [switch]$Stop,
    [switch]$TestCloudUnproven,     # test only: act as if no Ollama log had the cloud-off line (new or reused): checks replay-only
    [string]$ReplayDir = ''         # test only: another folder of recordings (default replay\)
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Root   # python -m app.* resolves the app package from here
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

# ---- settings from config.yaml, read by the app's own loader (python -m app.server --print-config)
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $Python)) { Stop-WithError "The Python environment is missing ($Python). See README, Requirements." }
$cfgJson = & $Python -B -m app.server --print-config
if ($LASTEXITCODE -ne 0 -or -not $cfgJson) { Stop-WithError 'config.yaml could not be read (python -m app.server --print-config failed).' }
$Cfg = $cfgJson | ConvertFrom-Json
if ($OllamaPort -eq 0) { $OllamaPort = [int]$Cfg.ollama_port }
if ($AppPort -eq 0) { $AppPort = [int]$Cfg.port }
$Model = [string]$Cfg.model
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
function Test-PortOpen([int]$port) {
    # true when something accepts connections on 127.0.0.1:$port (needs no special permission)
    $tcp = New-Object System.Net.Sockets.TcpClient
    try { $ar = $tcp.BeginConnect('127.0.0.1', $port, $null, $null); return ($ar.AsyncWaitHandle.WaitOne(500) -and $tcp.Connected) }
    catch { return $false } finally { $tcp.Close() }
}
function Get-Listener([int]$port) {
    # Who listens on the port: Get-NetTCPConnection, else netstat. When the port is open but neither
    # can name the owner (restricted session), OwningProcess is 0: callers treat that as "unknown owner".
    try {
        $c = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction Stop | Select-Object -First 1
        if ($c) { return [pscustomobject]@{ OwningProcess = [int]$c.OwningProcess; Source = 'Get-NetTCPConnection' } }
    } catch { }
    foreach ($l in (& netstat.exe -ano -p TCP 2>$null)) {
        if ($l -match "^\s*TCP\s+(?:127\.0\.0\.1|0\.0\.0\.0):$port\s+\S+\s+LISTENING\s+(\d+)\s*$") {
            return [pscustomobject]@{ OwningProcess = [int]$Matches[1]; Source = 'netstat' }
        }
    }
    if (Test-PortOpen $port) { return [pscustomobject]@{ OwningProcess = 0; Source = 'connect test (owner unknown)' } }
    return $null
}
function Get-Proc([int]$id) {
    # name, path and parent of a process; CIM first, Get-Process (no parent) when CIM is not allowed
    if ($id -le 0) { return $null }
    try { $p = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction Stop; if ($p) { return $p } } catch { }
    $g = Get-Process -Id $id -ErrorAction SilentlyContinue
    if ($g) { return [pscustomobject]@{ ProcessId = $g.Id; Name = "$($g.ProcessName).exe"; ExecutablePath = $g.Path; ParentProcessId = 0 } }
    return $null
}
function Test-LeftoverDemoApp($proc) {
    # True only when the process is verifiably this folder's own app: a python.exe whose command line runs
    # "-m app.server" and whose program or command line is inside this folder (e.g. an app left running
    # by hand or by a check). Without a readable command line it is not verifiable: false.
    if (-not $proc -or -not ($proc.Name -ieq 'python.exe' -or $proc.Name -ieq 'pythonw.exe')) { return $false }
    $cmd = "$($proc.CommandLine)"
    if ($cmd -notmatch '(^|\s)-m\s+app\.server(\s|$)') { return $false }
    $inRoot = ("$($proc.ExecutablePath)" -like "$Root\*") -or ($cmd -like "*$Root\*")
    if (-not $inRoot -and $proc.ProcessId) {
        # .venv\Scripts\python.exe is a launcher that starts the base python; check the launcher too
        $par = Get-Proc $proc.ParentProcessId
        $inRoot = $par -and ("$($par.ExecutablePath)" -like "$Root\*") -and ("$($par.CommandLine)" -match '-m\s+app\.server')
    }
    return [bool]$inRoot
}
function Get-ListenLine([string]$log, [int]$port) {
    # Ollama logs 'Listening on 127.0.0.1:<port>' once it holds the port
    if ($log -and (Test-Path $log)) { return [bool](Select-String -Path $log -SimpleMatch "Listening on 127.0.0.1:$port" -Quiet) }
    return $false
}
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
    Get-ChildItem -Path $Runs -Filter 'warm-state-*.json' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
    exit 0
}

Write-Step "run_demo: model $Model, Ollama $OllamaUrl, app $AppUrl"
if (-not (Test-Path $OllamaExe)) { Stop-WithError 'Ollama is not installed (ollama.exe not found).' }

$state = Read-State
$newState = [ordered]@{ ollama = $null; app = $null }
if ($DemoOllamaPort -eq 0) { $DemoOllamaPort = $OllamaPort + 1 }

# A warm-up record from an earlier start says nothing about this start's Ollama (Astra review A9).
Get-ChildItem -Path $Runs -Filter 'warm-state-*.json' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue

# ================================================================ 1. Ollama, cloud features off
$cloud = $null          # the proof line, or $null when not proven
$serving = $null        # the port of the Ollama the app will use

# 1a. the demo's own Ollama from an earlier run: reuse it when it is still the same process, still
#     holds its port (owner check, or its own "Listening on" line when the owner cannot be read)
#     and its log proves cloud-off. Never start a second one.
$prev = if ($state) { $state.ollama } else { $null }
if ($prev -and $prev.started_by_run_demo -and (Test-SameProcess $prev.pid $prev.created)) {
    $l = Get-Listener ([int]$prev.port)
    $owns = $l -and (($l.OwningProcess -eq $prev.pid) -or ($l.OwningProcess -eq 0 -and (Get-ListenLine $prev.log ([int]$prev.port))))
    $line = Get-CloudLine $prev.log
    if ($TestCloudUnproven) { $line = $null; Write-Step '  (test: -TestCloudUnproven ignores the cloud-off line of the running Ollama too)' }
    if ($owns -and $line -eq 'Ollama cloud disabled: true') {
        $serving = [int]$prev.port
        $cloud = "'$line' in $($prev.log) (pid $($prev.pid))"
        $newState.ollama = $prev
        Write-Step "Ollama: reusing the demo's own Ollama on port $serving (pid $($prev.pid)). Its log: '$line'."
    } else {
        Write-Step "Ollama: the demo's earlier Ollama (pid $($prev.pid)) is running but does not hold port $($prev.port) with cloud-off proven; stopping it."
        & taskkill.exe /PID $prev.pid /T /F | Out-Null
        Start-Sleep -Milliseconds 500
    }
}

# 1b. otherwise pick a free port: the main one, or the demo port when the main one is taken
if (-not $serving) {
    $port = $OllamaPort
    $l = Get-Listener $port
    if ($l) {
        $proc = Get-Proc $l.OwningProcess
        $parent = if ($proc -and $proc.ParentProcessId) { Get-Proc $proc.ParentProcessId } else { $null }
        $isOllama = $proc -and ($proc.Name -ieq 'ollama.exe')
        $byApp = ($parent -and $parent.Name -ieq 'ollama app.exe') -or ($isOllama -and -not $parent -and (Get-Process 'ollama app' -ErrorAction SilentlyContinue))
        $who = if ($byApp) { 'the Ollama app (tray icon)' } elseif ($isOllama) { 'another Ollama' } elseif ($proc) { $proc.Name } else { "an unknown program ($($l.Source))" }
        Write-Step "Ollama: port $port is already used by $who$(if ($proc) { " (pid $($proc.ProcessId))" })."
        $answer = 'no'
        if ($byApp -and $StopTrayOllama -eq 'yes') { $answer = 'yes' }
        elseif ($byApp -and $StopTrayOllama -eq 'ask' -and -not ([Console]::IsInputRedirected -or -not [Environment]::UserInteractive)) {
            $reply = Read-Host "  Close the tray Ollama so the demo uses port $($port)? If not, the demo uses port $($DemoOllamaPort) and the tray stays. [y/N]"
            if ($reply -match '^(y|yes)$') { $answer = 'yes' }
        }
        if ($answer -eq 'yes') {
            $ollamaDir = Split-Path $OllamaExe -Parent
            foreach ($p in @($parent, $proc)) {
                if ($p -and $p.ExecutablePath -and ($p.ExecutablePath -like "$ollamaDir\*")) {
                    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
                    Write-Step "  Closed $($p.Name) (pid $($p.ProcessId))."
                }
            }
            for ($i = 0; $i -lt 40 -and (Get-Listener $port); $i++) { Start-Sleep -Milliseconds 250 }
            if (Get-Listener $port) { Stop-WithError "Port $port is still in use after closing the tray Ollama." }
        } else {
            Write-Step "  Leaving it alone; the demo's own Ollama uses port $DemoOllamaPort."
            $port = $DemoOllamaPort
            $l2 = Get-Listener $port
            if ($l2) {
                $p2 = Get-Proc $l2.OwningProcess
                $n2 = if ($p2) { "$($p2.Name) (pid $($p2.ProcessId))" } else { "an unknown program ($($l2.Source))" }
                Stop-WithError "Port $port is also in use, by $n2, and run_demo did not start it. Close it (or run_demo.bat -Stop), then run again."
            }
        }
    }

    # 1c. start it, and check the child itself serves the port with cloud features off
    $errLog = Join-Path $Runs "ollama-demo-$Stamp.log"
    $outLog = Join-Path $Runs "ollama-demo-$Stamp.out.log"
    # These variables exist only in this script's process and the Ollama it starts.
    $env:OLLAMA_NO_CLOUD = '1'
    $env:OLLAMA_HOST = "127.0.0.1:$port"
    $env:OLLAMA_KEEP_ALIVE = '2h'
    # Ollama drops the Iris Xe iGPU and runs on the CPU anyway; skipping the Vulkan probe saves the
    # 2 to 6 minutes its GPU discovery took on this laptop. Inference is the same (CPU) either way.
    $env:OLLAMA_VULKAN = '0'
    $p = Start-Process -FilePath $OllamaExe -ArgumentList 'serve' -WindowStyle Hidden -PassThru `
        -RedirectStandardError $errLog -RedirectStandardOutput $outLog
    Write-Step "Ollama: started the demo's own Ollama (pid $($p.Id)) on port $port with OLLAMA_NO_CLOUD=1, log $errLog"
    $up = $false
    for ($i = 0; $i -lt 120; $i++) {
        if ($p.HasExited) { break }
        if ((Get-ListenLine $errLog $port) -and (Get-Url "http://127.0.0.1:$port/api/version")) { $up = $true; break }
        Start-Sleep -Milliseconds 250
    }
    if (-not $up -or $p.HasExited) {
        $tail = if (Test-Path $errLog) { (Get-Content $errLog -Tail 3) -join ' | ' } else { '' }
        if (-not $p.HasExited) { & taskkill.exe /PID $p.Id /T /F | Out-Null }
        Stop-WithError "The demo's Ollama did not take port $port. Its log ends: $tail"
    }
    $l = Get-Listener $port
    if ($l -and $l.OwningProcess -ne 0 -and $l.OwningProcess -ne $p.Id) {
        & taskkill.exe /PID $p.Id /T /F | Out-Null
        Stop-WithError "Port $port is held by pid $($l.OwningProcess), not by the Ollama run_demo started."
    }
    $line = $null
    for ($i = 0; $i -lt 20 -and -not $line; $i++) { $line = Get-CloudLine $errLog; if (-not $line) { Start-Sleep -Milliseconds 250 } }
    Write-Step "Ollama: up on port $port. Its log says '$line'."
    if ($TestCloudUnproven) { $line = $null; Write-Step '  (test: -TestCloudUnproven ignores the cloud-off line)' }
    if ($line -eq 'Ollama cloud disabled: true') { $cloud = "'$line' in $errLog (pid $($p.Id))" }
    $serving = $port
    $newState.ollama = [ordered]@{ pid = $p.Id; created = $p.StartTime.ToString('o'); port = $port; log = $errLog; started_by_run_demo = $true }
}
$OllamaUrl = "http://127.0.0.1:$serving"
$replayOnly = if ($cloud) { '' } else { 'cloud-off could not be proven for the Ollama on port ' + $serving }
if ($replayOnly) {
    Write-Step "LIVE ANSWERS OFF: $replayOnly. The app starts replay-only: R plays recorded runs; no question goes to a model."
    if ($newState.ollama -and $newState.ollama.started_by_run_demo) {
        & taskkill.exe /PID $newState.ollama.pid /T /F | Out-Null     # not proven, so not kept running
        Write-Step "  Stopped the Ollama it started (pid $($newState.ollama.pid))."
        $newState.ollama = $null
    }
} else {
    $tags = Get-Url "$OllamaUrl/api/tags"
    if (-not $tags -or $tags.body -notmatch [regex]::Escape("`"$Model`"")) {
        Stop-WithError "The model $Model is not in this Ollama. Pull it once with internet: ollama pull $Model"
    }
}

# ================================================================ 2. the app
$want = [ordered]@{ ollama = $OllamaUrl; replay_only = $replayOnly; replay_dir = $ReplayDir }
$appListener = Get-Listener $AppPort
if ($appListener) {
    $prevApp = if ($state) { $state.app } else { $null }
    $appProc = Get-Proc $appListener.OwningProcess
    $ours = $prevApp -and $prevApp.started_by_run_demo -and (Test-SameProcess $prevApp.pid $prevApp.created) -and
            (($appListener.OwningProcess -eq 0) -or ($prevApp.pid -eq $appListener.OwningProcess) -or ($appProc -and $prevApp.pid -eq $appProc.ParentProcessId))
    if ($ours -and $prevApp.ollama -eq $want.ollama -and "$($prevApp.replay_only)" -eq $want.replay_only -and "$($prevApp.replay_dir)" -eq $want.replay_dir) {
        Write-Step "App: reusing the demo's app on $AppUrl (pid $($prevApp.pid))."
        $newState.app = $prevApp
    } elseif ($ours) {
        Write-Step "App: the demo's app (pid $($prevApp.pid)) uses another Ollama or mode; restarting it."
        & taskkill.exe /PID $prevApp.pid /T /F | Out-Null
        for ($i = 0; $i -lt 40 -and (Get-Listener $AppPort); $i++) { Start-Sleep -Milliseconds 250 }
        $appListener = $null
    } elseif (Test-LeftoverDemoApp $appProc) {
        # This folder's own app.server, started by hand or by a check, not by run_demo: offer to stop it.
        Write-Step "App: port $AppPort is used by a leftover demo app from this folder (pid $($appProc.ProcessId)), not started by run_demo."
        $stopIt = $true
        if (-not ([Console]::IsInputRedirected -or -not [Environment]::UserInteractive)) {
            $reply = Read-Host "  Stop the leftover demo app and continue? [Y/n]"
            if ($reply -match '^(n|no)$') { $stopIt = $false }
        }
        if (-not $stopIt) { Stop-WithError "Port $AppPort is still used by the leftover demo app (pid $($appProc.ProcessId)). Close it, then run again." }
        & taskkill.exe /PID $appProc.ProcessId /T /F | Out-Null
        for ($i = 0; $i -lt 40 -and (Get-Listener $AppPort); $i++) { Start-Sleep -Milliseconds 250 }
        if (Get-Listener $AppPort) { Stop-WithError "Port $AppPort is still in use after stopping the leftover demo app." }
        Write-Step "  Stopped the leftover demo app (pid $($appProc.ProcessId))."
        $appListener = $null
    } else {
        $name = if ($appProc) { "$($appProc.Name) (pid $($appProc.ProcessId))" } else { "an unknown program ($($appListener.Source))" }
        Stop-WithError "Port $AppPort is used by $name, which run_demo did not start (its Ollama is not proven cloud-off). Close it, then run again."
    }
}
if (-not $newState.app) {
    $appLog = Join-Path $Runs "app-$Stamp.log"
    $appOut = Join-Path $Runs "app-$Stamp.out.log"
    $appArgs = @('-B', '-m', 'app.server', '--port', "$AppPort", '--ollama-host', $OllamaUrl)
    if ($replayOnly) { $appArgs += @('--replay-only', "`"$replayOnly`"") }
    if ($ReplayDir) { $appArgs += @('--replay-dir', "`"$ReplayDir`"") }
    $p = Start-Process -FilePath $Python -WorkingDirectory $Root -WindowStyle Minimized -PassThru `
        -ArgumentList $appArgs -RedirectStandardError $appLog -RedirectStandardOutput $appOut
    $ok = $false
    for ($i = 0; $i -lt 240; $i++) {
        $wb = Get-Url "$AppUrl/workbook"
        if ($wb -and $wb.code -eq 200) { $ok = $true; break }
        if ($p.HasExited) { break }
        Start-Sleep -Milliseconds 250
    }
    if (-not $ok) { Stop-WithError "The app did not start. See $appLog" }
    Write-Step "App: started on $AppUrl (pid $($p.Id)), log $appLog"
    $newState.app = [ordered]@{ pid = $p.Id; created = $p.StartTime.ToString('o'); port = $AppPort; log = $appLog;
                                ollama = $want.ollama; replay_only = $want.replay_only; replay_dir = $want.replay_dir; started_by_run_demo = $true }
}
$newState | ConvertTo-Json | Set-Content -Path $StateFile -Encoding UTF8

# ================================================================ 3. the page, at once
# PAGE READY needs the page served AND replay ready: one current, seal-verified recording per preset
# question per mode (the server checks seals, model, config, workbook and prompt). Otherwise the
# page is up but the fallback is not, and that is said plainly (also in the page header).
if (-not $NoBrowser) { Start-Process "$AppUrl/" }
$rec = Get-Url "$AppUrl/recorded"
$replayReady = $false
$replayState = 'the recording index could not be read'
if ($rec -and $rec.code -eq 200) {
    try {
        $cov = ($rec.body | ConvertFrom-Json).coverage
        $replayState = "$($cov.ready) of $($cov.expected) recordings on the server, $($cov.pinned) pinned; the page header shows how many the browser has loaded"
        $replayReady = ($cov.expected -gt 0) -and ($cov.ready -eq $cov.expected) -and (-not $cov.error)
        if ($cov.error) { $replayState += " ($($cov.error))" }
        if ($cov.invalid) {
            $replayState += ' (skipped unreadable: ' + (($cov.invalid | ForEach-Object { "$($_.id): $($_.reason)" }) -join '; ') + ')'
        }
        if (-not $replayReady -and $cov.missing) {
            $replayState += ' (missing: ' + (($cov.missing | ForEach-Object { "$($_.mode): $($_.question)" }) -join '; ') + ')'
        }
    } catch { $replayState = 'the recording index could not be read' }
}
$pageReady = [math]::Round(((Get-Date) - $T0).TotalSeconds, 1)
if ($replayReady) {
    Write-Step "PAGE READY in $pageReady s: $AppUrl/ (F11 for full screen). Replay ready: $replayState."
} else {
    Write-Step "PAGE UP, REPLAY NOT READY in $pageReady s: $AppUrl/. Replay: $replayState. R may play nothing; record the missing runs (ask each preset once in each mode)."
}

# ================================================================ 4. warm-up: live answers
$liveReady = $null
if ($replayOnly) {
    Write-Step 'Live answers: OFF (replay only, see above).'
} elseif (-not $NoWarm) {
    Write-Step 'Warm-up: loading the model and both prompts; the page says "Model loading" until it is done...'
    & $Python -B -m app.warm --ollama-host $OllamaUrl | ForEach-Object { Write-Step "  $_" }
    $warmExit = $LASTEXITCODE
    $health = Get-Url "$AppUrl/health"
    $isWarm = $false
    if ($health -and $health.code -eq 200) { try { $isWarm = [bool](($health.body | ConvertFrom-Json).warmed) } catch { } }
    if ($isWarm -and $warmExit -eq 0) {
        $liveReady = [math]::Round(((Get-Date) - $T0).TotalSeconds, 1)
        Write-Step "LIVE ANSWERS READY in $liveReady s (page header: Model ready)."
    } elseif ($health -and $health.code -eq 200) {
        Write-Step "Live answers: the model is loaded but the warm-up did not complete (page header: Model loaded). A first answer will be slower."
    } else {
        Write-Step ("Live answers: not ready: " + $(if ($health) { $health.body } else { 'no answer from the app' }))
    }
}
Write-Step ("Cloud features: " + $(if ($cloud) { "PROVEN: $cloud" } else { 'NOT proven, so live answers are off' }))
Write-Step "Done. $(if ($replayReady) { "Page ready $pageReady s" } else { "Page up $pageReady s, REPLAY NOT READY ($replayState)" }); live answers ready $(if ($liveReady) { "$liveReady s" } else { 'no' }). Summary: $Summary"
exit 0
