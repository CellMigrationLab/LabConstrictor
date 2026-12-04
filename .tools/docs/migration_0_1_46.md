# Template 0.1.46: installers use LabConstrictor-Tools v0.3.0-alpha.6

Design note for the 0.1.46 migration (`.template_sync/migrations/v0_1_45_to_v0_1_46.py`). Context: [LabConstrictor-Tools #177](https://github.com/CellMigrationLab/LabConstrictor-Tools/pull/177).

## Why

In Fiji, a tool's form comes back after every run started from the menu, so the same tool can run again without the choosers. After a long
training (LabConstrictor-CAREamics) testers read the form coming back as a fault. LabConstrictor-Tools v0.3.0-alpha.6 adds
`@tool(..., run_again=False)`: Fiji v0.1.0-alpha.11 then does not show that tool's form again after a run that completed (after a failed or
cancelled run it still does). Nothing changes for other tools, and an older Fiji ignores the setting.

## What changes in an app repository

* `LC_TOOLS_PIN` in `app/bash_bat_scripts/post_install.sh` and `post_install.bat` moves from `v0.3.0-alpha.5` to `v0.3.0-alpha.6`, only when the
  line still holds the template's old value. A pin you set yourself is left as it is, and the sync log says so.

Nothing else changes. The new pin reaches users with the app's next release. The tag `v0.3.0-alpha.6` must exist before such an installer is used.
