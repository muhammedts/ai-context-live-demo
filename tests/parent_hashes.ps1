# Hashes every file in the parent event folder, excluding live-demo\.
# Usage:
#   powershell -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify
#       compares with the NEWEST baseline: audit\baseline-YYYY-MM-DD.txt if any, else audit\baseline.txt
#   powershell -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode write -Note "why"
#       writes a NEW dated baseline audit\baseline-YYYY-MM-DD.txt (never overwrites an existing file;
#       the original audit\baseline.txt from step 0 is kept as it is)
# Office lock files (~$*) are listed but not hashed: Office holds them open and
# recreates them whenever a deck is opened, so they are not part of the content.
param([ValidateSet("write", "verify")][string]$Mode = "verify", [string]$Note = "")

$demo = Split-Path -Parent $PSScriptRoot
$root = Split-Path -Parent $demo
$dated = @(Get-ChildItem -LiteralPath (Join-Path $demo "audit") -Filter "baseline-*.txt" | Sort-Object Name)
$baseline = if ($dated) { $dated[-1].FullName } else { Join-Path $demo "audit\baseline.txt" }

function Get-ParentRows {
    Get-ChildItem -Recurse -File -Force -LiteralPath $root |
        Where-Object { -not $_.FullName.StartsWith("$demo\", [StringComparison]::OrdinalIgnoreCase) } |
        Sort-Object FullName |
        ForEach-Object {
            $rel = $_.FullName.Substring($root.Length + 1)
            if ($_.Name.StartsWith('~$')) { $h = "OFFICE-LOCK-FILE-NOT-HASHED" }
            else {
                try { $h = (Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName -ErrorAction Stop).Hash }
                catch { $h = "UNREADABLE" }
            }
            "{0}`t{1}`t{2}" -f $h, $_.Length, $rel
        }
}

$rows = @(Get-ParentRows)

if ($Mode -eq "write") {
    $baseline = Join-Path $demo ("audit\baseline-{0}.txt" -f (Get-Date -Format yyyy-MM-dd))
    if (Test-Path -LiteralPath $baseline) { "Refusing to overwrite $baseline"; exit 2 }
    $header = @(
        "# Baseline of the parent event folder, excluding live-demo\",
        "# Root: $root",
        "# Created: $(Get-Date -Format o)",
        "# Format: SHA256<TAB>SizeBytes<TAB>RelativePath",
        "# Office lock files (~`$*) are listed but not hashed."
    ) + @($Note -split "`n" | Where-Object { $_ } | ForEach-Object { "# $_" })
    ($header + $rows) | Set-Content -Encoding utf8 -LiteralPath $baseline
    "Wrote $($rows.Count) rows to $baseline"
    exit 0
}

$expected = @(Get-Content -LiteralPath $baseline | Where-Object { $_ -and -not $_.StartsWith("#") })
# Lock files come and go with PowerPoint; compare content files only.
$isContent = { -not ($_.Split("`t")[2] -split '\\' | Select-Object -Last 1).StartsWith('~$') }
$exp = @($expected | Where-Object $isContent)
$act = @($rows | Where-Object $isContent)
$diff = Compare-Object -ReferenceObject $exp -DifferenceObject $act
"Baseline: $(Split-Path -Leaf $baseline)"
"Baseline content files: $($exp.Count)   Current content files: $($act.Count)"
if ($diff) {
    "MISMATCH:"
    $diff | ForEach-Object { "  {0} {1}" -f $(if ($_.SideIndicator -eq "<=") { "baseline only:" } else { "current only: " }), $_.InputObject }
    exit 1
}
"MATCH: every content file in the parent folder has the same size and SHA-256 as in $(Split-Path -Leaf $baseline)"
exit 0
