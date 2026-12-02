# Template 0.1.43: installers use LabConstrictor-Tools v0.3.0-alpha.5

Design note for the 0.1.43 migration (`.template_sync/migrations/v0_1_42_to_v0_1_43.py`). Context: [LabConstrictor-Tools #172](https://github.com/CellMigrationLab/LabConstrictor-Tools/pull/172).

## Why

With LabConstrictor-Tools v0.3.0-alpha.4, the tool worker could stay alive after a run when a tool's library left a non-daemon thread running
(PyTorch Lightning, CUDA). Fiji waited 10 s after every run for the worker to leave and then killed it (exit 137), so every Fiji run of
LabConstrictor-CAREamics on a GPU took 10 s longer than the work itself. v0.3.0-alpha.5 makes the worker leave within 3 s after the host closes
its stdin, whatever threads are still running. Nothing changes for tools; the host simply gets its worker back sooner.

## What changes in an app repository

* `LC_TOOLS_PIN` in `app/bash_bat_scripts/post_install.sh` and `post_install.bat` moves from `v0.3.0-alpha.4` to `v0.3.0-alpha.5`, only when the
  line still holds the template's old value. A pin you set yourself is left as it is, and the sync log says so.

Nothing else changes. The new pin reaches users with the app's next release. The tag `v0.3.0-alpha.5` must exist before such an installer is used.
