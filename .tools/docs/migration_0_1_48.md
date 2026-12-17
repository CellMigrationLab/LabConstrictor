# Template 0.1.48: installers install LabConstrictor-Tools from PyPI

Design note for the 0.1.48 migration (`.template_sync/migrations/v0_1_47_to_v0_1_48.py`). Context: [labconstrictor-tools on PyPI](https://pypi.org/project/labconstrictor-tools/).

## Why

LabConstrictor-Tools is on PyPI as `labconstrictor-tools` since `v0.3.0-alpha.6` (version 0.3.0a6), and its release workflow publishes every
later release there. Until now the installers downloaded the GitHub archive of the pinned tag, because the package was not on PyPI. Installing
from PyPI gives pip a wheel, works with a PyPI mirror or proxy set in the user's pip configuration, and is how every other package of the app
is installed.

## What changes in an app repository

* In `app/bash_bat_scripts/post_install.sh` and `post_install.bat` the default Tools source becomes `labconstrictor-tools==<pin>` instead of
  `https://github.com/CellMigrationLab/LabConstrictor-Tools/archive/refs/tags/<pin>.zip`. The two comment lines above the pin that said the
  package is not on PyPI yet are replaced.
* `LC_TOOLS_PIN` does not change and stays the release tag: pip reads `v0.3.0-alpha.6` as the version 0.3.0a6. An app's own CI that builds the
  archive address from `LC_TOOLS_PIN` keeps working.
* `LC_TOOLS_SPEC` still replaces the default source when it is set.

The source changes only when the script still has the template's archive address exactly once and pins one tag from `v0.3.0-alpha.6` on.
Older tags are not on PyPI, so a script that pins one keeps the archive address, and the sync log says how to move the pin. A script with its
own source, several pin lines or no Tools hook stays as it is, with a note. A second run changes nothing.

The change reaches users with the app's next release.
