<#
.SYNOPSIS
Install the Antigravity + Gemini 4 workflow plugin, CLI wrappers, hooks, and optional skills on Windows.

.DESCRIPTION
Windows-native installer for antigravity-gemini4-kit:
- Detects a real Python 3.9+ interpreter (skipping Microsoft Store App Execution Alias stubs).
- Copies plugin files into %USERPROFILE%\.gemini\config\plugins\gemini4-workflow.
- Patches the installed hooks.json to use the resolved absolute Python path so Antigravity hooks never hit the WindowsApps stub.
- Creates .cmd wrappers (and extensionless copies) in %USERPROFILE%\.local\bin.
- Backs up and merges gemini4-workflow.enabled=true into %USERPROFILE%\.gemini\config\config.json.
- Optionally installs universal skills (grill-me, research) into %USERPROFILE%\.agents\skills.

.EXAMPLE
.\install.ps1
.\install.ps1 -Lang zh
.\install.ps1 -DryRun
.\install.ps1 -PluginOnly
.\install.ps1 -Force
#>
[CmdletBinding()]
param(
    [ValidateSet("en", "zh", "zh-CN")]
    [string]$Lang = "en",
    [switch]$PluginOnly,
    [switch]$Force,
    [switch]$DryRun,
    [Alias("h")]
    [switch]$Help
)

$ErrorActionPreference = "Stop"

if ($Help) {
    Get-Help $MyInvocation.MyCommand.Path -Detailed
    exit 0
}

$UseZh = ($Lang -in @("zh", "zh-CN"))
$LangLabel = if ($UseZh) { "zh" } else { "en" }

function Resolve-RealPython {
    $candidates = New-Object System.Collections.Generic.List[string]

    # 1. Try Python Launcher (py -3)
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike "*WindowsApps*" } | Select-Object -First 1
    if ($pyLauncher) {
        try {
            $exe = & $pyLauncher.Source -3 -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $exe -and (Test-Path $exe.Trim())) {
                $candidates.Add($exe.Trim())
            }
        } catch {}
    }

    # 2. Try python / python3 commands in PATH (skip WindowsApps stubs)
    foreach ($name in @("python", "python3")) {
        $cmds = Get-Command $name -All -ErrorAction SilentlyContinue
        foreach ($c in $cmds) {
            if ($c.Source -and ($c.Source -notlike "*WindowsApps*") -and (Test-Path $c.Source)) {
                $candidates.Add($c.Source)
            }
        }
    }

    # 3. Common Windows Python locations
    $commonPaths = @(
        (Join-Path $env:USERPROFILE "miniconda3\python.exe"),
        (Join-Path $env:USERPROFILE "anaconda3\python.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python314\python.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python310\python.exe")
    )
    foreach ($p in $commonPaths) {
        if (Test-Path $p) {
            $candidates.Add($p)
        }
    }

    $seen = @{}
    foreach ($exe in $candidates) {
        $norm = $exe.ToLowerInvariant()
        if ($seen.ContainsKey($norm)) { continue }
        $seen[$norm] = $true
        try {
            $ver = & $exe -c "import sys; assert sys.version_info >= (3, 9); print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $ver) {
                return @{ Path = $exe; Version = $ver.Trim() }
            }
        } catch {}
    }

    throw "No usable Python 3.9+ interpreter found (Microsoft Store WindowsApps aliases are skipped). Please install Python 3.9+ and retry."
}

$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PluginName = "gemini4-workflow"
$ConfigDir = Join-Path $env:USERPROFILE ".gemini\config"
$PluginDest = Join-Path $ConfigDir "plugins\$PluginName"
$ConfigJson = Join-Path $ConfigDir "config.json"
$SkillsDest = Join-Path $env:USERPROFILE ".agents\skills"
$BinDest = Join-Path $env:USERPROFILE ".local\bin"

$PythonInfo = Resolve-RealPython
$PythonExe = $PythonInfo.Path
Write-Host "==> Detected Python $($PythonInfo.Version): $PythonExe"

Write-Host "==> Installing $PluginName ($LangLabel) into $PluginDest"
if ($DryRun) {
    Write-Host "[dry-run] sync $RepoDir\plugin\ -> $PluginDest\"
    if ($UseZh) {
        Write-Host "[dry-run] overlay $RepoDir\locales\zh-CN\plugin\ -> $PluginDest\"
    }
    Write-Host "[dry-run] patch $PluginDest\hooks.json to use $PythonExe"
} else {
    New-Item -ItemType Directory -Force -Path $BinDest, $ConfigDir | Out-Null
    if (Test-Path $PluginDest) {
        Remove-Item -Recurse -Force $PluginDest
    }
    New-Item -ItemType Directory -Force -Path $PluginDest | Out-Null
    Copy-Item -Recurse -Force (Join-Path $RepoDir "plugin\*") $PluginDest
    if ($UseZh) {
        $zhPlugin = Join-Path $RepoDir "locales\zh-CN\plugin"
        if (Test-Path $zhPlugin) {
            Copy-Item -Recurse -Force (Join-Path $zhPlugin "*") $PluginDest
        }
    }

    Get-ChildItem -Path $PluginDest -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
    Get-ChildItem -Path $PluginDest -Recurse -File -Filter ".DS_Store" -ErrorAction SilentlyContinue | Remove-Item -Force

    # Patch installed hooks.json to use the resolved absolute Python path
    $HooksPath = Join-Path $PluginDest "hooks.json"
    if (Test-Path $HooksPath) {
        $pyCmd = if ($PythonExe -match "\s") { "`"$PythonExe`"" } else { $PythonExe }
        $hooksData = Get-Content -Raw -Encoding UTF8 $HooksPath | ConvertFrom-Json
        foreach ($prop in $hooksData.PSObject.Properties) {
            $hookObj = $prop.Value
            foreach ($phase in @("SessionStart", "PreToolUse", "PostToolUse", "PreInvocation", "PostInvocation", "Stop")) {
                if ($hookObj.PSObject.Properties[$phase]) {
                    foreach ($entry in $hookObj.$phase) {
                        $subHooks = if ($entry.PSObject.Properties["hooks"]) { $entry.hooks } else { @($entry) }
                        foreach ($h in $subHooks) {
                            if ($h.PSObject.Properties["command"] -and $h.command -match "^python3(\s+.*)$") {
                                $h.command = "$pyCmd$($Matches[1])"
                            }
                        }
                    }
                }
            }
        }
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($HooksPath, ($hooksData | ConvertTo-Json -Depth 10) + "`n", $utf8NoBom)
        Write-Host "    Patched hooks.json to use $PythonExe"
    }
}

Write-Host "==> Creating CLI wrappers in $BinDest"
$CliMap = [ordered]@{
    "render-preview" = "render_preview.py"
    "agy-doctor"     = "agy_doctor.py"
    "handoff-init"   = "handoff_init.py"
}
foreach ($kv in $CliMap.GetEnumerator()) {
    $targetPy = Join-Path $PluginDest "scripts\$($kv.Value)"
    $cmdFile = Join-Path $BinDest "$($kv.Key).cmd"
    $rawFile = Join-Path $BinDest $kv.Key
    if ($DryRun) {
        Write-Host "[dry-run] create $cmdFile -> $PythonExe $targetPy"
    } else {
        $cmdBody = "@echo off`r`n`"$PythonExe`" `"$targetPy`" %*`r`n"
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($cmdFile, $cmdBody, $utf8NoBom)
        Copy-Item -Force $targetPy $rawFile
    }
}

Write-Host "==> Enabling plugin in $ConfigJson"
if ($DryRun) {
    Write-Host "[dry-run] merge plugins.$PluginName.enabled=true into $ConfigJson"
} else {
    $pyMerge = @'
import json, shutil, sys
from pathlib import Path

cfg_path = Path(sys.argv[1])
plugin_name = sys.argv[2]

if cfg_path.exists():
    shutil.copy2(cfg_path, cfg_path.with_suffix(".json.bak"))
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
else:
    data = {}

plugins = data.setdefault("plugins", {})
entry = plugins.get(plugin_name, {})
if not isinstance(entry, dict):
    entry = {}
entry["enabled"] = True
plugins[plugin_name] = entry

cfg_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Updated {cfg_path} (backup saved if existed).")
'@
    $pyMerge | & $PythonExe - $ConfigJson $PluginName
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to update $ConfigJson"
    }
}

if (-not $PluginOnly) {
    Write-Host "==> Installing optional universal skills (grill-me, research) into $SkillsDest"
    if (-not $DryRun) {
        New-Item -ItemType Directory -Force -Path $SkillsDest | Out-Null
    }
    foreach ($skill in @("grill-me", "research")) {
        $destSkill = Join-Path $SkillsDest $skill
        $srcSkill = Join-Path $RepoDir "skills-optional\$skill"
        if ((Test-Path $destSkill) -and (-not $Force)) {
            Write-Host "    Skipped $skill (already exists; pass -Force to overwrite)"
        } elseif ($DryRun) {
            Write-Host "[dry-run] install $skill ($LangLabel) -> $destSkill"
        } else {
            if (Test-Path $destSkill) {
                Remove-Item -Recurse -Force $destSkill
            }
            Copy-Item -Recurse -Force $srcSkill $destSkill
            if ($UseZh) {
                $zhSkill = Join-Path $RepoDir "locales\zh-CN\skills-optional\$skill"
                if (Test-Path $zhSkill) {
                    Copy-Item -Recurse -Force (Join-Path $zhSkill "*") $destSkill
                }
            }
            Write-Host "    Installed $skill ($LangLabel)"
        }
    }
}

$pathItems = ($env:PATH -split ";") | ForEach-Object { $_.TrimEnd("\", "/").ToLowerInvariant() }
$normBin = $BinDest.TrimEnd("\", "/").ToLowerInvariant()
if ($pathItems -notcontains $normBin) {
    Write-Host ""
    Write-Host "NOTE: $BinDest is not currently in your PATH."
    Write-Host "Run this once in PowerShell to add it permanently for your user account:"
    Write-Host "  [Environment]::SetEnvironmentVariable('Path', `$env:Path + ';$BinDest', 'User')"
}

if (-not $DryRun) {
    Write-Host ""
    Write-Host "==> Running agy-doctor to verify your Antigravity configuration"
    & $PythonExe (Join-Path $PluginDest "scripts\agy_doctor.py")
}

Write-Host ""
Write-Host "Done! Start a new Antigravity conversation for rules, skills, and hooks to take effect."
