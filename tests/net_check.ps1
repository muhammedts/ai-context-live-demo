<#
Attribute outbound connections to processes while one command runs (audit 2-3-4 follow-up).

It starts the command, follows its whole process tree (children, grandchildren, ...), and every
0.25 s reads the TCP connection table. Each NEW (process, remote address, remote port) whose
remote address is not loopback is written to a CSV with in_tree = True when the process belongs
to the command's tree. At the end it prints a per-process summary and exits with 0 when the
command's tree made no non-loopback connection, 2 when it did.

    powershell -ExecutionPolicy Bypass -File tests\net_check.ps1
    powershell -ExecutionPolicy Bypass -File tests\net_check.ps1 -Command ".\.venv\Scripts\python.exe -B tests\browser_check.py --browser edge" -Out audit\net-check-edge.csv

Default command: the full test suite. Codex (or anyone) can run this during their own run to see
which process opened a connection, instead of guessing. It reads connection and process tables
only; it changes nothing and needs no admin rights.

Limits: it samples, so a connection that opens and closes within one interval can be missed;
UDP (for example DNS) is not listed. Remote addresses and command lines are kept only for processes in the tree (other programs on the laptop are counted, not recorded).
#>
param(
    [string]$Command = '.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider',
    [string]$Out = '',
    [double]$IntervalSeconds = 0.25
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not $Out) { $Out = Join-Path $env:TEMP ("net-check-{0}.csv" -f (Get-Date -Format 'yyyyMMdd-HHmmss')) }

function Test-Loopback($a) { return ($a -eq '::1' -or $a -like '127.*' -or $a -eq '0.0.0.0' -or $a -eq '::') }

$started = Get-Date
$proc = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', $Command -WorkingDirectory $Root -NoNewWindow -PassThru
$null = $proc.Handle  # keeps the exit code readable after the process ends
$tree = @{ [int]$proc.Id = $true }
$names = @{}
$seen = @{}
$rows = New-Object System.Collections.Generic.List[object]

function Update-Tree {
    $all = Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId, Name, CommandLine
    foreach ($p in $all) { $names[[int]$p.ProcessId] = $p }
    do {
        $added = $false
        foreach ($p in $all) {
            if (-not $tree.ContainsKey([int]$p.ProcessId) -and $tree.ContainsKey([int]$p.ParentProcessId)) {
                $tree[[int]$p.ProcessId] = $true; $added = $true
            }
        }
    } while ($added)
}
function Read-Connections {
    foreach ($c in Get-NetTCPConnection -ErrorAction SilentlyContinue) {
        if (Test-Loopback $c.RemoteAddress) { continue }
        $key = "$($c.OwningProcess)|$($c.RemoteAddress)|$($c.RemotePort)"
        if ($seen.ContainsKey($key)) { continue }
        $seen[$key] = $true
        $id = [int]$c.OwningProcess
        $p = $names[$id]
        $inTree = $tree.ContainsKey($id)
        $rows.Add([pscustomobject]@{
            first_seen   = (Get-Date).ToString('HH:mm:ss.fff')
            seconds      = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
            pid          = $id
            process      = if ($p) { $p.Name } else { '?' }
            in_tree      = $inTree
            state        = "$($c.State)"
            remote       = if ($inTree) { "$($c.RemoteAddress):$($c.RemotePort)" } else { "(not kept):$($c.RemotePort)" }
            command_line = if ($inTree -and $p -and $p.CommandLine) { $p.CommandLine.Substring(0, [math]::Min(200, $p.CommandLine.Length)) } else { '(not kept: not in the command''s process tree)' }
        })
    }
}

while (-not $proc.HasExited) {
    Update-Tree
    Read-Connections
    Start-Sleep -Milliseconds ([int]($IntervalSeconds * 1000))
}
$proc.WaitForExit()
Update-Tree
Read-Connections
$rows | Export-Csv -NoTypeInformation -Encoding UTF8 $Out

$mine = @($rows | Where-Object { $_.in_tree })
Write-Host ''
Write-Host ("net_check: command exit code {0}; {1} processes in its tree; sampled every {2} s for {3:N0} s" -f `
    $proc.ExitCode, $tree.Count, $IntervalSeconds, ((Get-Date) - $started).TotalSeconds)
Write-Host ("Non-loopback TCP connections from the command's own process tree: {0}" -f $mine.Count)
$mine | ForEach-Object { Write-Host ("  {0} (pid {1}) -> {2} [{3}]" -f $_.process, $_.pid, $_.remote, $_.state) }
Write-Host 'Other processes on this laptop with non-loopback connections in the same time (not caused by the command):'
$rows | Where-Object { -not $_.in_tree } | Group-Object process | Sort-Object Count -Descending |
    ForEach-Object { Write-Host ("  {0}: {1} new connection(s)" -f $_.Name, $_.Count) }
Write-Host "CSV: $Out"
if ($mine.Count -gt 0) { exit 2 } else { exit 0 }
