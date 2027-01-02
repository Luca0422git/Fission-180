# Fission 180 quick update (Windows).
#
# Replaces the Fission 180 module inside an existing Fission 180 with the version from this
# download, so you do not have to wait for a full rebuild. It works on every layout:
# the installed Fission 180 (C:\Program Files\Fission180, found through the registry key the
# installer writes), the portable build unzipped anywhere (bin\Fission180.exe), and a build
# or FreeCAD from before the branding pass (bin\FreeCAD.exe): the folder only needs
# 'bin' and 'Mod' inside.
# A copy of your old version is kept in <Fission 180>\Fission180-backups\<date> (outside Mod,
# because FreeCAD loads every folder inside Mod). The copies of the last two versions stay; older
# ones are removed at the end of an update that went well (Remove-OldCopies).
#
# Easiest: double-click install_update.cmd (it starts this script and keeps the
# window open). Everything that happens is also written to install_update.log.
#
# The update copies files over the old ones instead of renaming the Fission 180 folder:
# Windows refuses to rename a folder while anything (an Explorer window, antivirus,
# OneDrive) is looking inside it, but overwriting the files still works then.
#
# "Update now" inside Fission 180 (fission180/update_ui.py) starts this script by itself, after
# Fission 180 quit, with:  -Target <Fission 180 folder> -WaitPid <Fission 180's process id> -Restart -Quiet
#   -WaitPid N      wait (up to 15 minutes) until process N has ended before touching anything
#   -Restart        start Fission 180 again when the update is in
#   -Quiet          never ask anything (no folder picker, no Enter); a failure puts the old version
#                   back and shows one message box with the log's path; implies -NoPause
#   -RunInstaller X after -WaitPid, start the installer X (a full-installer update) and stop
#   -NoDialog       with -Quiet: no message box (the Windows check job of fission180-tests.yml)
# Without these the script behaves exactly as before (the interactive quick update).
param([string]$Target = "", [switch]$NoPause, [switch]$Elevated,
    [int]$WaitPid = 0, [switch]$Restart, [switch]$Quiet, [string]$RunInstaller = "", [switch]$NoDialog)

$ErrorActionPreference = "Stop"
if ($Quiet) { $NoPause = $true }
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$log = Join-Path $here "install_update.log"
$ready = Join-Path $here "install_update.installed"  # the elevated copy of this script writes it: the new version is in
try { Start-Transcript -Path $log -Force -Append:$Elevated | Out-Null } catch { }

function Finish($ok, $msg) {
    Write-Host ""
    if ($ok) { Write-Host "[Fission 180] $msg" -ForegroundColor Green }
    else { Write-Host "[Fission 180] $msg" -ForegroundColor Red; Write-Host "[Fission 180] Details: $log" }
    try { Stop-Transcript | Out-Null } catch { }
    # Quiet: nobody is looking at this window, so a failure is told in a message box (the
    # elevated copy leaves that to the one that started it).
    if ((-not $ok) -and $Quiet -and (-not $NoDialog) -and (-not $Elevated)) { Show-Failure $msg }
    if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
    if ($ok) { exit 0 } else { exit 1 }
}

function Show-Failure($msg) {
    try {
        # (Fission 180 hands the box's words over in its language: update_core.failure_texts)
        $title = $env:FISSION180_UPDATE_TITLE
        if (-not $title) { $title = "Fission 180 update" }
        $text = $env:FISSION180_UPDATE_FAILED
        if (-not $text) { $text = "Fission 180 could not be updated. Your old version was put back.`n`n{message}`n`nDetails: {log}" }
        $text = $text.Replace("{message}", $msg).Replace("{log}", $log)
        Add-Type -AssemblyName System.Windows.Forms
        [void][System.Windows.Forms.MessageBox]::Show($text, $title, "OK", "Warning")
    } catch { }
}

function Wait-ForProcess($id) {
    # Until process $id has ended (Fission 180 quitting after "Update now"), at most 15 minutes.
    $deadline = (Get-Date).AddSeconds(900)
    while ((Get-Process -Id $id -ErrorAction SilentlyContinue) -and ((Get-Date) -lt $deadline)) {
        Start-Sleep -Milliseconds 500
    }
    if (Get-Process -Id $id -ErrorAction SilentlyContinue) { return $false }
    Start-Sleep -Seconds 1  # let Windows let go of the files
    return $true
}

function Wait-ForInstalled($id) {
    # The elevated copy (process $id) works: until the new version is in, or it has ended. What it does after that
    # (removing old copies) nobody has to wait for. $true: the new version is in.
    while (Get-Process -Id $id -ErrorAction SilentlyContinue) {
        if (Test-Path -LiteralPath $ready) { return $true }
        Start-Sleep -Milliseconds 300
    }
    return (Test-Path -LiteralPath $ready)
}

function Has-Installed($child, $from, $to) {
    # The elevated copy has ended, and did not say itself that the new version is in: its exit code tells. A process
    # started without waiting for it may have no code to tell ($null); then the version that lies in the folder does.
    $code = $null
    try { $code = $child.ExitCode } catch { }
    if ($null -ne $code) { return ($code -eq 0) }
    try {
        $new = [IO.File]::ReadAllText((Join-Path $from "VERSION")).Trim()
        $there = [IO.File]::ReadAllText((Join-Path $to "VERSION")).Trim()
        return (($new -ne "") -and ($new -eq $there))
    } catch { return $false }
}

function Start-Program($folder, $name) {
    $bin = Join-Path $folder "bin"
    # (.NET's own start: Start-Process takes [ ] in the working folder for a pattern)
    $info = New-Object System.Diagnostics.ProcessStartInfo (Join-Path $bin $name)
    $info.WorkingDirectory = $bin
    $info.UseShellExecute = ($env:OS -eq "Windows_NT")
    [void][System.Diagnostics.Process]::Start($info)
}

function Pick-Folder {
    # A normal Windows folder picker; falls back to typing/dragging the path.
    try {
        Add-Type -AssemblyName System.Windows.Forms
        $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
        $dialog.Description = "Pick your Fission 180 folder (the one with 'bin' and 'Mod' inside)"
        $dialog.ShowNewFolderButton = $false
        if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { return $dialog.SelectedPath }
        return ""
    } catch {
        Write-Host "Drag your Fission 180 folder (the one with 'bin' and 'Mod' inside) here, then press Enter:"
        return (Read-Host).Trim().Trim('"')
    }
}

function Find-Installed {
    # The Fission 180 installer writes HKLM (all users) or HKCU (current user)
    # \SOFTWARE\Fission180<version> with the install folder as its default value
    # (package/WindowsInstaller/include/declarations.nsh, APP_REGKEY). Returns the folders
    # that still exist. A FreeCAD installation uses SOFTWARE\FreeCAD<version>: not matched.
    $found = @()
    foreach ($hive in @("HKLM:\SOFTWARE", "HKCU:\SOFTWARE")) {
        try {
            $keys = @(Get-ChildItem -Path $hive -ErrorAction SilentlyContinue |
                Where-Object { $_.PSChildName -match '^Fission180\d*$' })
            foreach ($key in $keys) {
                $dir = (Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue).'(default)'
                if ($dir -and (Test-Path -LiteralPath (Join-Path $dir "bin")) -and (Test-Path -LiteralPath (Join-Path $dir "Mod")) -and
                    ($found -notcontains $dir)) {
                    $found += $dir
                }
            }
        } catch { }
    }
    return $found
}

function Program-Name($folder) {
    # The program inside: Fission180.exe since the branding pass, FreeCAD.exe before it.
    foreach ($name in @("Fission180.exe", "FreeCAD.exe", "freecad.exe")) {
        if (Test-Path -LiteralPath (Join-Path (Join-Path $folder "bin") $name)) { return $name }
    }
    return ""
}

function Running-From($folder) {
    # The processes whose program is inside $folder (not in a folder whose name only starts the
    # same: C:\Fission180-beta next to C:\Fission180).
    $inside = $folder.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    return @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        try { $_.Path -and $_.Path.StartsWith($inside, [System.StringComparison]::OrdinalIgnoreCase) } catch { $false }
    })
}

function Update-AppsList($folder, $versionFile) {
    # Windows' list of installed apps shows the version the installer wrote (DisplayName,
    # DisplayVersion: package/WindowsInstaller/setup/configure.nsh). A quick update changes only
    # Mod\Fission180, so it writes the module's new VERSION there too: after 0.1.0-beta.4.0.1 the
    # list still said 0.1.0-beta.3.3. Only the entry whose uninstaller is in $folder; never
    # stops the update (a portable build has no entry; a folder without rights is told).
    try {
        if (-not (Test-Path -LiteralPath $versionFile)) { return }
        $version = ([string](Get-Content -LiteralPath $versionFile -TotalCount 1)).Trim()
        if ($version -eq "") { return }
        $inside = $folder.TrimEnd('\', '/') + "\"
        foreach ($hive in @("HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")) {
            $keys = @(Get-ChildItem -Path $hive -ErrorAction SilentlyContinue |
                Where-Object { $_.PSChildName -like "Fission180*" })
            foreach ($key in $keys) {
                $props = Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue
                if ($null -eq $props) { continue }
                $uninstall = [string]$props.UninstallString
                if ($uninstall.IndexOf($inside, [System.StringComparison]::OrdinalIgnoreCase) -lt 0) { continue }
                $old = [string]$props.DisplayVersion
                if ($old -eq $version) { continue }
                $name = [string]$props.DisplayName
                if ($old -ne "" -and $name.Contains($old)) { $name = $name.Replace($old, $version) }
                Set-ItemProperty -LiteralPath $key.PSPath -Name "DisplayVersion" -Value $version -ErrorAction Stop
                if ($name -ne "") {
                    Set-ItemProperty -LiteralPath $key.PSPath -Name "DisplayName" -Value $name -ErrorAction Stop
                }
                Write-Host "[Fission 180] Windows' list of installed apps now says $version (was $old)"
            }
        }
    } catch {
        Write-Host "[Fission 180] could not put the new version in Windows' list of installed apps: $($_.Exception.Message)"
    }
}

function Is-Admin {
    try {
        $id = [Security.Principal.WindowsIdentity]::GetCurrent()
        return (New-Object Security.Principal.WindowsPrincipal $id).IsInRole(
            [Security.Principal.WindowsBuiltInRole]::Administrator)
    } catch { return $false }
}

function Can-Write($folder) {
    $probe = Join-Path $folder (".fission180-write-test-" + [guid]::NewGuid().ToString("N"))
    try {
        [IO.File]::WriteAllText($probe, "x")
        Remove-Item -LiteralPath $probe -Force
        return $true
    } catch { return $false }
}

function Copy-Tree($from, $to, [switch]$Tolerant) {
    # Copies every file from $from into $to, overwriting (also read-only files). Tolerant (the
    # put-back after a failed update): a file that cannot be written is told and skipped.
    $count = 0
    $fromFull = (Resolve-Path -LiteralPath $from).Path.TrimEnd('\', '/')
    foreach ($item in Get-ChildItem -LiteralPath $fromFull -Recurse -Force) {
        $rel = $item.FullName.Substring($fromFull.Length).TrimStart('\', '/')
        $dest = Join-Path $to $rel
        if ($item.PSIsContainer) {
            if (-not (Test-Path -LiteralPath $dest)) { New-Item -ItemType Directory -Path $dest -Force | Out-Null }
            continue
        }
        $parent = Split-Path -Parent $dest
        if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
        if (Test-Path -LiteralPath $dest) {
            $old = Get-Item -LiteralPath $dest -Force
            if ($old.IsReadOnly) { $old.IsReadOnly = $false }
        }
        try {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Force
        } catch {
            if ($Tolerant) { Write-Host "[Fission 180] could not put back $dest ($($_.Exception.Message))"; continue }
            throw "Could not write $dest. $($_.Exception.Message)"
        }
        $count++
    }
    return $count
}

function Remove-Leftovers($newRoot, $installed) {
    # Deletes files that the new version no longer has (old .py files, __pycache__).
    $installedFull = (Resolve-Path -LiteralPath $installed).Path.TrimEnd('\', '/')
    $removed = 0
    $files = @(Get-ChildItem -LiteralPath $installedFull -Recurse -Force -File)
    foreach ($file in $files) {
        $rel = $file.FullName.Substring($installedFull.Length).TrimStart('\', '/')
        if (-not (Test-Path -LiteralPath (Join-Path $newRoot $rel))) {
            try {
                if ($file.IsReadOnly) { $file.IsReadOnly = $false }
                Remove-Item -LiteralPath $file.FullName -Force
                $removed++
            } catch { Write-Host "[Fission 180] could not remove old file $($file.FullName) (harmless)" }
        }
    }
    # Empty folders left behind, deepest first.
    $dirs = @(Get-ChildItem -LiteralPath $installedFull -Recurse -Force -Directory |
        Sort-Object { $_.FullName.Length } -Descending)
    foreach ($dir in $dirs) {
        if (@(Get-ChildItem -LiteralPath $dir.FullName -Force).Count -eq 0) {
            try { Remove-Item -LiteralPath $dir.FullName -Force } catch { }
        }
    }
    return $removed
}

function Remove-PythonCache($folder) {
    # What Python compiled of the old version: it goes anyway, and is not wanted in the backup (65 MB).
    foreach ($dir in @(Get-ChildItem -LiteralPath $folder -Recurse -Force -Directory -Filter "__pycache__")) {
        try { Remove-Item -LiteralPath $dir.FullName -Recurse -Force } catch { }
    }
}

function Compile-Python($root) {
    # Python's bytecode for the new files, made while this may write here: started normally, Fission 180 may
    # not write in C:\Program Files, and compiled a thousand files again at every start (5 seconds).
    # Without it all works as before, so nothing that goes wrong here stops an update.
    $python = Join-Path $root "bin\python.exe"
    $tool = Join-Path $PSScriptRoot "compile_bundle.py"
    if (-not ((Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath $tool))) { return }
    $folder = $root.TrimEnd('\', '/')  # (a \ before the closing quote would take the quote along)
    $before = $ErrorActionPreference
    $ErrorActionPreference = "Continue"  # (Windows PowerShell 5.1 stops at a program's first error line)
    try {
        & $python -I $tool $folder 2>&1 | ForEach-Object { Write-Host "$_" }
    } catch {
        Write-Host "[Fission 180] the new files were not compiled ($($_.Exception.Message)): harmless"
    } finally {
        $ErrorActionPreference = $before
    }
}

function Is-Link($item) {
    return [bool]($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
}

function Remove-Folder($folder) {
    # The folder with all that is in it. A link in it goes, never what it leads to (Remove-Item -Recurse of
    # Windows PowerShell 5.1 went through links). Returns the files and folders that stayed.
    $stayed = 0
    foreach ($item in @(([IO.DirectoryInfo]$folder).GetFileSystemInfos())) {
        try {
            if (($item -is [IO.DirectoryInfo]) -and -not (Is-Link $item)) {
                $stayed += Remove-Folder $item.FullName
            } else {
                if (-not (Is-Link $item)) { $item.Attributes = [IO.FileAttributes]::Normal }  # (a read-only file)
                $item.Delete()
            }
        } catch { $stayed += 1 }
    }
    if ($stayed -eq 0) { try { [IO.Directory]::Delete($folder) } catch { $stayed += 1 } }
    return $stayed
}

function Remove-OldCopies($backups, $newest) {
    # Each update copies the old version (110 MB), and nothing took the copies away again. The copies of the two
    # last versions stay: of the one that was just replaced, and of the one before it, for when the update before
    # this one had stopped half way. Two different ones: an update tried twice copies the same version twice (both
    # stay, as nothing says which of them is whole). Only a folder that this script made is touched: named by date
    # and time, with InitGui.py and VERSION in it, no link. $newest: the copy just made. Nothing in here stops an update.
    $mark = ".removing"  # (a copy that is being removed is no copy to go back to: it gets another name first)
    try {
        $backups = (Get-Item -LiteralPath $backups -Force).FullName  # (.NET reads a path without a drive its own way)
        $newest = (Get-Item -LiteralPath $newest -Force).FullName
        $copies = @()
        foreach ($dir in @(([IO.DirectoryInfo]$backups).GetDirectories())) {
            if (Is-Link $dir) { continue }
            if ($dir.Name -match ('^\d{8}-\d{6}' + [regex]::Escape($mark) + '$')) {
                [void](Remove-Folder $dir.FullName)  # (what the last update could not remove)
                continue
            }
            if ($dir.Name -notmatch '^\d{8}-\d{6}$') { continue }
            $said = Join-Path $dir.FullName "VERSION"
            if (-not ((Test-Path -LiteralPath (Join-Path $dir.FullName "InitGui.py") -PathType Leaf) -and
                    (Test-Path -LiteralPath $said -PathType Leaf))) { continue }
            $version = ([IO.File]::ReadAllText($said)).Trim()
            if ($version -eq "") { continue }
            $copies += New-Object PSObject -Property @{ Path = $dir.FullName; Name = $dir.Name; Version = $version
                Last = ($dir.FullName -eq $newest) }
        }
        $keep = @()
        foreach ($copy in @($copies | Sort-Object -Property Last, Name -Descending)) {
            if ($keep -contains $copy.Version) { continue }
            if ($keep.Count -lt 2) { $keep += $copy.Version; continue }
            try {
                [IO.Directory]::Move($copy.Path, $copy.Path + $mark)  # (all or nothing: refused while a file in it is open)
                $stayed = Remove-Folder ($copy.Path + $mark)
                $rest = ""
                if ($stayed -gt 0) { $rest = " ($stayed files are in use: the next update removes them)" }
                Write-Host "[Fission 180] the old copy $($copy.Name) of version $($copy.Version) is removed$rest"
            } catch {
                Write-Host "[Fission 180] the old copy $($copy.Name) could not be removed ($($_.Exception.Message)): harmless"
            }
        }
    } catch {
        Write-Host "[Fission 180] the old copies were not looked through ($($_.Exception.Message)): harmless"
    }
}

$accessHelp = ("Windows did not allow Fission 180's files to be changed. Try this: (1) close Fission 180 " +
    "(also check Task Manager for 'Fission180' or 'FreeCAD'), (2) close every File Explorer window " +
    "showing the Fission 180 folder, (3) right-click install_update.cmd > 'Run as administrator'. " +
    "An installed Fission 180 (C:\Program Files\Fission180) always needs the administrator step; " +
    "the portable build in a normal folder such as C:\Fission180 does not.")

$script:backup = ""  # the copy of the old version, once made (Quiet puts it back on a failure)
$script:current = ""
try {
    Write-Host "[Fission 180] quick update, PowerShell $($PSVersionTable.PSVersion)"
    if ($WaitPid -gt 0) {
        Write-Host "[Fission 180] waiting for Fission 180 (process $WaitPid) to close..."
        if (-not (Wait-ForProcess $WaitPid)) {
            Finish $false "Fission 180 did not close (process $WaitPid is still running), so nothing was changed."
        }
        Write-Host "[Fission 180] Fission 180 has closed"
    }
    if ($RunInstaller -ne "") {
        # A full-installer update: Fission 180 has quit, the person sees the normal installer.
        if (-not (Test-Path -LiteralPath $RunInstaller)) { Finish $false "The installer is not there: $RunInstaller" }
        Write-Host "[Fission 180] starting the installer $RunInstaller"
        Start-Process -FilePath $RunInstaller
        Finish $true "The installer was started."
    }
    $source = Join-Path $here "Fission180"
    if (-not (Test-Path -LiteralPath (Join-Path $source "InitGui.py"))) {
        Finish $false ("The 'Fission180' folder is not next to this script. Unzip the whole download first " +
            "(right-click the .zip > Extract All), then run install_update.cmd from the unzipped folder.")
    }

    if ($Target -eq "" -and $Quiet) { Finish $false "No -Target given; nothing changed." }
    if ($Target -eq "") {
        # An installed Fission 180 is found by itself; the picker is for the portable build.
        $installed = @(Find-Installed)
        if ($installed.Count -eq 1) {
            Write-Host "[Fission 180] found the installed Fission 180 in $($installed[0])"
            $answer = Read-Host "Update it? (Enter = yes, n = pick another folder)"
            if ($answer -notmatch '^[nN]') { $Target = $installed[0] }
        } elseif ($installed.Count -gt 1) {
            Write-Host "[Fission 180] several Fission 180 installations found; pick the one to update:"
            $installed | ForEach-Object { Write-Host "    $_" }
        }
    }
    if ($Target -eq "") { $Target = Pick-Folder }
    if ($Target -eq "") { Finish $false "No folder picked; nothing changed." }
    # Accept the Mod folder, the bin folder or Mod\Fission180 too, and go up to the Fission 180 folder.
    $Target = $Target.TrimEnd('\', '/')
    $leaf = Split-Path -Leaf $Target
    if ($leaf -eq "Fission180" -and (Split-Path -Leaf (Split-Path -Parent $Target)) -eq "Mod") {
        $Target = Split-Path -Parent $Target
        $leaf = "Mod"
    }
    if ($leaf -eq "Mod" -or $leaf -eq "bin") { $Target = Split-Path -Parent $Target }
    Write-Host "[Fission 180] Fission 180 folder: $Target"

    $mod = Join-Path $Target "Mod"
    $current = Join-Path $mod "Fission180"
    if (-not (Test-Path -LiteralPath (Join-Path $Target "bin"))) {
        Finish $false "No 'bin' folder in $Target. Pick the Fission 180 folder itself (it contains 'bin' and 'Mod')."
    }
    if (-not (Test-Path -LiteralPath $mod)) { Finish $false "No 'Mod' folder in $Target." }
    $program = Program-Name $Target
    if ($program -eq "") {
        Finish $false ("No Fission180.exe or FreeCAD.exe in $Target\bin. Pick the Fission 180 folder " +
            "(installed: C:\Program Files\Fission180; portable: the unzipped folder).")
    }
    Write-Host "[Fission 180] program: bin\$program"

    $running = @(Running-From $Target)
    # Fission 180's own python.exe running alone is the AI connector (fission180_mcp.py): Claude
    # Desktop, Gemini CLI or Claude Code start it and keep it while they run, Fission 180 closed
    # or not. Stopping it is harmless: the AI app starts it again when it is opened again.
    $helpers = @($running | Where-Object { $_.ProcessName -like "python*" })
    if ($running.Count -gt 0 -and $helpers.Count -eq $running.Count) {
        Write-Host ("[Fission 180] Fission 180's AI connector is running ($($helpers.Count) python): an AI " +
            "app you set up (Claude Desktop, Gemini CLI, Claude Code) started it.")
        $answer = "y"
        if (-not $NoPause) {
            $answer = Read-Host "Stop it now? The AI app starts it again next time. (Enter = yes, n = no)"
        }
        if ($answer.Trim().ToLower() -ne "n") {
            foreach ($p in $helpers) {
                try { Stop-Process -Id $p.Id -Force -ErrorAction Stop } catch { }
            }
            Start-Sleep -Seconds 1
            $running = @(Running-From $Target)
        }
    }
    if ($running.Count -gt 0) {
        $what = $running[0].ProcessName
        if ($what -like "python*") {
            Finish $false ("Fission 180's AI connector is still running (python): quit Claude Desktop " +
                "(right-click its icon by the clock > Quit), Gemini CLI or Claude Code, then run this again.")
        }
        Finish $false ("Fission 180 is still running ($what). Close it, then run this again.")
    }

    # Folders such as C:\Program Files need administrator rights: ask Windows for them once.
    if (-not ((Can-Write $mod) -and (Can-Write $Target))) {
        if (-not $Elevated -and -not (Is-Admin)) {
            Write-Host "[Fission 180] this folder needs administrator rights; Windows will ask for permission..."
            try { Stop-Transcript | Out-Null } catch { }
            $argList = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$($MyInvocation.MyCommand.Path)`"",
                "-Target", "`"$Target`"", "-Elevated")
            if ($Quiet) {
                # The elevated copy does the work and tells its result by its exit code; this one
                # (not an administrator) starts Fission 180 again, so Fission 180 does not run elevated.
                $argList += @("-Quiet", "-NoDialog")
                try { [IO.File]::Delete($ready) } catch { }
                $stale = Test-Path -LiteralPath $ready  # (of an earlier update, and it cannot be deleted: it says nothing)
                try {
                    $child = Start-Process -FilePath "powershell.exe" -ArgumentList $argList -Verb RunAs -PassThru -WindowStyle Hidden
                } catch {
                    try { Start-Transcript -Path $log -Append | Out-Null } catch { }
                    Finish $false ("Administrator permission was not given. " + $accessHelp)
                }
                try { [void]$child.Handle } catch { }  # (taken while it runs, or its exit code may be lost)
                $said = "[Fission 180] Fission 180 was not started again"
                $installed = (-not $stale) -and (Wait-ForInstalled $child.Id)
                if (-not $installed) {
                    try { $child.WaitForExit() } catch { [void](Wait-ForProcess $child.Id) }
                    if (-not (Has-Installed $child $source $current)) {
                        try { Start-Transcript -Path $log -Append | Out-Null } catch { }
                        Finish $false "The update could not be installed (see the log); the old version was put back."
                    }
                }
                if ($Restart) {
                    try {
                        Start-Program $Target $program
                        $said = "[Fission 180] Fission 180 started again"
                    } catch { $said = "[Fission 180] could not start Fission 180 again: $($_.Exception.Message)" }
                }
                try { $child.WaitForExit() } catch { }  # (the log is the other one's until then)
                try { Start-Transcript -Path $log -Append | Out-Null } catch { }
                Write-Host $said
                Finish $true "Update installed."
            }
            try {
                Start-Process -FilePath "powershell.exe" -ArgumentList $argList -Verb RunAs -Wait
                Write-Host "[Fission 180] the administrator window has finished; its result is in $log"
                if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
                exit 0
            } catch {
                try { Start-Transcript -Path $log -Append | Out-Null } catch { }
                Finish $false ("Administrator permission was not given. " + $accessHelp)
            }
        }
        Finish $false $accessHelp
    }

    if (Test-Path -LiteralPath $current) {
        Remove-PythonCache $current
        # Keep a copy of the old version (copying works even when renaming the folder is blocked).
        $backups = Join-Path $Target "Fission180-backups"
        if (-not (Test-Path -LiteralPath $backups)) { New-Item -ItemType Directory -Path $backups -Force | Out-Null }
        $backup = Join-Path $backups (Get-Date -Format "yyyyMMdd-HHmmss")
        Write-Host "[Fission 180] keeping a copy of the old version in $backup ..."
        Copy-Item -LiteralPath $current -Destination $backup -Recurse -Force
        if ($Quiet) {
            # The put-back after a failure trusts this copy: it must be complete (a partly made
            # one would make it delete files that were never saved).
            $have = @(Get-ChildItem -LiteralPath $current -Recurse -Force -File).Count
            $kept = @(Get-ChildItem -LiteralPath $backup -Recurse -Force -File).Count
            if ($have -ne $kept) {
                throw "The copy of the old version is not complete ($kept of $have files), so nothing was changed."
            }
        }
        $script:backup = $backup
        $script:current = $current
    } else {
        New-Item -ItemType Directory -Path $current -Force | Out-Null
    }

    $copied = Copy-Tree $source $current
    $removed = Remove-Leftovers $source $current
    Write-Host "[Fission 180] $copied files installed, $removed old files removed"

    # The module's old name: a Mod\SciForge left next to Mod\Fission180 would load as well (two
    # workbenches). It goes into the backups folder (src/Mod/Fission180/fission180/legacy.py).
    $oldModule = Join-Path $mod "SciForge"
    if (Test-Path -LiteralPath $oldModule) {
        $backups = Join-Path $Target "Fission180-backups"
        if (-not (Test-Path -LiteralPath $backups)) { New-Item -ItemType Directory -Path $backups -Force | Out-Null }
        $oldDest = Join-Path $backups ("SciForge-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
        try {
            Move-Item -LiteralPath $oldModule -Destination $oldDest -Force
            Write-Host "[Fission 180] the old SciForge module moved to $oldDest"
        } catch {
            Write-Host "[Fission 180] could not move the old SciForge module ($($_.Exception.Message)): delete $oldModule by hand"
        }
    }

    $info = Join-Path $current "fission180\build_info.py"
    if (Test-Path -LiteralPath $info) { Get-Content -LiteralPath $info | Select-String "COMMIT|DATE" | ForEach-Object { Write-Host "[Fission 180] $_" } }
    Update-AppsList $Target (Join-Path $current "VERSION")
    Compile-Python $Target
    if ($Restart -and -not $Elevated) {
        try {
            Start-Program $Target $program
            Write-Host "[Fission 180] Fission 180 started again"
        } catch { Write-Host "[Fission 180] could not start Fission 180 again: $($_.Exception.Message)" }
        if ($script:backup -ne "") { Remove-OldCopies (Split-Path -Parent $script:backup) $script:backup }
        Finish $true "Update installed. Fission 180 is starting again."
    }
    if ($Elevated) { try { [IO.File]::WriteAllText($ready, "") } catch { } }  # (Fission 180 starts now: Wait-ForInstalled)
    if ($script:backup -ne "") { Remove-OldCopies (Split-Path -Parent $script:backup) $script:backup }
    Finish $true "Update installed. Start Fission 180 again."
} catch {
    $msg = $_.Exception.Message
    $line = $_.InvocationInfo.ScriptLineNumber
    if ($Quiet -and $script:backup -ne "") {
        # Nobody is watching: put the old version back before telling what went wrong.
        try {
            Write-Host "[Fission 180] putting the old version back from $($script:backup) ..."
            $back = Copy-Tree $script:backup $script:current -Tolerant
            $gone = Remove-Leftovers $script:backup $script:current
            Write-Host "[Fission 180] old version back: $back files restored, $gone new files removed"
        } catch { Write-Host "[Fission 180] could not put the old version back: $($_.Exception.Message)" }
    }
    if ($_.Exception -is [UnauthorizedAccessException] -or $msg -match "denied|being used by another process") {
        Finish $false ("Something went wrong: $msg (line $line). " + $accessHelp)
    }
    Finish $false ("Something went wrong: $msg (line $line)")
}
