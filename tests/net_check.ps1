<#
Attribute outbound connections to processes while one command runs (audit 2-3-4 follow-up).

It starts the command, follows its whole process tree (children, grandchildren, ...), and every
0.25 s reads the TCP connection table. Each NEW (process, remote address, remote port) whose
remote address is not loopback is written to a CSV with in_tree = True when the process belongs
to the command's tree. At the end it prints a per-process summary.

    powershell -ExecutionPolicy Bypass -File tests\net_check.ps1
    powershell -ExecutionPolicy Bypass -File tests\net_check.ps1 -Command ".\.venv\Scripts\python.exe -B tests\browser_check.py --browser edge" -Out audit\net-check-edge.csv
    powershell -ExecutionPolicy Bypass -File tests\net_check.ps1 -Preflight      # only check that it can observe

Default command: the full test suite. It reads connection and process tables only; it changes
nothing and needs no admin rights.

Two sources for each table, checked BEFORE the command starts (preflight):
  processes:   CIM (Win32_Process)      or, if CIM is denied, the Windows Toolhelp snapshot API
  connections: Get-NetTCPConnection     or, if that is denied, `netstat -ano`
A connection source counts only if it shows a loopback connection the script itself holds open\n(positive control). If neither source works for a table, it stops before running the command and says so: in such a
sandbox the connection check is a verification gap, not a pass or a fail.

Exit codes (the result is also printed as one line "net_check result: ..."):
  0  the command succeeded and its process tree made no non-loopback TCP connection
  2  the command's process tree made at least one non-loopback TCP connection
  3  the monitor cannot observe here (preflight failed); the command was not run
  4  the command itself failed (its exit code is printed); no connection from its tree was seen
Limits: it samples, so a connection that opens and closes within one interval can be missed;
UDP (for example DNS) is not listed. Remote addresses and command lines are kept only for
processes in the tree (other programs on the laptop are counted, not recorded).
#>
param(
    [string]$Command = '.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider',
    [string]$Out = '',
    [double]$IntervalSeconds = 0.25,
    [switch]$Preflight,
    [ValidateSet('auto', 'fallback')][string]$Source = 'auto'   # 'fallback': force Toolhelp + netstat (to test them)
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not $Out) { $Out = Join-Path $env:TEMP ("net-check-{0}.csv" -f (Get-Date -Format 'yyyyMMdd-HHmmss')) }

Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public static class NetCheckToolhelp {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct PROCESSENTRY32 {
        public uint dwSize; public uint cntUsage; public uint th32ProcessID; public IntPtr th32DefaultHeapID;
        public uint th32ModuleID; public uint cntThreads; public uint th32ParentProcessID; public int pcPriClassBase;
        public uint dwFlags; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] public string szExeFile;
    }
    [DllImport("kernel32.dll", SetLastError = true)] static extern IntPtr CreateToolhelp32Snapshot(uint flags, uint pid);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool Process32FirstW(IntPtr snap, ref PROCESSENTRY32 e);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool Process32NextW(IntPtr snap, ref PROCESSENTRY32 e);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    // returns "pid|parentPid|exeName" for every process
    public static List<string> Snapshot() {
        var list = new List<string>();
        IntPtr snap = CreateToolhelp32Snapshot(2, 0);
        if (snap == new IntPtr(-1)) throw new InvalidOperationException("Toolhelp snapshot denied (error " + Marshal.GetLastWin32Error() + ")");
        try {
            var e = new PROCESSENTRY32(); e.dwSize = (uint)Marshal.SizeOf(typeof(PROCESSENTRY32));
            if (Process32FirstW(snap, ref e)) {
                do { list.Add(e.th32ProcessID + "|" + e.th32ParentProcessID + "|" + e.szExeFile); } while (Process32NextW(snap, ref e));
            }
        } finally { CloseHandle(snap); }
        return list;
    }
}
'@

# ---- the two ways to read each table
function Get-ProcsCim {
    Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId, Name, CommandLine -ErrorAction Stop |
        ForEach-Object { [pscustomobject]@{ Id = [int]$_.ProcessId; Parent = [int]$_.ParentProcessId; Name = $_.Name; CommandLine = $_.CommandLine } }
}
function Get-ProcsToolhelp {
    [NetCheckToolhelp]::Snapshot() | ForEach-Object {
        $f = $_.Split('|', 3)
        [pscustomobject]@{ Id = [int]$f[0]; Parent = [int]$f[1]; Name = $f[2]; CommandLine = $null }
    }
}
function Get-ConnsNet {
    Get-NetTCPConnection -ErrorAction Stop | ForEach-Object {
        [pscustomobject]@{ Pid = [int]$_.OwningProcess; LocalPort = [int]$_.LocalPort; Remote = "$($_.RemoteAddress)"; Port = [int]$_.RemotePort; State = "$($_.State)" }
    }
}
function Get-ConnsNetstat {
    $lines = & netstat.exe -ano -p TCP 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $lines) { throw "netstat -ano failed (exit $LASTEXITCODE)" }
    $lines6 = & netstat.exe -ano -p TCPv6 2>$null
    foreach ($l in @($lines) + @($lines6)) {
        if ($l -match '^\s*TCP\s+(\S+)\s+(\S+)\s+(\S+)\s+(\d+)\s*$') {
            $local, $remote, $state, $id = $Matches[1], $Matches[2], $Matches[3], [int]$Matches[4]
            $i = $remote.LastIndexOf(':')
            [pscustomobject]@{ Pid = $id; LocalPort = [int]$local.Substring($local.LastIndexOf(':') + 1)
                               Remote = $remote.Substring(0, $i).Trim('[', ']'); Port = [int]$remote.Substring($i + 1); State = $state }
        }
    }
}

# ---- preflight: choose a working source for each table before anything runs
$procSource = $null; $connSource = $null; $notes = @()
foreach ($s in $(if ($Source -eq 'fallback') { @('toolhelp') } else { @('cim', 'toolhelp') })) {
    try {
        $n = @(if ($s -eq 'cim') { Get-ProcsCim } else { Get-ProcsToolhelp }).Count
        if ($n -gt 0) { $procSource = $s; break }
    } catch { $notes += "processes via ${s}: $($_.Exception.Message)" }
}
# A source counts only if it shows a connection known to exist: this script opens a loopback
# listener and connects to it, then looks for that exact connection, owned by this process.
$listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, 0)
$listener.Start()
$knownPort = $listener.LocalEndpoint.Port
$client = New-Object System.Net.Sockets.TcpClient
$client.Connect([System.Net.IPAddress]::Loopback, $knownPort)
$accepted = $listener.AcceptTcpClient()
try {
    foreach ($s in $(if ($Source -eq 'fallback') { @('netstat') } else { @('net', 'netstat') })) {
        try {
            $conns = @(if ($s -eq 'net') { Get-ConnsNet } else { Get-ConnsNetstat })
            $seenKnown = @($conns | Where-Object { $_.Pid -eq $PID -and ($_.LocalPort -eq $knownPort -or $_.Port -eq $knownPort) })
            if ($seenKnown.Count -ge 1) { $connSource = $s; break }
            $notes += "connections via ${s}: it returned $($conns.Count) rows but not this script's own open loopback connection (port $knownPort), so it cannot see connections here"
        } catch { $notes += "connections via ${s}: $($_.Exception.Message)" }
    }
} finally { $accepted.Close(); $client.Close(); $listener.Stop() }
Write-Host ("net_check preflight: processes via {0}, connections via {1}" -f `
    $(if ($procSource) { $procSource } else { 'NONE' }), $(if ($connSource) { $connSource } else { 'NONE' }))
$notes | ForEach-Object { Write-Host "  (not available: $_)" }
if (-not $procSource -or -not $connSource) {
    Write-Host 'net_check result: CANNOT OBSERVE here (a verification gap, not a pass or fail); the command was not run.'
    exit 3
}
if ($Preflight) { Write-Host 'net_check result: preflight OK'; exit 0 }

function Test-Loopback($a) { return ($a -eq '::1' -or $a -like '127.*' -or $a -eq '0.0.0.0' -or $a -eq '::' -or $a -eq '*') }

$started = Get-Date
$proc = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', $Command -WorkingDirectory $Root -NoNewWindow -PassThru
$null = $proc.Handle  # keeps the exit code readable after the process ends
$tree = @{ [int]$proc.Id = $true }
$names = @{}
$seen = @{}
$rows = New-Object System.Collections.Generic.List[object]
$readErrors = 0

function Update-Tree {
    $all = @(if ($procSource -eq 'cim') { Get-ProcsCim } else { Get-ProcsToolhelp })
    foreach ($p in $all) { $names[$p.Id] = $p }
    do {
        $added = $false
        foreach ($p in $all) {
            if (-not $tree.ContainsKey($p.Id) -and $tree.ContainsKey($p.Parent)) { $tree[$p.Id] = $true; $added = $true }
        }
    } while ($added)
}
function Read-Connections {
    $conns = @(if ($connSource -eq 'net') { Get-ConnsNet } else { Get-ConnsNetstat })
    foreach ($c in $conns) {
        if (Test-Loopback $c.Remote) { continue }
        $key = "$($c.Pid)|$($c.Remote)|$($c.Port)"
        if ($seen.ContainsKey($key)) { continue }
        $seen[$key] = $true
        $p = $names[$c.Pid]
        $inTree = $tree.ContainsKey($c.Pid)
        $rows.Add([pscustomobject]@{
            first_seen   = (Get-Date).ToString('HH:mm:ss.fff')
            seconds      = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
            pid          = $c.Pid
            process      = if ($p) { $p.Name } else { '?' }
            in_tree      = $inTree
            state        = $c.State
            remote       = if ($inTree) { "$($c.Remote):$($c.Port)" } else { "(not kept):$($c.Port)" }
            command_line = if ($inTree -and $p -and $p.CommandLine) { $p.CommandLine.Substring(0, [math]::Min(200, $p.CommandLine.Length)) } else { '(not kept)' }
        })
    }
}

while (-not $proc.HasExited) {
    try { Update-Tree; Read-Connections } catch { $readErrors++ }
    Start-Sleep -Milliseconds ([int]($IntervalSeconds * 1000))
}
$proc.WaitForExit()
try { Update-Tree; Read-Connections } catch { $readErrors++ }
$rows | Export-Csv -NoTypeInformation -Encoding UTF8 $Out

$mine = @($rows | Where-Object { $_.in_tree })
$code = $proc.ExitCode
Write-Host ''
Write-Host ("net_check: command exit code {0}; {1} processes in its tree; sampled every {2} s for {3:N0} s; {4} failed reads" -f `
    $code, $tree.Count, $IntervalSeconds, ((Get-Date) - $started).TotalSeconds, $readErrors)
Write-Host ("Non-loopback TCP connections from the command's own process tree: {0}" -f $mine.Count)
$mine | ForEach-Object { Write-Host ("  {0} (pid {1}) -> {2} [{3}]" -f $_.process, $_.pid, $_.remote, $_.state) }
Write-Host 'Other processes on this laptop with non-loopback connections in the same time (not caused by the command):'
$rows | Where-Object { -not $_.in_tree } | Group-Object process | Sort-Object Count -Descending |
    ForEach-Object { Write-Host ("  {0}: {1} new connection(s)" -f $_.Name, $_.Count) }
Write-Host "CSV: $Out"
if ($mine.Count -gt 0) { Write-Host "net_check result: CONNECTIONS FROM THE COMMAND'S TREE: $($mine.Count) (command exit $code)"; exit 2 }
if ($code -ne 0) { Write-Host "net_check result: COMMAND FAILED (exit $code); no connection from its tree seen"; exit 4 }
Write-Host 'net_check result: OK (command passed; no connection from its tree seen)'
exit 0
