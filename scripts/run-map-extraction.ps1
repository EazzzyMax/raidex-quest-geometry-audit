[CmdletBinding()]
param(
    [ValidateSet('shoreline', 'factory_rework', 'customs')]
    [string]$MapSlug = 'shoreline',
    [string]$EftRoot = 'C:\Battlestate Games\Escape from Tarkov',
    [string]$AtlasRoot,
    [string]$PythonExe,
    [string]$PrivateOutDir
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if (-not $AtlasRoot) { $AtlasRoot = Join-Path $PSScriptRoot '..\vendor\atlas' }
if (-not $PythonExe) { $PythonExe = Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe' }
if (-not $PrivateOutDir) { $PrivateOutDir = Join-Path $PSScriptRoot '..\data\private' }

function Resolve-StrictPath([string]$Path) {
    return [System.IO.Path]::GetFullPath($Path)
}

function Assert-Outside([string]$Candidate, [string]$ProtectedRoot, [string]$Label) {
    $candidateFull = (Resolve-StrictPath $Candidate).TrimEnd('\')
    $protectedFull = (Resolve-StrictPath $ProtectedRoot).TrimEnd('\')
    if ($candidateFull.Equals($protectedFull, [StringComparison]::OrdinalIgnoreCase) -or
        $candidateFull.StartsWith($protectedFull + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw "$Label must stay outside the EFT installation: $candidateFull"
    }
}

function Assert-GameStopped {
    $blocked = Get-Process EscapeFromTarkov, EscapeFromTarkov_BE, BsgLauncher -ErrorAction SilentlyContinue
    if ($blocked) {
        $names = ($blocked | Select-Object -ExpandProperty ProcessName -Unique) -join ', '
        throw "Safety stop: close EFT, BattlEye and BSG Launcher first. Running: $names"
    }
}

function Get-TreeStamp([string]$Root) {
    $rootFull = (Resolve-StrictPath $Root).TrimEnd('\')
    return @(
        Get-ChildItem -LiteralPath $rootFull -File -Recurse -Force | ForEach-Object {
            [pscustomobject]@{
                Path = $_.FullName.Substring($rootFull.Length + 1).Replace('\', '/')
                Length = $_.Length
                LastWriteTicks = $_.LastWriteTimeUtc.Ticks
                Attributes = [int]$_.Attributes
            }
        } | Sort-Object Path
    )
}

$eftRootFull = Resolve-StrictPath $EftRoot
$gameData = Join-Path $eftRootFull 'EscapeFromTarkov_Data'
$atlasFull = Resolve-StrictPath $AtlasRoot
$pythonFull = Resolve-StrictPath $PythonExe
$privateFull = Resolve-StrictPath $PrivateOutDir
$mapNames = @{
    shoreline = 'Shoreline'
    factory_rework = 'Factory'
    customs = 'Customs'
}
$mapDisplay = $mapNames[$MapSlug]
$output = Join-Path $privateFull "$MapSlug-gamedata.json"
$workspace = Join-Path $privateFull 'atlas-workspace'
$auditDir = Join-Path $privateFull "safety-audit\$MapSlug"
$eventLog = Join-Path $auditDir 'filesystem-events.json'
$beforePath = Join-Path $auditDir 'eft-tree-before.json'
$afterPath = Join-Path $auditDir 'eft-tree-after.json'
$verdictPath = Join-Path $auditDir 'verdict.json'

if (-not (Test-Path -LiteralPath $gameData -PathType Container)) {
    throw "EFT data directory not found: $gameData"
}
if (-not (Test-Path -LiteralPath $pythonFull -PathType Leaf)) {
    throw "Isolated Python not found: $pythonFull"
}
$extractor = Join-Path $atlasFull 'extraction\intel\extract_gamedata.py'
if (-not (Test-Path -LiteralPath $extractor -PathType Leaf)) {
    throw "Atlas extractor not found: $extractor"
}

Assert-Outside $atlasFull $eftRootFull 'Atlas source'
Assert-Outside $pythonFull $eftRootFull 'Python runtime'
Assert-Outside $privateFull $eftRootFull 'Output directory'
Assert-Outside $output $eftRootFull 'Output file'
Assert-Outside $workspace $eftRootFull 'Atlas workspace'
Assert-GameStopped

New-Item -ItemType Directory -Force -Path $auditDir, $workspace | Out-Null
Remove-Item -LiteralPath $eventLog, $beforePath, $afterPath, $verdictPath -Force -ErrorAction SilentlyContinue

$extractorHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $extractor).Hash.ToLowerInvariant()
$atlasCommit = (& git -C $atlasFull rev-parse HEAD).Trim()
$consistencyPath = Join-Path $eftRootFull 'ConsistencyInfo'
$gameBuild = if (Test-Path -LiteralPath $consistencyPath) {
    try {
        (Get-Content -LiteralPath $consistencyPath -Raw | ConvertFrom-Json).Version
    } catch {
        'unknown'
    }
} else {
    'unknown'
}

Write-Host '[safety] EFT, BattlEye and BSG Launcher are stopped.'
Write-Host '[safety] Atlas and all outputs are outside the EFT installation.'
Write-Host '[safety] Capturing the complete EFT file metadata baseline...'
$before = Get-TreeStamp $eftRootFull
$before | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $beforePath -Encoding UTF8

$events = [System.Collections.Concurrent.ConcurrentQueue[object]]::new()
$watcher = [System.IO.FileSystemWatcher]::new($eftRootFull)
$watcher.IncludeSubdirectories = $true
$watcher.NotifyFilter = [IO.NotifyFilters]'FileName, DirectoryName, LastWrite, Size, Attributes, CreationTime, Security'
$watcher.EnableRaisingEvents = $true
$subscriptions = @(
    Register-ObjectEvent $watcher Changed -Action {
        $Event.MessageData.Enqueue([pscustomobject]@{ Kind = 'Changed'; Path = $Event.SourceEventArgs.FullPath; OldPath = $null; AtUtc = [DateTime]::UtcNow.ToString('o') })
    } -MessageData $events
    Register-ObjectEvent $watcher Created -Action {
        $Event.MessageData.Enqueue([pscustomobject]@{ Kind = 'Created'; Path = $Event.SourceEventArgs.FullPath; OldPath = $null; AtUtc = [DateTime]::UtcNow.ToString('o') })
    } -MessageData $events
    Register-ObjectEvent $watcher Deleted -Action {
        $Event.MessageData.Enqueue([pscustomobject]@{ Kind = 'Deleted'; Path = $Event.SourceEventArgs.FullPath; OldPath = $null; AtUtc = [DateTime]::UtcNow.ToString('o') })
    } -MessageData $events
    Register-ObjectEvent $watcher Renamed -Action {
        $Event.MessageData.Enqueue([pscustomobject]@{ Kind = 'Renamed'; Path = $Event.SourceEventArgs.FullPath; OldPath = $Event.SourceEventArgs.OldFullPath; AtUtc = [DateTime]::UtcNow.ToString('o') })
    } -MessageData $events
)

$exitCode = -1
try {
    Assert-GameStopped
    $env:EFT_GAME_DATA = $gameData
    $env:EFT_TARKMAP_ROOT = $workspace
    Write-Host "[extract] Reading $mapDisplay Unity scenes with Atlas..."
    & $pythonFull $extractor $MapSlug "--out=$output"
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "Atlas exited with code $exitCode"
    }
    Assert-GameStopped
}
finally {
    $watcher.EnableRaisingEvents = $false
    Start-Sleep -Milliseconds 250
    foreach ($subscription in $subscriptions) {
        Unregister-Event -SubscriptionId $subscription.Id -ErrorAction SilentlyContinue
        Remove-Job -Id $subscription.Id -Force -ErrorAction SilentlyContinue
    }
    $watcher.Dispose()
}

$recordedEvents = @()
$event = $null
while ($events.TryDequeue([ref]$event)) {
    $recordedEvents += $event
}
$recordedEvents | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $eventLog -Encoding UTF8

Write-Host '[safety] Capturing the complete EFT file metadata after extraction...'
$after = Get-TreeStamp $eftRootFull
$after | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $afterPath -Encoding UTF8
$metadataChanges = @(Compare-Object -ReferenceObject $before -DifferenceObject $after -Property Path, Length, LastWriteTicks, Attributes -PassThru)
$safe = ($recordedEvents.Count -eq 0 -and $metadataChanges.Count -eq 0 -and $exitCode -eq 0)

$verdict = [ordered]@{
    safe = $safe
    mapSlug = $MapSlug
    mapName = $mapDisplay
    gameWasStopped = $true
    launchedOrAttachedToGame = $false
    atlasCommit = $atlasCommit
    extractorSha256 = $extractorHash
    gameBuild = $gameBuild
    checkedFileCount = $before.Count
    filesystemEventCount = $recordedEvents.Count
    metadataChangeCount = $metadataChanges.Count
    outputSha256 = if (Test-Path -LiteralPath $output) { (Get-FileHash -Algorithm SHA256 -LiteralPath $output).Hash.ToLowerInvariant() } else { $null }
    outputBytes = if (Test-Path -LiteralPath $output) { (Get-Item -LiteralPath $output).Length } else { 0 }
    completedAtUtc = [DateTime]::UtcNow.ToString('o')
}
$verdict | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $verdictPath -Encoding UTF8

if (-not $safe) {
    throw "Safety verification failed: $($recordedEvents.Count) watcher event(s), $($metadataChanges.Count) metadata difference(s). EFT was not modified by policy; inspect $auditDir before any further action."
}

Write-Host "[safe] PASS - $mapDisplay; $($before.Count) EFT files unchanged; zero filesystem events."
Write-Host "[out] $output"
Write-Host "[verdict] $verdictPath"
