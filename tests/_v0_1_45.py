"""Helper of the tests: a live template file as it was before template 0.1.45.

Template 0.1.45 replaces bump_constructor.py whole (FILES of the migration) and removes the Windows Apps-list block of post_install.bat. The tests
of the older migrations compare with the live files; `before_0_1_45` gives the bytes of a live file without the 0.1.45 change, so they keep
checking what they checked. The 0.1.45 change is tested in test_template_sync_0_1_45.py.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from _v0_1_46 import before_0_1_46

ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = ROOT / ".template_sync/migrations/v0_1_44_to_v0_1_45.py"


def _migration() -> ModuleType:
    spec = importlib.util.spec_from_file_location("migration_0_1_45_for_older_tests", MIGRATION_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {MIGRATION_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def before_0_1_45(relative: Path | str, data: bytes) -> bytes:
    """`data` (a live template file at `relative`) without the 0.1.45 change; any other file is returned as it is."""
    data = before_0_1_46(relative, data)
    migration = _migration()
    relative = Path(relative)
    text = data.decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    if relative in migration.FILES:
        if text.replace("\r\n", "\n") != (migration.RESOURCE_ROOT / relative).read_bytes().decode("utf-8").replace("\r\n", "\n"):
            return data
        previous = (migration.PREVIOUS_ROOT / relative).read_bytes().decode("utf-8").replace("\r\n", "\n")
        return previous.replace("\n", newline).encode("utf-8")
    if relative == migration.POST_INSTALL_BAT:
        new_block = newline.join(migration.NEW_ARP_LINES)
        if new_block in text:
            return text.replace(new_block, newline.join(migration.OLD_ARP_TEMPLATE)).encode("utf-8")
    return data
