"""Helper of the tests: a live template file as it was before template 0.1.47.

Template 0.1.47 adds the lines that stop the app's running processes to pre_uninstall.bat. The tests of the older migrations compare with
the live files; `before_0_1_47` gives the bytes of a live file without those lines, so they keep checking what they checked. The change
itself is tested in test_template_sync_0_1_47.py.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

from _v0_1_48 import before_0_1_48

ROOT = Path(__file__).resolve().parents[1]
PRE_UNINSTALL_BAT = Path("app/bash_bat_scripts/pre_uninstall.bat")


def _stop_lines() -> tuple[str, ...]:
    spec = importlib.util.spec_from_file_location("migration_0_1_47_helper", ROOT / ".template_sync/migrations/v0_1_46_to_v0_1_47.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return tuple(module.STOP_LINES)


def before_0_1_47(relative: Path | str, data: bytes) -> bytes:
    """`data` (a live template file at `relative`) without the 0.1.48 changes and the 0.1.47 lines; any other file is returned as it is."""
    data = before_0_1_48(relative, data)
    if Path(relative) != PRE_UNINSTALL_BAT:
        return data
    text = data.decode("utf-8")
    for newline in ("\r\n", "\n"):
        text = text.replace("".join(line + newline for line in _stop_lines()), "")
    return text.encode("utf-8")
