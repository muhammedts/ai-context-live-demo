"""run_demo.ps1: its prompts read correctly, and only this folder's own app.server counts as a leftover
demo app it may stop (14 Dec 2026: an app left running on 8765 blocked Start AI Demo)."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "run_demo.ps1").read_text(encoding="utf-8")


def test_no_variable_swallows_a_question_mark():
    # In PowerShell "$port?" reads the variable named "port?" (empty): the prompt lost its port number.
    strings = re.findall(r'"(?:[^"`]|`.)*"', SCRIPT)
    bad = [s for s in strings if re.search(r"\$[A-Za-z_][A-Za-z0-9_]*\?", s)]
    assert not bad, bad


def _function(name: str) -> str:
    start = SCRIPT.index(f"function {name}(")
    depth, i = 0, SCRIPT.index("{", start)
    for j in range(i, len(SCRIPT)):
        depth += {"{": 1, "}": -1}.get(SCRIPT[j], 0)
        if depth == 0:
            return SCRIPT[start:j + 1]
    raise AssertionError(name)


POWERSHELL = shutil.which("powershell.exe")


@pytest.mark.skipif(POWERSHELL is None, reason="Windows PowerShell only")
def test_leftover_demo_app_is_only_this_folders_app_server(tmp_path):
    root = str(ROOT)
    venv = rf"{root}\.venv\Scripts\python.exe"
    base = rf"{root}\tools\python-nuget\tools\python.exe"
    cases = {
        # name: (Name, ExecutablePath, CommandLine, parent index or 0) -> expected
        "base python, this folder": (("python.exe", base, f'"{base}" -B -m app.server', 0), True),
        "with port and host": (("python.exe", base, f'"{base}" -B -m app.server --port 8765 --ollama-host x', 0), True),
        "venv launcher child": (("python.exe", r"C:\Python312\python.exe", r"C:\Python312\python.exe -B -m app.server", 1), True),
        "another folder": (("python.exe", r"C:\other\python.exe", r"C:\other\python.exe -m app.server", 0), False),
        "other module, this folder": (("python.exe", base, f'"{base}" -m http.server 8765', 0), False),
        "app.server_x": (("python.exe", base, f'"{base}" -m app.server_x', 0), False),
        "not python": (("ollama.exe", base, f'"{base}" -m app.server', 0), False),
        "no command line (Get-Process fallback)": (("python.exe", r"C:\Python312\python.exe", "", 0), False),
    }
    lines = [f"$Root = '{root}'",
             "$procs = @{ 1 = [pscustomobject]@{ ProcessId = 1; Name = 'python.exe'; "
             f"ExecutablePath = '{venv}'; CommandLine = '\"{venv}\" -B -m app.server'; ParentProcessId = 0 }} }}",
             "function Get-Proc([int]$id) { if ($procs.ContainsKey($id)) { return $procs[$id] }; return $null }",
             _function("Test-LeftoverDemoApp")]
    for i, (name, ((pname, exe, cmd, parent), _)) in enumerate(cases.items()):
        cmd_ps = cmd.replace("'", "''")
        lines.append(f"$p = [pscustomobject]@{{ ProcessId = {100 + i}; Name = '{pname}'; ExecutablePath = '{exe}'; "
                     f"CommandLine = '{cmd_ps}'; ParentProcessId = {parent} }}")
        lines.append(f"Write-Output ('{i}=' + (Test-LeftoverDemoApp $p))")
    lines.append("Write-Output ('null=' + (Test-LeftoverDemoApp $null))")
    script = tmp_path / "t.ps1"
    script.write_text("\n".join(lines), encoding="utf-8-sig")
    out = subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    got = dict(l.split("=", 1) for l in out.stdout.split() if "=" in l)
    for i, (name, (_, want)) in enumerate(cases.items()):
        assert got[str(i)] == str(want), name
    assert got["null"] == "False"
