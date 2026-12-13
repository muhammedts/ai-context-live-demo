<#
Outbound-connection watcher (steps 2-3 audit follow-up).

Samples every TCP connection on this laptop every 0.5 s and writes each NEW
(process, remote address, remote port) whose remote address is not loopback to a CSV,
with the process name, its command line and its parent process. Run it in the
background while something else runs, then stop it by creating the stop file.

    powershell -File tests\net_watch.ps1 -Out audit\net-watch-model.csv -Stop $env:TEMP\stop-net-watch

It reads connection tables only; it changes nothing.
#>
param(
    [Parameter(Mandatory = $true)][string]$Out,
    [Parameter(Mandatory = $true)][string]$Stop,
    [double]$IntervalSeconds = 0.5
)
$ErrorActionPreference = 'SilentlyContinue'
$seen = @{}
$rows = New-Object System.Collections.Generic.List[object]
$started = Get-Date
function Test-Loopback($a) { return ($a -eq '127.0.0.1' -or $a -eq '::1' -or $a -like '127.*' -or $a -eq '0.0.0.0' -or $a -eq '::') }
while (-not (Test-Path $Stop)) {
    foreach ($c in Get-NetTCPConnection) {
        if (Test-Loopback $c.RemoteAddress) { continue }
        $key = "$($c.OwningProcess)|$($c.RemoteAddress)|$($c.RemotePort)"
        if ($seen.ContainsKey($key)) { continue }
        $seen[$key] = $true
        $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($c.OwningProcess)"
        $parent = if ($p) { Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)" } else { $null }
        $rows.Add([pscustomobject]@{
            first_seen   = (Get-Date).ToString('HH:mm:ss.fff')
            seconds      = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
            pid          = $c.OwningProcess
            process      = if ($p) { $p.Name } else { '?' }
            parent       = if ($parent) { "$($parent.Name) ($($parent.ProcessId))" } else { '' }
            state        = "$($c.State)"
            remote       = "$($c.RemoteAddress):$($c.RemotePort)"
            command_line = if ($p -and $p.CommandLine) { $p.CommandLine.Substring(0, [math]::Min(160, $p.CommandLine.Length)) } else { '' }
        })
    }
    Start-Sleep -Milliseconds ([int]($IntervalSeconds * 1000))
}
$rows | Export-Csv -NoTypeInformation -Encoding UTF8 $Out
Remove-Item $Stop -Force
