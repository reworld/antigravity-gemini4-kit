<#
.SYNOPSIS
Uninstall the gemini4-workflow plugin, hooks, and CLI wrappers on Windows.

.EXAMPLE
.\uninstall.ps1
.\uninstall.ps1 -RemoveOptionalSkills
#>
[CmdletBinding()]
param(
    [switch]$RemoveOptionalSkills,
    [Alias("h")]
    [switch]$Help
)

$ErrorActionPreference = "Stop"

if ($Help) {
    Get-Help $MyInvocation.MyCommand.Path -Detailed
    exit 0
}

$PluginName = "gemini4-workflow"
$ConfigDir = Join-Path $env:USERPROFILE ".gemini\config"
$PluginDest = Join-Path $ConfigDir "plugins\$PluginName"
$ConfigJson = Join-Path $ConfigDir "config.json"
$SkillsDest = Join-Path $env:USERPROFILE ".agents\skills"
$BinDest = Join-Path $env:USERPROFILE ".local\bin"

Write-Host "==> Removing plugin directory $PluginDest"
if (Test-Path $PluginDest) {
    Remove-Item -Recurse -Force $PluginDest
}

Write-Host "==> Removing CLI wrappers from $BinDest"
foreach ($cli in @("render-preview", "agy-doctor", "clip-save", "handoff-init")) {
    foreach ($f in @((Join-Path $BinDest "$cli.cmd"), (Join-Path $BinDest $cli))) {
        if (Test-Path $f) {
            Remove-Item -Force $f
        }
    }
}

if (Test-Path $ConfigJson) {
    Write-Host "==> Removing $PluginName entry from $ConfigJson"
    Copy-Item -Force $ConfigJson "$ConfigJson.bak"
    $data = Get-Content -Raw -Encoding UTF8 $ConfigJson | ConvertFrom-Json
    if ($data.PSObject.Properties["plugins"] -and $data.plugins.PSObject.Properties[$PluginName]) {
        $data.plugins.PSObject.Properties.Remove($PluginName)
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($ConfigJson, ($data | ConvertTo-Json -Depth 10) + "`n", $utf8NoBom)
        Write-Host "    Removed $PluginName from $ConfigJson (backup saved as config.json.bak)."
    }
}

if ($RemoveOptionalSkills) {
    Write-Host "==> Removing optional skills (grill-me, research) from $SkillsDest"
    foreach ($skill in @("grill-me", "research")) {
        $p = Join-Path $SkillsDest $skill
        if (Test-Path $p) {
            Remove-Item -Recurse -Force $p
        }
    }
}

Write-Host "Uninstalled cleanly. Start a new Antigravity conversation to apply."
