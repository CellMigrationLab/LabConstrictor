@ECHO ON
echo Running pre-uninstall
"%PREFIX%\python.exe" -m labconstrictor_tools unregister --name "PROJECT_NAME" --prefix "%PREFIX%" >NUL 2>&1
IF ERRORLEVEL 1 IF EXIST "%USERPROFILE%\.labconstrictor\apps\PROJECT_NAME.json" echo WARNING: could not remove PROJECT_NAME from the LabConstrictor tools list; if Napari or Fiji still list it, delete the files %USERPROFILE%\.labconstrictor\apps\PROJECT_NAME.json and PROJECT_NAME.schema.json. 1>&2
"%PREFIX%\python.exe" -c "from menuinst.api import remove; import os; remove(os.path.join(r'%PREFIX%', 'PROJECT_NAME', 'notebook_launcher.json'))"
SET "ARP_KEY=HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\UNDERSCORED_PROJECT_NAME"
reg delete "%ARP_KEY%" /f >NUL 2>&1
REM Stop the processes of this app that still run (a Jupyter server and its kernels, a Napari or Fiji tool worker): Windows cannot delete
REM a file a process uses, so the uninstall left the app folder behind (template 0.1.47). Only programs inside this app folder are stopped,
REM never this uninstaller or its own helpers; unsaved notebook edits since the last autosave are lost.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='SilentlyContinue'; $root=[IO.Path]::GetFullPath($env:PREFIX).TrimEnd('\')+'\'; $all=@(Get-CimInstance Win32_Process); $keep=@{}; $id=[int]$PID; while($id -and -not $keep.ContainsKey($id)){ $keep[$id]=1; $id=[int](($all | Where-Object { [int]$_.ProcessId -eq $id } | Select-Object -First 1).ParentProcessId) }; $own=@($all | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($root, [StringComparison]::OrdinalIgnoreCase) -and -not $keep.ContainsKey([int]$_.ProcessId) -and $_.Name -ne '_conda.exe' -and $_.Name -notlike 'Uninstall-*' }); foreach($p in $own){ Write-Output ('Stopping ' + $p.Name + ' (process ' + $p.ProcessId + ') started from ' + $root); Stop-Process -Id ([int]$p.ProcessId) -Force }; foreach($p in $own){ Wait-Process -Id ([int]$p.ProcessId) -Timeout 15 }; if($own.Count -eq 0){ Write-Output 'No process of the app is running' }"
echo Pre-uninstall completed!
SetLocal EnableDelayedExpansion
