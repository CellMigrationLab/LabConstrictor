"""Helper of the tests: a live template file as it was before template 0.1.42.

Template 0.1.42 replaces bump_version.py whole (FILES of the migration) and changes one line of environment.yaml (`- menuinst>=2` to
`- menuinst>=2,!=2.5.2`). The tests of the older migrations compare with the live files; `before_0_1_42` gives the bytes of a live file
without the 0.1.42 change (the frozen 0.1.41 copy when the file is the 0.1.42 file; the menuinst line put back), so they keep checking what
they checked. The 0.1.42 changes are tested in test_template_sync_0_1_42.py.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from _v0_1_43 import before_0_1_43

ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = ROOT / ".template_sync/migrations/v0_1_41_to_v0_1_42.py"


def _migration() -> ModuleType:
    spec = importlib.util.spec_from_file_location("migration_0_1_42_for_older_tests", MIGRATION_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {MIGRATION_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def before_0_1_42(relative: Path | str, data: bytes) -> bytes:
    """`data` (a live template file at `relative`) without the 0.1.42 change; any other file is returned as it is."""
    data = before_0_1_43(relative, data)
    migration = _migration()
    relative = Path(relative)
    if relative != migration.ENVIRONMENT and relative not in migration.FILES:
        return data
    text = data.decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    text = text.replace("\r\n", "\n")
    if relative == migration.ENVIRONMENT:
        lines = text.split("\n")
        for index, line in enumerate(lines):
            match = migration.MENUINST_LINE_RE.match(line)
            if match and match.group("spec").strip() == migration.MENUINST_NEW:
                lines[index] = f"{match.group('head')}{migration.MENUINST_OLD}{match.group('tail')}"
        return "\n".join(lines).replace("\n", newline).encode("utf-8")
    # Only the 0.1.42 file is swapped back: older helpers may run this chain again on text that is already older.
    if text != (migration.RESOURCE_ROOT / relative).read_bytes().decode("utf-8").replace("\r\n", "\n"):
        return data
    previous = (migration.PREVIOUS_ROOT / relative).read_bytes().decode("utf-8").replace("\r\n", "\n")
    return previous.replace("\n", newline).encode("utf-8")
