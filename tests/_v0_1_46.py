"""Helper of the tests: a live template file as it was before template 0.1.46.

Template 0.1.46 moves the Tools pin (`LC_TOOLS_PIN` in post_install.sh / .bat) from v0.3.0-alpha.5 to v0.3.0-alpha.6. The tests of the older
migrations compare with the live files; `before_0_1_46` gives the bytes of a live file with the pin moved back, so they keep checking what they
checked. The move itself is tested in test_template_sync_0_1_46.py.
"""
from __future__ import annotations

from pathlib import Path

from _v0_1_47 import before_0_1_47

PIN_0_1_45 = "v0.3.0-alpha.5"
PIN_0_1_46 = "v0.3.0-alpha.6"
PINNED_FILES = (Path("app/bash_bat_scripts/post_install.sh"), Path("app/bash_bat_scripts/post_install.bat"))


def before_0_1_46(relative: Path | str, data: bytes) -> bytes:
    """`data` (a live template file at `relative`) with the 0.1.46 pin moved back; any other file is returned as it is."""
    data = before_0_1_47(relative, data)
    if Path(relative) not in PINNED_FILES:
        return data
    return data.replace(PIN_0_1_46.encode(), PIN_0_1_45.encode())
