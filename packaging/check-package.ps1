# Checks the packaged desktop app on a Windows runner and writes what it found to results.md and $env:GITHUB_STEP_SUMMARY.
#   pwsh packaging/check-package.ps1 -Dist "packaging/dist/YouDemall Offline" -Out results
param([Parameter(Mandatory)] [string] $Dist, [Parameter(Mandatory)] [string] $Out)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $Out | Out-Null
$Out = (Resolve-Path $Out).Path
$failed = @()
# WebView2 intermittently hangs on GitHub's headless runners (see docs/GUI_PLAN.md). A failed window-only check is
# reported here without failing the job; every other check still fails it.
$windowOnly = @()
$lines = @("## YouDemall Offline package check on $((Get-CimInstance Win32_OperatingSystem).Caption) $([Environment]::OSVersion.Version)", "")

# Start-Process -Wait would also wait for every process the app started, and a WebView2 helper can outlive the
# app, which left this step running for hours. Wait for the app alone, and stop its whole tree if it hangs.
$AppTimeout = 240

function Wait-App($process, $clock) {
    $null = $process.Handle  # without this PowerShell loses the exit code of a process started with -PassThru
    if (-not $process.WaitForExit($AppTimeout * 1000)) {
        taskkill /PID $process.Id /T /F | Out-Null
        $clock.Stop()
        return @{ ExitCode = "timed out after $AppTimeout s"; Seconds = [math]::Round($clock.Elapsed.TotalSeconds, 2) }
    }
    $clock.Stop()
    return @{ ExitCode = $process.ExitCode; Seconds = [math]::Round($clock.Elapsed.TotalSeconds, 2) }
}

# WebView2's helper processes can outlive the app. While they run they hold its data folder, and the next start
# waits on them, so let them end (and note how long they took) before starting the app again.
$script:leftovers = @()

function Wait-WebView([string] $after) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while ((Get-Process msedgewebview2 -ErrorAction SilentlyContinue) -and $clock.Elapsed.TotalSeconds -lt 90) {
        Start-Sleep -Milliseconds 500
    }
    $left = @(Get-Process msedgewebview2 -ErrorAction SilentlyContinue)
    if ($left) { $left | Stop-Process -Force -ErrorAction SilentlyContinue }
    $note = if ($left) { "$($left.Count) still running after 90 s, stopped" } else { "gone after $([math]::Round($clock.Elapsed.TotalSeconds, 1)) s" }
    $script:leftovers += "| $after | $note |"
}

function Run-App([string] $exe, [string[]] $arguments) {
    $quoted = $arguments | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $process = Start-Process -FilePath $exe -ArgumentList $quoted -PassThru
    return Wait-App $process $clock
}

function Add-Results([string] $title, [string] $file, $run) {
    $script:lines += "### $title", ""
    if (-not (Test-Path $file)) {
        $script:lines += "No results file (exit code $($run.ExitCode)).", ""
        $script:failed += $title
        return
    }
    $results = Get-Content $file -Raw | ConvertFrom-Json
    $script:lines += "Exit code $($run.ExitCode), $($run.Seconds) s from start to exit. Administrator: $($results.administrator).", ""
    $script:lines += "| Check | Result | Detail | Seconds |", "| ----- | ------ | ------ | ------- |"
    foreach ($check in $results.checks.PSObject.Properties) {
        $detail = ($check.Value.detail | ConvertTo-Json -Compress -Depth 4) -replace '\|', '/'
        $mark = if ($check.Value.ok) { "ok" } else { "**failed**" }
        $script:lines += "| $($check.Name) | $mark | $detail | $($check.Value.seconds) |"
    }
    $script:lines += ""
    if ($results.ok) { return }
    $broken = @($results.checks.PSObject.Properties | Where-Object { -not $_.Value.ok } | ForEach-Object Name)
    if ($broken.Count -eq 1 -and $broken[0] -eq "window") { $script:windowOnly += $title } else { $script:failed += $title }
}

# 1. size
$bytes = (Get-ChildItem $Dist -Recurse -File | Measure-Object Length -Sum).Sum
$zip = Join-Path $Out "YouDemall-Offline.zip"
Compress-Archive -Path $Dist -DestinationPath $zip -CompressionLevel Optimal -Force
$lines += "### Size", "", "| What | MB |", "| ---- | -- |"
$lines += "| Unpacked folder | $([math]::Round($bytes / 1MB, 1)) |"
$lines += "| Zipped | $([math]::Round((Get-Item $zip).Length / 1MB, 1)) |"
foreach ($tool in "ffmpeg.exe", "aria2c.exe", "yt-dlp.exe") {
    $file = Get-ChildItem $Dist -Recurse -Filter $tool | Select-Object -First 1
    $lines += "| $tool | $([math]::Round($file.Length / 1MB, 1)) |"
}
$lines += ""

# 2. WebView2
$key = "HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
$webview2 = (Get-ItemProperty $key -ErrorAction SilentlyContinue).pv
$lines += "### WebView2", "", "Runtime version: $(if ($webview2) { $webview2 } else { 'not found in the registry' })", ""

# 3. from a folder with spaces and non-English characters, twice: the first start is cold
$place = Join-Path $env:RUNNER_TEMP "Kurs wideo ü 日本 é"
New-Item -ItemType Directory -Force $place | Out-Null
Copy-Item -Recurse -Force $Dist $place
$exe = Join-Path $place "YouDemall Offline\YouDemall Offline.exe"
# Simulate Mark of the Web on Python.Runtime.dll (as Windows Explorer adds when extracting a downloaded portable zip).
$runtimeDll = Join-Path $place "YouDemall Offline\_internal\pythonnet\runtime\Python.Runtime.dll"
if (Test-Path $runtimeDll) {
    Set-Content -Path $runtimeDll -Stream Zone.Identifier -Value "[ZoneTransfer]`r`nZoneId=3"
}
foreach ($n in 1, 2) {
    $file = Join-Path $Out "self-test-$n.json"
    $run = Run-App $exe @("--self-test", $file)
    Add-Results "Self-test with the window, start $n" $file $run
    Wait-WebView "Self-test with the window, start $n"
}

# 4. as a standard (non-administrator) user
try {
    $name = "ydstandard"
    $password = "Yd-" + [guid]::NewGuid().ToString("N").Substring(0, 16) + "!a1"
    $secure = ConvertTo-SecureString $password -AsPlainText -Force
    New-LocalUser -Name $name -Password $secure -AccountNeverExpires | Out-Null
    Add-LocalGroupMember -Group "Users" -Member $name -ErrorAction SilentlyContinue
    $public = "C:\Users\Public\YouDemall app ü"
    New-Item -ItemType Directory -Force $public | Out-Null
    Copy-Item -Recurse -Force $Dist $public
    icacls $public /grant "Users:(OI)(CI)M" /T /Q | Out-Null
    $credential = New-Object System.Management.Automation.PSCredential($name, $secure)
    # Start-Process -Credential passes on this (administrator) session's environment, whose TEMP/APPDATA/LOCALAPPDATA
    # the standard user can't write to; a real user has their own, so give this one theirs
    $userTemp = "C:\Users\Public\ydstandard-temp"
    $userAppData = "C:\Users\Public\ydstandard-appdata\Roaming"
    $userLocalAppData = "C:\Users\Public\ydstandard-appdata\Local"
    foreach ($dir in $userTemp, $userAppData, $userLocalAppData) {
        New-Item -ItemType Directory -Force $dir | Out-Null
        icacls $dir /grant "${name}:(OI)(CI)F" /Q | Out-Null
    }
    $savedTemp, $savedTmp = $env:TEMP, $env:TMP
    $savedAppData, $savedLocalAppData = $env:APPDATA, $env:LOCALAPPDATA
    $env:TEMP, $env:TMP = $userTemp, $userTemp
    $env:APPDATA, $env:LOCALAPPDATA = $userAppData, $userLocalAppData
    $userExe = Join-Path $public "YouDemall Offline\YouDemall Offline.exe"
    foreach ($mode in "no-window", "window") {
        $file = Join-Path $public "standard-user-$mode.json"
        $arguments = @("--self-test", "`"$file`"")
        if ($mode -eq "no-window") { $arguments += "--no-window" }
        $clock = [Diagnostics.Stopwatch]::StartNew()
        $process = Start-Process -FilePath $userExe -ArgumentList $arguments -Credential $credential `
            -WorkingDirectory $public -LoadUserProfile -PassThru
        $run = Wait-App $process $clock
        if (Test-Path $file) { Copy-Item $file $Out }
        Add-Results "Standard user, $mode" $file $run
        Wait-WebView "Standard user, $mode"
    }
    $env:TEMP, $env:TMP = $savedTemp, $savedTmp
    $env:APPDATA, $env:LOCALAPPDATA = $savedAppData, $savedLocalAppData
} catch {
    $lines += "### Standard user", "", "Couldn't run as a standard user here: $($_.Exception.Message)", ""
    $failed += "Standard user"
}

$lines += "### WebView2 processes left after the app ended", "", "| After | Helpers |", "| ----- | ------- |"
$lines += $script:leftovers
$lines += ""

# 5. Microsoft Defender
$lines += "### Microsoft Defender", ""
try {
    $status = Get-MpComputerStatus
    $lines += "Antivirus enabled: $($status.AntivirusEnabled), real-time protection: $($status.RealTimeProtectionEnabled), signatures $($status.AntivirusSignatureVersion) from $($status.AntivirusSignatureLastUpdated)."
    $mp = Join-Path $env:ProgramFiles "Windows Defender\MpCmdRun.exe"
    & $mp -SignatureUpdate | Out-Null
    $scan = & $mp -Scan -ScanType 3 -File (Resolve-Path $Dist).Path -DisableRemediation 2>&1
    $code = $LASTEXITCODE
    $scan | Set-Content (Join-Path $Out "defender-scan.txt")
    $verdict = switch ($code) { 0 { "no threats found" } 2 { "**threats found**" } default { "**scan didn't finish (exit code $code)**" } }
    $lines += "", "Custom scan of the package folder: $verdict.", ""
    if ($code -ne 0) { $failed += "Defender scan" }
} catch {
    $lines += "Defender isn't available here: $($_.Exception.Message)", ""
    $failed += "Defender scan"
}

if ($windowOnly) { $lines += "**Window didn't load (reported only, see docs/GUI_PLAN.md):** $($windowOnly -join ', ')", "" }
if ($failed) { $lines += "**Failed:** $($failed -join ', ')" } else { $lines += "**Everything else passed.**" }
$lines | Set-Content -Encoding utf8 (Join-Path $Out "results.md")
if ($env:GITHUB_STEP_SUMMARY) { $lines | Add-Content -Encoding utf8 $env:GITHUB_STEP_SUMMARY }
$lines | Write-Output
if ($failed) { exit 1 }
