# Template 0.1.47: the Windows uninstall stops the app's running processes

Design note for the 0.1.47 migration (`.template_sync/migrations/v0_1_46_to_v0_1_47.py`).

## Why

Testers of LabConstrictor-CAREamics 0.0.5 uninstalled the app on two Windows 11 computers. Both times, part of the app folder
(`%LOCALAPPDATA%\<app>`) stayed behind: `python.exe`, `python3.dll`, `python312.dll`, the Visual C++ runtime DLLs and the folders `DLLs`,
`Lib`, `Library` and `<app>`. That was 433 MB on one computer and 4.1 GB on the other. Jupyter was still open.

Windows cannot delete a file that a running process uses. The uninstaller marks such files for deletion at the next restart, but Windows
does that only for an administrator, and the apps are installed for one user. The installer round trip of the template CI
(`.github/workflows/installer_roundtrip.yml`, `--busy`) showed the same thing with one Python process of the app running: those files stayed,
even after the process ended.

## What changes

`app/bash_bat_scripts/pre_uninstall.bat` now ends with one PowerShell command (after three REM lines and the app folder, which is the folder of
the script) that:

* stops every process whose program is inside the app folder: a Jupyter server and its kernels, a Napari or Fiji tool worker, any other
  Python of the app;
* leaves the uninstaller alone: its own process chain, `_conda.exe` and `Uninstall-*.exe`;
* waits up to 15 s for each process to end;
* writes what it stopped to `%TEMP%\labconstrictor_pre_uninstall.log`, which the uninstaller also shows.

The uninstall then removes the whole folder. Notebook edits made since Jupyter's last autosave (every 2 minutes by default) are lost. The
installer round trip checks this on Windows: a running Python of the app is stopped, and the folder is gone.

Linux and macOS do not change: a running process does not stop the removal of its files there.

## What the migration does

It adds the six lines just before the line `echo Pre-uninstall completed!` of `pre_uninstall.bat`, keeping the file's line endings. A
script that already has them is left as it is. So is a script without that line (SKIPPED: add the lines by hand). The change reaches users
with the app's next release.

## Removing what an older uninstall left

Close Jupyter, Napari and Fiji (or restart the computer), then delete the folder `%LOCALAPPDATA%\<app>`. It holds only the app's program files;
notebooks, models and results are in the app's data folder, which the uninstall keeps.
