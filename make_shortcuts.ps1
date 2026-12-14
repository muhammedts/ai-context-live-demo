# Creates the two double-click shortcuts in this folder:
#   "Start AI Demo.lnk"  -> run_demo.bat          (icon: icons\ai-demo.ico)
#   "Stop AI Demo.lnk"   -> run_demo.bat -Stop    (icon: icons\ai-demo-stop.ico)
# A .lnk file stores absolute paths, so the shortcuts are not in Git: run this once after cloning or
# moving the folder.
#   powershell -ExecutionPolicy Bypass -File make_shortcuts.ps1
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Shell = New-Object -ComObject WScript.Shell

function New-DemoShortcut([string]$Name, [string]$Arguments, [string]$Icon, [string]$Description) {
    $path = Join-Path $Root $Name
    $lnk = $Shell.CreateShortcut($path)
    $lnk.TargetPath = Join-Path $Root 'run_demo.bat'
    $lnk.Arguments = $Arguments
    $lnk.WorkingDirectory = $Root
    $lnk.IconLocation = (Join-Path $Root $Icon) + ',0'
    $lnk.Description = $Description
    $lnk.WindowStyle = 1
    $lnk.Save()
    Write-Host "Created $path"
}

New-DemoShortcut 'Start AI Demo.lnk' '' 'icons\ai-demo.ico' 'Start the live demo: Ollama (cloud off), the app, the warm-up and the page'
New-DemoShortcut 'Stop AI Demo.lnk' '-Stop' 'icons\ai-demo-stop.ico' 'Stop the Ollama and the app that the demo started'
