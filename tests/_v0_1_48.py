"""Helper of the tests: a live template file as it was before template 0.1.48.

Template 0.1.48 installs Tools from PyPI: in post_install.sh / .bat the default source `labconstrictor-tools==<pin>` replaces the GitHub archive
address and two comment lines change. The tests of the older migrations compare with the live files;
`before_0_1_48` gives the bytes of a live file with those changes undone, so they keep checking what they checked. The change itself is tested
in test_template_sync_0_1_48.py.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = ROOT / ".template_sync/migrations/v0_1_47_to_v0_1_48.py"
POST_INSTALL = (Path("app/bash_bat_scripts/post_install.sh"), Path("app/bash_bat_scripts/post_install.bat"))


def _migration() -> ModuleType:
    spec = importlib.util.spec_from_file_location("migration_0_1_48_helper", MIGRATION_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def before_0_1_48(relative: Path | str, data: bytes) -> bytes:
    """`data` (a live template file at `relative`) without the 0.1.48 changes; any other file is returned as it is."""
    if Path(relative) not in POST_INSTALL:
        return data
    migration = _migration()
    text = data.decode("utf-8")
    text = text.replace(migration.NEW_SH_SOURCE, migration.OLD_SH_SOURCE).replace(migration.NEW_BAT_SOURCE, migration.OLD_BAT_SOURCE)
    # The two lines are undone together: the old second line ends with the new one, so undoing it alone would not be idempotent (the
    # helpers of the older tests may run this twice on the same bytes).
    new_pair = re.compile(r"(?m)^([ \t]*(?:#|REM) )" + re.escape(migration.NEW_COMMENT[0]) + r"(\r?\n)([ \t]*(?:#|REM) )" + re.escape(migration.NEW_COMMENT[1]) + r"(\r?\n)")
    text = new_pair.sub(lambda m: f"{m[1]}{migration.OLD_COMMENT[0]}{m[2]}{m[3]}{migration.OLD_COMMENT[1]}{m[4]}", text)
    return text.encode("utf-8")
