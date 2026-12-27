# DYNAMISM — safe incremental developer update & workspace-independent Git sync (Windows 11).
#
# Reuses Phase 1 dependency stamps (setup.ps1), Alembic migrations, and scripts/artifacts.py.
# Operates completely independently of VS Code, Antigravity chat, frontend, and backend.
# Never discards uncommitted changes, switches branches, resets history, auto-pushes, or force-pushes.
#
# Daily / manual commands:
#   .\scripts\update.ps1                                 # Immediate safe sync (own upstream + deps + migrate + verify)
#   .\scripts\update.ps1 -CheckOnly                      # Read-only check (fetch + divergence + manifests + models)
#   .\scripts\update.ps1 -IntegrateMain                  # Conflict-preflighted merge of base main into current feature branch
#   .\scripts\update.ps1 -SkipPull                       # Local dep/DB/model check without touching Git
#
# Continuous background synchronization (OS process; single-instance PID + mutual-exclusion lock):
#   .\scripts\update.ps1 -Start                          # Background fetch-only watcher every 60s
#   .\scripts\update.ps1 -Start -AutoIntegrate           # Background safe auto-integration (clean tree + conflict-free only)
#   .\scripts\update.ps1 -Start -AutoIntegrate -IntervalSeconds 60 -BaseRef praman/main
#   .\scripts\update.ps1 -Pause                          # Pause sync during intensive dev / AI-agent edits
#   .\scripts\update.ps1 -Resume                         # Resume paused sync
#   .\scripts\update.ps1 -Status                         # Show live watcher status, divergence, and recent log lines
#   .\scripts\update.ps1 -Stop                           # Stop background watcher cleanly
param(
    [switch]$CheckOnly,
    [switch]$SkipPull,
    [switch]$IntegrateMain,
    [switch]$Start,
    [switch]$Stop,
    [switch]$Pause,
    [switch]$Resume,
    [switch]$Status,
    [switch]$Watch,
    [switch]$AutoIntegrate,
    [int]$IntervalSeconds = 60,
    [int]$MaxIterations = 0,
    [string]$BaseRef = "",
    [switch]$WithMedia,
    [switch]$WithOcr,
    [switch]$WithModels,
    [switch]$CpuOnly,
    [switch]$SkipOllama,
    [switch]$Offline,
    [string]$ModelsDir = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if ($IntervalSeconds -lt 5) { throw "-IntervalSeconds must be at least 5." }
if ($ModelsDir) { $env:DYNAMISM_MODELS_DIR = $ModelsDir }
if ($Offline) { $env:DYNAMISM_OFFLINE_MODE = "true" }

$runDir = Join-Path $root ".run"
New-Item -ItemType Directory -Force -Path $runDir | Out-Null
$pidFile = Join-Path $runDir "git-sync.pid"
$lockFile = Join-Path $runDir "git-sync.lock"
$pauseFile = Join-Path $runDir "git-sync.pause"
$statusFile = Join-Path $runDir "git-sync.status.json"
$logFile = Join-Path $runDir "git-sync.log"
$maxLogBytes = 512 * 1024

function Write-SyncLog([string]$Level, [string]$Message, [string]$Color = "Gray") {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $line = "[$ts] [$Level] $Message"
    if ((Test-Path -LiteralPath $logFile) -and (Get-Item -LiteralPath $logFile).Length -gt $maxLogBytes) {
        $tail = Get-Content -LiteralPath $logFile -Tail 200 -ErrorAction SilentlyContinue
        Set-Content -LiteralPath $logFile -Value $tail -Encoding UTF8
    }
    Add-Content -LiteralPath $logFile -Value $line -Encoding UTF8
    Write-Host $line -ForegroundColor $Color
}

function Save-SyncStatus([hashtable]$Data) {
    $Data["updated_at"] = (Get-Date).ToUniversalTime().ToString("o")
    $tmp = "$statusFile.tmp"
    $Data | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $tmp -Encoding UTF8
    Move-Item -LiteralPath $tmp -Destination $statusFile -Force
}

function Test-PidAlive([int]$ProcId) {
    if ($ProcId -le 0) { return $false }
    return [bool](Get-Process -Id $ProcId -ErrorAction SilentlyContinue)
}

function Get-WatcherPid {
    if (-not (Test-Path -LiteralPath $pidFile)) { return 0 }
    try {
        $val = [int](Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1).Trim()
        if (Test-PidAlive $val) { return $val }
    } catch {}
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    return 0
}

function Acquire-WorkspaceLock {
    for ($attempt = 0; $attempt -lt 2; $attempt++) {
        try {
            $fs = [System.IO.File]::Open($lockFile, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
            $bytes = [System.Text.Encoding]::ASCII.GetBytes("$PID")
            $fs.Write($bytes, 0, $bytes.Length)
            $fs.Close()
            return $true
        } catch [System.IO.IOException] {
            if (Test-Path -LiteralPath $lockFile) {
                $holder = 0
                try { $holder = [int](Get-Content -LiteralPath $lockFile -ErrorAction SilentlyContinue | Select-Object -First 1).Trim() } catch {}
                if ($holder -eq $PID) { return $true }
                if (-not (Test-PidAlive $holder)) {
                    Remove-Item -LiteralPath $lockFile -Force -ErrorAction SilentlyContinue
                    continue
                }
            }
            return $false
        }
    }
    return $false
}

function Release-WorkspaceLock {
    if (Test-Path -LiteralPath $lockFile) {
        try {
            $holder = [int](Get-Content -LiteralPath $lockFile -ErrorAction SilentlyContinue | Select-Object -First 1).Trim()
            if ($holder -eq $PID) { Remove-Item -LiteralPath $lockFile -Force -ErrorAction SilentlyContinue }
        } catch {
            Remove-Item -LiteralPath $lockFile -Force -ErrorAction SilentlyContinue
        }
    }
}

function Get-GroupHash([string[]]$RelativePaths) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $sb = New-Object System.Text.StringBuilder
        foreach ($rel in $RelativePaths) {
            $full = Join-Path $root $rel
            if (Test-Path -LiteralPath $full -PathType Leaf) {
                $h = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLower()
                [void]$sb.AppendLine("$rel=$h")
            } else {
                [void]$sb.AppendLine("$rel=MISSING")
            }
        }
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($sb.ToString())
        return ([System.BitConverter]::ToString($sha.ComputeHash($bytes))).Replace("-", "").ToLower()
    } finally {
        $sha.Dispose()
    }
}

function Resolve-BaseRef([string]$Requested) {
    if ($Requested) { return $Requested }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        foreach ($candidate in @("praman/main", "origin/main", "origin/master")) {
            $null = & git rev-parse --verify "refs/remotes/$candidate" 2>$null
            if ($LASTEXITCODE -eq 0) { return $candidate }
        }
    } finally {
        $ErrorActionPreference = $prev
    }
    return ""
}

function Get-CurrentBranch {
    return (& git rev-parse --abbrev-ref HEAD).Trim()
}

function Get-CurrentUpstream {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $raw = & git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>$null
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    if ($code -ne 0 -or -not $raw) { return "" }
    return ($raw | Out-String).Trim()
}

function Get-GitDir {
    $gd = (& git rev-parse --git-dir).Trim()
    if (-not [System.IO.Path]::IsPathRooted($gd)) {
        $gd = Join-Path $root $gd
    }
    return $gd
}

function Get-InProgressOps {
    $gd = Get-GitDir
    $ops = @()
    foreach ($marker in @(
        @{ Name = "merge"; Path = "MERGE_HEAD" },
        @{ Name = "rebase"; Path = "REBASE_HEAD" },
        @{ Name = "rebase-merge"; Path = "rebase-merge" },
        @{ Name = "rebase-apply"; Path = "rebase-apply" },
        @{ Name = "cherry-pick"; Path = "CHERRY_PICK_HEAD" },
        @{ Name = "bisect"; Path = "BISECT_LOG" }
    )) {
        if (Test-Path -LiteralPath (Join-Path $gd $marker.Path)) {
            $ops += $marker.Name
        }
    }
    return $ops
}

function Get-Divergence([string]$LeftRef, [string]$RightRef) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $raw = & git rev-list --left-right --count "$LeftRef...$RightRef" 2>$null
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    if ($code -ne 0 -or -not $raw) { return $null }
    $parts = (($raw | Out-String).Trim() -split '\s+')
    return @{ Ahead = [int]$parts[0]; Behind = [int]$parts[1] }
}

function Try-FetchRemote([string]$RemoteName) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & git fetch --prune $RemoteName 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    return @{ Ok = ($code -eq 0); Output = (($out | Out-String).Trim()) }
}

function Test-MergeConflicts([string]$TargetRef) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & git merge-tree --write-tree --name-only HEAD $TargetRef 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    $lines = @($out | ForEach-Object { $_.ToString().Trim() } | Where-Object { $_ })
    if ($code -eq 0) {
        return @{ Clean = $true; Conflicts = @(); Supported = $true }
    }
    if ($code -eq 1) {
        $files = @($lines | Select-Object -Skip 1 | Where-Object { $_ -notmatch '^(Auto-merging|CONFLICT)' })
        return @{ Clean = $false; Conflicts = $files; Supported = $true }
    }
    return @{ Clean = $false; Conflicts = @(); Supported = $false; Error = ($lines -join " ") }
}

function Get-ReloadActions([string]$BeforeHead, [string]$AfterHead) {
    $actions = @()
    if (-not $BeforeHead -or -not $AfterHead -or $BeforeHead -eq $AfterHead) { return $actions }
    $changedFiles = @(& git diff --name-only "$BeforeHead..$AfterHead" 2>$null)
    if ($changedFiles.Count -eq 0) { return $actions }

    if ($changedFiles | Where-Object { $_ -like "apps/web/*" -and $_ -notmatch 'package(-lock)?\.json$' }) {
        $actions += "HMR: apps/web changed -> Next.js Fast Refresh applies automatically."
    }
    if ($changedFiles | Where-Object { $_ -like "apps/api/dynamism/*" -and $_ -notmatch '/worker\.py$|/services/(deliverables|orchestration|understanding|speech|video)/' }) {
        $actions += "RELOAD: API code changed -> uvicorn --reload in dev.ps1 reloads automatically (Model Gateway stays up)."
    }
    if ($changedFiles | Where-Object { $_ -match '^apps/api/dynamism/(worker\.py|services/(deliverables|orchestration|understanding|speech|video)/)|^catalog/' }) {
        $actions += "RESTART_WORKER: Worker/pipeline/catalog changed -> restart worker only (keep Model Gateway :8100 alive)."
    }
    if ($changedFiles | Where-Object { $_ -match '^services/model_gateway/|^models/(registry|routing)\.yaml$' }) {
        $actions += "RESTART_GATEWAY: Model Gateway or registry changed -> controlled restart of Gateway (:8100) required."
    }
    if ($changedFiles | Where-Object { $_ -match '^apps/api/(requirements|constraints).*\.txt$|^apps/web/package(-lock)?\.json$' }) {
        $actions += "DEPS_CHANGED: Dependency manifests changed -> run .\scripts\update.ps1 -SkipPull (add -WithMedia/-WithOcr if needed)."
    }
    if ($changedFiles | Where-Object { $_ -like "database/migrations/*" }) {
        $actions += "DB_MIGRATION: Migrations changed -> run .\scripts\migrate.ps1 (existing data preserved)."
    }
    if ($changedFiles | Where-Object { $_ -eq "models/artifacts.yaml" }) {
        $actions += "MODELS_CHANGED: models/artifacts.yaml changed -> run scripts/artifacts.py status (unchanged models reused)."
    }
    if ($changedFiles | Where-Object { $_ -eq ".env.example" }) {
        $actions += "CONFIG_CHANGED: .env.example changed -> compare new keys against your local .env (never overwritten)."
    }
    return $actions
}

function Show-ReloadActions([string[]]$Actions) {
    if (-not $Actions -or $Actions.Count -eq 0) { return }
    Write-Host ""
    Write-Host "== Reload / restart guidance ==" -ForegroundColor Cyan
    foreach ($a in $Actions) {
        $color = if ($a.StartsWith("HMR:") -or $a.StartsWith("RELOAD:")) { "Green" } else { "Yellow" }
        Write-Host "  $a" -ForegroundColor $color
    }
}

# --- Simple synchronization controls: -Pause / -Resume / -Stop / -Status / -Start ---

if ($Pause) {
    Set-Content -LiteralPath $pauseFile -Value (Get-Date).ToUniversalTime().ToString("o") -Encoding UTF8
    Write-SyncLog "PAUSED" "Automatic synchronization paused (.run/git-sync.pause created). Run -Resume when ready." "Yellow"
    exit 0
}

if ($Resume) {
    Remove-Item -LiteralPath $pauseFile -Force -ErrorAction SilentlyContinue
    Write-SyncLog "RESUMED" "Automatic synchronization resumed (.run/git-sync.pause removed)." "Green"
    exit 0
}

if ($Stop) {
    $wpid = Get-WatcherPid
    if ($wpid -eq 0) {
        Write-Host "Background Git sync watcher is not running." -ForegroundColor DarkGray
        exit 0
    }
    Stop-Process -Id $wpid -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    Save-SyncStatus @{ state = "stopped"; pid = 0; message = "Stopped by user." }
    Write-SyncLog "STOPPED" "Stopped background Git sync watcher (PID $wpid)." "Green"
    exit 0
}

if ($Status) {
    $wpid = Get-WatcherPid
    $paused = Test-Path -LiteralPath $pauseFile
    $branch = Get-CurrentBranch
    $upstream = Get-CurrentUpstream
    $base = Resolve-BaseRef $BaseRef
    $dirty = @(& git status --porcelain)
    $ops = Get-InProgressOps
    Write-Host "== DYNAMISM Git Sync Status ==" -ForegroundColor Cyan
    Write-Host ("  Watcher:     " + $(if ($wpid -gt 0) { "RUNNING (PID $wpid)" } else { "STOPPED" })) -ForegroundColor $(if ($wpid -gt 0) { "Green" } else { "DarkGray" })
    Write-Host ("  Paused:      " + $(if ($paused) { "YES (.run/git-sync.pause)" } else { "NO" })) -ForegroundColor $(if ($paused) { "Yellow" } else { "Green" })
    Write-Host ("  Branch:      $branch | Upstream: " + $(if ($upstream) { $upstream } else { "(none)" }) + " | Base main: " + $(if ($base) { $base } else { "(none)" }))
    Write-Host ("  WorkingTree: " + $(if ($dirty.Count -eq 0) { "CLEAN" } else { "$($dirty.Count) uncommitted file(s)" }) + $(if ($ops.Count -gt 0) { " | active ops: $($ops -join ',')" } else { "" }))
    if (Test-Path -LiteralPath $statusFile) {
        try {
            $st = Get-Content -LiteralPath $statusFile -Raw | ConvertFrom-Json
            Write-Host "  LastState:   $($st.state) at $($st.updated_at) — $($st.message)" -ForegroundColor DarkGray
            if ($st.reload_actions -and $st.reload_actions.Count -gt 0) {
                Show-ReloadActions @($st.reload_actions)
            }
        } catch {}
    }
    if (Test-Path -LiteralPath $logFile) {
        Write-Host ""
        Write-Host "Recent log (.run/git-sync.log):" -ForegroundColor DarkGray
        Get-Content -LiteralPath $logFile -Tail 10
    }
    exit 0
}

if ($Start) {
    $existing = Get-WatcherPid
    if ($existing -gt 0) {
        Write-Host "Background Git sync watcher is already running (PID $existing). Use -Status or -Stop." -ForegroundColor Yellow
        exit 0
    }
    $scriptPath = $PSCommandPath
    $argParts = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$scriptPath`"", "-Watch", "-IntervalSeconds", "$IntervalSeconds")
    if ($AutoIntegrate) { $argParts += "-AutoIntegrate" }
    if ($BaseRef) { $argParts += @("-BaseRef", "`"$BaseRef`"") }
    if ($Offline) { $argParts += "-Offline" }
    if ($ModelsDir) { $argParts += @("-ModelsDir", "`"$ModelsDir`"") }
    if ($SkipOllama) { $argParts += "-SkipOllama" }
    $proc = Start-Process -FilePath "powershell.exe" -ArgumentList ($argParts -join " ") -WorkingDirectory $root -WindowStyle Hidden -PassThru
    Set-Content -LiteralPath $pidFile -Value "$($proc.Id)" -Encoding ASCII
    $modeLabel = if ($AutoIntegrate) { "safe auto-integrate" } else { "fetch-only notify" }
    Write-SyncLog "STARTED" "Background Git sync watcher started (PID $($proc.Id), mode=$modeLabel, interval=${IntervalSeconds}s)." "Green"
    exit 0
}

function Invoke-SyncCycle([bool]$AllowAutoIntegrate, [string]$ResolvedBase) {
    $branch = Get-CurrentBranch
    $upstream = Get-CurrentUpstream
    $dirty = @(& git status --porcelain)
    $inProgress = Get-InProgressOps
    $paused = Test-Path -LiteralPath $pauseFile
    $modeLabel = if ($AllowAutoIntegrate) { "auto_integrate" } else { "fetch_only" }

    if ($paused) {
        Write-SyncLog "PAUSED" "Sync paused on branch '$branch' (.run/git-sync.pause present)." "Yellow"
        Save-SyncStatus @{ state = "paused"; pid = $PID; mode = $modeLabel; branch = $branch; upstream = $upstream; base_ref = $ResolvedBase; dirty_count = $dirty.Count; message = "Paused by user/agent (.run/git-sync.pause)." }
        return
    }
    if ($Offline) {
        Write-SyncLog "OFFLINE" "Offline mode enabled — remote fetch paused (local app continues)." "DarkGray"
        Save-SyncStatus @{ state = "offline"; pid = $PID; mode = $modeLabel; branch = $branch; upstream = $upstream; base_ref = $ResolvedBase; dirty_count = $dirty.Count; message = "Offline mode enabled." }
        return
    }

    $remotes = @()
    if ($upstream -and $upstream.Contains("/")) { $remotes += $upstream.Split("/")[0] }
    if ($ResolvedBase -and $ResolvedBase.Contains("/")) { $remotes += $ResolvedBase.Split("/")[0] }
    $remotes = @($remotes | Select-Object -Unique)
    if ($remotes.Count -eq 0) {
        Write-SyncLog "INFO" "No remote configured for branch '$branch'." "Yellow"
        Save-SyncStatus @{ state = "no_remote"; pid = $PID; mode = $modeLabel; branch = $branch; message = "No tracking remote or base ref." }
        return
    }

    foreach ($r in $remotes) {
        $fres = Try-FetchRemote $r
        if (-not $fres.Ok) {
            Write-SyncLog "OFFLINE" "Cannot reach remote '$r' — pausing sync without interrupting app." "DarkGray"
            Save-SyncStatus @{ state = "offline"; pid = $PID; mode = $modeLabel; branch = $branch; upstream = $upstream; base_ref = $ResolvedBase; dirty_count = $dirty.Count; message = "Remote '$r' unreachable." }
            return
        }
    }

    $upDiv = if ($upstream) { Get-Divergence "HEAD" $upstream } else { $null }
    $baseDiv = if ($ResolvedBase) { Get-Divergence "HEAD" $ResolvedBase } else { $null }
    $needUp = ($upDiv -and $upDiv.Behind -gt 0)
    $needBase = ($baseDiv -and $baseDiv.Behind -gt 0 -and $ResolvedBase -ne $upstream)

    if (-not $needUp -and -not $needBase) {
        Write-SyncLog "OK" "Up to date on '$branch' (dirty: $($dirty.Count))." "Green"
        Save-SyncStatus @{ state = "up_to_date"; pid = $PID; mode = $modeLabel; branch = $branch; upstream = $upstream; base_ref = $ResolvedBase; dirty_count = $dirty.Count; message = "Up to date." }
        return
    }

    $summaryParts = @()
    if ($needUp) { $summaryParts += "upstream $upstream behind $($upDiv.Behind)" }
    if ($needBase) { $summaryParts += "base $ResolvedBase behind $($baseDiv.Behind)" }
    $summary = $summaryParts -join "; "

    if (-not $AllowAutoIntegrate) {
        Write-SyncLog "UPDATE" "Incoming commits detected ($summary). Run .\scripts\update.ps1 or -IntegrateMain." "Yellow"
        Save-SyncStatus @{ state = "update_available"; pid = $PID; mode = $modeLabel; branch = $branch; upstream = $upstream; base_ref = $ResolvedBase; dirty_count = $dirty.Count; message = $summary }
        return
    }

    if ($inProgress.Count -gt 0) {
        Write-SyncLog "BLOCKED" "Active Git operation ($($inProgress -join ', ')); auto-integration paused ($summary)." "Yellow"
        Save-SyncStatus @{ state = "blocked_in_progress"; pid = $PID; mode = $modeLabel; branch = $branch; upstream = $upstream; base_ref = $ResolvedBase; dirty_count = $dirty.Count; message = "Active op: $($inProgress -join ', ')" }
        return
    }
    if ($dirty.Count -gt 0) {
        Write-SyncLog "BLOCKED" "Working tree has $($dirty.Count) uncommitted file(s); auto-integration paused ($summary)." "Yellow"
        Save-SyncStatus @{ state = "blocked_dirty"; pid = $PID; mode = $modeLabel; branch = $branch; upstream = $upstream; base_ref = $ResolvedBase; dirty_count = $dirty.Count; message = "Dirty tree ($($dirty.Count) file(s)): $summary" }
        return
    }

    $before = (& git rev-parse HEAD).Trim()
    $applied = @()

    if ($needUp) {
        if ($upDiv.Ahead -gt 0) {
            Write-SyncLog "BLOCKED" "Branch '$branch' diverged from $upstream (ahead $($upDiv.Ahead), behind $($upDiv.Behind)); manual merge required." "Yellow"
            Save-SyncStatus @{ state = "diverged"; pid = $PID; mode = $modeLabel; branch = $branch; upstream = $upstream; base_ref = $ResolvedBase; message = "Diverged from $upstream." }
            return
        }
        & git merge --ff-only $upstream | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-SyncLog "ERROR" "Fast-forward from $upstream failed." "Red"
            Save-SyncStatus @{ state = "error"; pid = $PID; mode = $modeLabel; branch = $branch; message = "Fast-forward failed." }
            return
        }
        $applied += "ff-only $upstream"
    }

    # Re-check base divergence after any upstream fast-forward.
    $baseDiv = if ($ResolvedBase) { Get-Divergence "HEAD" $ResolvedBase } else { $null }
    if ($baseDiv -and $baseDiv.Behind -gt 0 -and $ResolvedBase -ne $upstream) {
        $preflight = Test-MergeConflicts $ResolvedBase
        if (-not $preflight.Clean) {
            $filesMsg = if ($preflight.Conflicts.Count -gt 0) { $preflight.Conflicts -join ", " } else { $preflight.Error }
            Write-SyncLog "CONFLICT" "Auto-integration paused: merging $ResolvedBase into '$branch' would conflict in: $filesMsg" "Red"
            Save-SyncStatus @{ state = "conflict"; pid = $PID; mode = $modeLabel; branch = $branch; upstream = $upstream; base_ref = $ResolvedBase; conflicts = @($preflight.Conflicts); message = "Conflict preflight stopped merge: $filesMsg" }
            return
        }
        & git merge --no-edit $ResolvedBase | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-SyncLog "CONFLICT" "Merge of $ResolvedBase into '$branch' did not complete cleanly; inspect git status." "Red"
            Save-SyncStatus @{ state = "conflict"; pid = $PID; mode = $modeLabel; branch = $branch; message = "Merge failed; manual resolution needed." }
            return
        }
        $applied += "merged $ResolvedBase"
    }

    $after = (& git rev-parse HEAD).Trim()
    $actions = @(Get-ReloadActions $before $after)
    $msg = "Synced '$branch': $($applied -join ' + ')."
    Write-SyncLog "SYNCED" $msg "Green"
    foreach ($a in $actions) { Write-SyncLog "ACTION" $a "Cyan" }
    Save-SyncStatus @{ state = "synced"; pid = $PID; mode = $modeLabel; branch = $branch; upstream = $upstream; base_ref = $ResolvedBase; dirty_count = 0; reload_actions = $actions; message = $msg }
}

if ($Watch) {
    $existing = Get-WatcherPid
    if ($existing -gt 0 -and $existing -ne $PID) {
        Write-SyncLog "LOCKED" "Another watcher is already running (PID $existing). Exiting." "Yellow"
        exit 1
    }
    Set-Content -LiteralPath $pidFile -Value "$PID" -Encoding ASCII
    $resolvedBase = Resolve-BaseRef $BaseRef
    Write-SyncLog "WATCH" "Started watcher loop (PID $PID, interval=${IntervalSeconds}s, auto_integrate=$AutoIntegrate, base=$resolvedBase)." "Cyan"
    try {
        $iter = 0
        while ($true) {
            $iter++
            if (Acquire-WorkspaceLock) {
                try {
                    Invoke-SyncCycle -AllowAutoIntegrate ([bool]$AutoIntegrate) -ResolvedBase $resolvedBase
                } finally {
                    Release-WorkspaceLock
                }
            } else {
                Write-SyncLog "LOCKED" "Another update/sync process holds .run/git-sync.lock — skipping cycle." "DarkGray"
            }
            if ($MaxIterations -gt 0 -and $iter -ge $MaxIterations) { break }
            Start-Sleep -Seconds $IntervalSeconds
        }
    } finally {
        Release-WorkspaceLock
        if (Test-Path -LiteralPath $pidFile) {
            try {
                $recorded = [int](Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1).Trim()
                if ($recorded -eq $PID) { Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue }
            } catch {}
        }
    }
    exit 0
}

# --- One-shot manual update / -CheckOnly / -IntegrateMain ---
if (-not (Acquire-WorkspaceLock)) {
    Write-Warning "Another update or background Git sync cycle is currently modifying this repository (.run/git-sync.lock). Retry in a moment."
    exit 1
}

try {
    $resolvedBase = Resolve-BaseRef $BaseRef
    $beforeHead = (& git rev-parse HEAD).Trim()

    Write-Host "== [1/5] Git branch, remote & working-tree safety check ==" -ForegroundColor Cyan
    $branch = Get-CurrentBranch
    $upstream = Get-CurrentUpstream
    $dirty = @(& git status --porcelain)
    $inProgress = Get-InProgressOps
    Write-Host ("Branch: $branch | Upstream: " + $(if ($upstream) { $upstream } else { "(none)" }) + " | Base main: " + $(if ($resolvedBase) { $resolvedBase } else { "(none)" }))
    if ($inProgress.Count -gt 0) {
        Write-Warning "Git operation already in progress ($($inProgress -join ', ')). No pull or merge will be performed."
    }
    if ($dirty.Count -gt 0) {
        Write-Warning "Working tree has $($dirty.Count) uncommitted change(s). No Git pull/merge/reset/stash will be performed."
    }

    if (-not $SkipPull -and -not $Offline) {
        $remotesToFetch = @()
        if ($upstream -and $upstream.Contains("/")) { $remotesToFetch += $upstream.Split("/")[0] }
        if ($resolvedBase -and $resolvedBase.Contains("/")) { $remotesToFetch += $resolvedBase.Split("/")[0] }
        $remotesToFetch = @($remotesToFetch | Select-Object -Unique)

        $fetchOk = $true
        foreach ($r in $remotesToFetch) {
            $fres = Try-FetchRemote $r
            if (-not $fres.Ok) {
                Write-Warning "Offline or remote unreachable ('$r'). Skipping network sync; local app and checks continue."
                $fetchOk = $false
            }
        }

        if ($fetchOk) {
            $upDiv = if ($upstream) { Get-Divergence "HEAD" $upstream } else { $null }
            $baseDiv = if ($resolvedBase) { Get-Divergence "HEAD" $resolvedBase } else { $null }
            if ($upDiv) { Write-Host "  vs upstream ($upstream): ahead $($upDiv.Ahead), behind $($upDiv.Behind)" -ForegroundColor DarkGray }
            if ($baseDiv -and $resolvedBase -ne $upstream) {
                Write-Host "  vs base main ($resolvedBase): ahead $($baseDiv.Ahead), behind $($baseDiv.Behind)" -ForegroundColor DarkGray
            }

            if ($CheckOnly) {
                Write-Host "[CHECK] Fetch-only check complete (no pull/merge performed)." -ForegroundColor DarkGray
                if ($IntegrateMain -and $resolvedBase -and $baseDiv -and $baseDiv.Behind -gt 0) {
                    $preflight = Test-MergeConflicts $resolvedBase
                    if ($preflight.Clean) {
                        Write-Host "[CHECK] Merge preflight vs ${resolvedBase}: CLEAN." -ForegroundColor Green
                    } elseif ($preflight.Supported) {
                        Write-Warning "[CHECK] Merge preflight vs ${resolvedBase}: CONFLICTS in $($preflight.Conflicts -join ', ')"
                    }
                }
            } elseif ($inProgress.Count -gt 0) {
                Write-Host "[SAFE-STOP] Finish or abort the active Git operation ($($inProgress -join ', ')) first." -ForegroundColor Yellow
            } elseif ($dirty.Count -gt 0) {
                Write-Host "[SAFE-STOP] Skipping Git pull/merge to protect uncommitted work." -ForegroundColor Yellow
            } elseif ($IntegrateMain) {
                if (-not $resolvedBase) { throw "No base main ref found. Pass -BaseRef <remote/branch>." }
                if ($baseDiv -and $baseDiv.Behind -eq 0) {
                    Write-Host "Branch '$branch' already contains the latest $resolvedBase." -ForegroundColor Green
                } else {
                    $preflight = Test-MergeConflicts $resolvedBase
                    if (-not $preflight.Clean -and $preflight.Supported) {
                        Write-Warning "SAFE-STOP: Merging $resolvedBase into '$branch' would conflict in:"
                        foreach ($f in $preflight.Conflicts) { Write-Host "  - $f" -ForegroundColor Red }
                        Write-Host "Working tree was NOT modified. Resolve manually with: git merge $resolvedBase" -ForegroundColor Yellow
                        exit 2
                    }
                    Write-Host "Integrating $resolvedBase into '$branch' (staying on '$branch') ..." -ForegroundColor Cyan
                    & git merge --no-edit $resolvedBase
                    if ($LASTEXITCODE -ne 0) { throw "Merge failed. Resolve conflicts manually (git status)." }
                    Write-SyncLog "SYNCED" "Integrated $resolvedBase into '$branch'." "Green"
                }
            } elseif ($upstream) {
                if ($upDiv.Ahead -gt 0 -and $upDiv.Behind -gt 0) {
                    throw "Branch '$branch' has diverged from '$upstream' (ahead $($upDiv.Ahead), behind $($upDiv.Behind)). Merge or rebase manually."
                } elseif ($upDiv.Behind -gt 0) {
                    Write-Host "Fast-forwarding $($upDiv.Behind) commit(s) from $upstream ..." -ForegroundColor Cyan
                    & git merge --ff-only $upstream
                    if ($LASTEXITCODE -ne 0) { throw "Fast-forward merge failed. Resolve manually." }
                    Write-SyncLog "SYNCED" "Fast-forwarded '$branch' from $upstream." "Green"
                } else {
                    Write-Host "Branch '$branch' is up to date with $upstream (ahead $($upDiv.Ahead))." -ForegroundColor Green
                }
                if ($baseDiv -and $baseDiv.Behind -gt 0 -and $resolvedBase -ne $upstream) {
                    Write-Host "Note: $resolvedBase has $($baseDiv.Behind) new commit(s). Run .\scripts\update.ps1 -IntegrateMain to merge main into '$branch'." -ForegroundColor Cyan
                }
            }
        }
    } elseif ($CheckOnly) {
        Write-Host "[CHECK] Skipping Git fetch/pull (-Offline or -SkipPull)." -ForegroundColor DarkGray
    }

    $afterHead = (& git rev-parse HEAD).Trim()
    Show-ReloadActions @(Get-ReloadActions $beforeHead $afterHead)

    Write-Host ""
    Write-Host "== [2/5] Checking dependency & manifest changes ==" -ForegroundColor Cyan
    $stampFile = Join-Path $runDir "deps.stamp"
    $stamps = @{}
    if (Test-Path -LiteralPath $stampFile) {
        try {
            $parsed = Get-Content -LiteralPath $stampFile -Raw | ConvertFrom-Json
            foreach ($p in $parsed.PSObject.Properties) { $stamps[$p.Name] = [string]$p.Value }
        } catch { $stamps = @{} }
    }

    $mediaMode = if ($CpuOnly) { "cpu" } else { "cu128" }
    $groups = [ordered]@{
        core            = Get-GroupHash @("apps\api\requirements.txt", "apps\api\requirements-dev.txt", "apps\api\constraints-py312.txt")
        media           = (Get-GroupHash @("apps\api\requirements-media.txt", "apps\api\constraints-py312.txt")) + ":$mediaMode"
        ocr             = Get-GroupHash @("apps\api\requirements-ocr.txt", "apps\api\constraints-paddle-py312.txt")
        web             = Get-GroupHash @("apps\web\package.json", "apps\web\package-lock.json")
        models_manifest = Get-GroupHash @("models\artifacts.yaml")
    }

    $changed = @()
    foreach ($k in $groups.Keys) {
        $state = if (-not $stamps.ContainsKey($k)) { "UNSTAMPED" } elseif ($stamps[$k] -ne $groups[$k]) { "CHANGED" } else { "UNCHANGED" }
        if ($state -ne "UNCHANGED") { $changed += $k }
        Write-Host ("  {0,-16} {1}" -f $k, $state) -ForegroundColor $(if ($state -eq "UNCHANGED") { "Green" } else { "Yellow" })
    }

    $needInstall = ($changed | Where-Object { $_ -in @("core", "web") }).Count -gt 0 -or
        ($WithMedia -and "media" -in $changed) -or
        ($WithOcr -and "ocr" -in $changed) -or
        ($WithModels -and "models_manifest" -in $changed)

    if ($CheckOnly) {
        Write-Host ""
        Write-Host "== [3/5] Check-only mode: skipping installs and migrations ==" -ForegroundColor DarkGray
    } elseif ($needInstall) {
        Write-Host ""
        Write-Host "== [3/5] Applying incremental setup for changed groups ==" -ForegroundColor Cyan
        $setupArgs = @()
        if ($WithMedia) { $setupArgs += "-WithMedia" }
        if ($WithOcr) { $setupArgs += "-WithOcr" }
        if ($WithModels) { $setupArgs += "-WithModels" }
        if ($CpuOnly) { $setupArgs += "-CpuOnly" }
        if ($SkipOllama) { $setupArgs += "-SkipOllama" }
        if ($Offline) { $setupArgs += "-Offline" }
        if ($ModelsDir) { $setupArgs += @("-ModelsDir", $ModelsDir) }
        & (Join-Path $PSScriptRoot "setup.ps1") @setupArgs
    } else {
        Write-Host ""
        Write-Host "== [3/5] No dependency manifests changed — skipping pip/npm ==" -ForegroundColor Green
        Write-Host "== [4/5] Applying safe database migrations ==" -ForegroundColor Cyan
        & (Join-Path $PSScriptRoot "migrate.ps1")
    }

    Write-Host ""
    Write-Host "== [5/5] Validating runtime & model readiness ==" -ForegroundColor Cyan
    $py = Join-Path $root ".venv\Scripts\python.exe"
    if (-not (Test-Path $py)) {
        Write-Warning "Main .venv is missing. Run .\scripts\setup.ps1 first."
        exit 1
    }
    $artArgs = @("scripts\artifacts.py", "verify", "--quick")
    if ($SkipOllama) { $artArgs += "--skip-ollama" }
    if ($ModelsDir) { $artArgs += @("--models-dir", $ModelsDir) }
    & $py @artArgs
    $artExit = $LASTEXITCODE

    Write-Host ""
    if ($artExit -eq 0) {
        Write-Host "Update check complete: READY (dev hot reload: .\scripts\dev.ps1 | prod: .\scripts\start-prod.ps1)." -ForegroundColor Green
    } else {
        Write-Warning "Update check finished with missing/outdated model artifacts above. Core app still runs; fetch optional models when online via scripts/artifacts.py fetch."
    }
    exit 0
} finally {
    Release-WorkspaceLock
}
