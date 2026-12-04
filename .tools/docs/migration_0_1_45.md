# Template 0.1.45: one entry per app in Windows "Installed apps"

Design note for the 0.1.45 migration (`.template_sync/migrations/v0_1_44_to_v0_1_45.py`).

## Why

On Windows, an installed app had two entries in *Settings > Apps > Installed apps*: the one `post_install.bat` wrote (key `<app>`, shown as
the app's name) and the one constructor writes for every installer (key and name `<app> <version> (Python 3.x 64-bit)`). Both pointed to
the same `Uninstall-<app>.exe`. The uninstaller removes only the first entry whose uninstaller is its own, and Windows lists the shorter key
first, so after an uninstall the "(Python ...)" entry stayed. Removing it failed: its uninstaller was gone. Testers of LabConstrictor-CAREamics
0.0.5 found it on two Windows 11 computers.

Constructor writes its entry after `post_install` runs, so `post_install` cannot change it. The fix is one entry, the installer's own:

* `post_install.bat` writes no entry any more.
* At each release, `.tools/python/bump_constructor.py` writes two lines in `construct.yaml`: `uninstall_name: "<app>"` (the entry's name; constructor's
  default adds the version and "(Python 3.x 64-bit)") and `company: "<owner>"` (shown as the publisher; `GITHUB_REPOSITORY_OWNER` of the
  release workflow), as the removed block did. The version comes from `construct.yaml` and the icon from the installer, as before.
  An installer built outside the release workflow has constructor's default name and publisher.

## What changes in an app repository

* `.tools/python/bump_constructor.py` is replaced by the 0.1.45 file when it is still the template file last shipped (with the app's name in
  place of `PROJECT_NAME`). A file you changed is left as it is, and the sync log says what to do by hand.
* In `app/bash_bat_scripts/post_install.bat`, the Windows Apps-list block (from `SET "ARP_KEY=...` to the `reg add ... /v NoRepair` line) is
  replaced by three `REM` lines. A block you changed is left as it is, and the sync log says what to do by hand.

`construct.yaml` changes at the next release. Both changes reach users with the app's next release.

## An app installed before

Its uninstaller is the old one. After uninstalling it, a stale "<app> <version> (Python 3.x 64-bit)" entry may stay. To remove it, run in
PowerShell (it lists the entries of the app first; replace `<app>` with the app's name):

```
Get-ChildItem HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall | Where-Object { $_.GetValue('DisplayName') -like '*<app>*' } | Select-Object PSChildName, @{n='Uninstaller';e={$_.GetValue('UninstallString')}}
```

then, for an entry whose uninstaller file no longer exists:

```
Remove-Item "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\<the PSChildName shown>"
```
