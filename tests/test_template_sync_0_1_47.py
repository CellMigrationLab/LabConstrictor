"""Tests of the 0.1.47 migration: on Windows the uninstall stops the app's running processes (pre_uninstall.bat), so it removes the whole folder."""
from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import warnings
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = ROOT / ".template_sync/migrations/v0_1_46_to_v0_1_47.py"
FILLED = (("UNDERSCORED_PROJECT_NAME", "Cool_App"), ("PROJECT_NAME", "Cool App"))


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MIGRATION = load(MIGRATION_PATH, "migration_0_1_47")
BAT = MIGRATION.PRE_UNINSTALL_BAT


def live(relative: Path) -> bytes:
    return (ROOT / relative).read_bytes()


def filled(data: bytes) -> bytes:
    text = data.decode("utf-8")
    for name, value in FILLED:
        text = text.replace(name, value)
    return text.encode("utf-8")


class TemplateTests(unittest.TestCase):
    def test_the_lines_come_once_just_before_the_last_message(self) -> None:
        lines = live(BAT).decode("utf-8").splitlines()
        start = lines.index(MIGRATION.STOP_LINES[0])
        self.assertEqual(tuple(lines[start : start + len(MIGRATION.STOP_LINES)]), MIGRATION.STOP_LINES)
        self.assertEqual(lines[start + len(MIGRATION.STOP_LINES)], MIGRATION.ANCHOR)
        self.assertEqual(sum(line == MIGRATION.STOP_LINES[0] for line in lines), 1)

    def test_the_command_survives_cmd_and_spares_the_uninstaller(self) -> None:
        command = next(line for line in MIGRATION.STOP_LINES if "powershell.exe" in line)
        self.assertTrue(command.startswith('"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -ExecutionPolicy Bypass -Command "'))
        script = command.split(' -Command "', 1)[1].rsplit('" > ', 1)[0]
        self.assertNotIn('"', script, "one quoted argument: cmd passes it whole")
        for character in ("%", "!"):
            self.assertNotIn(character, script, "cmd would expand it")
        for spared in ("$keep", "'_conda.exe'", "'Uninstall-*'", "$env:LC_APP_ROOT", "StartsWith($root"):
            self.assertIn(spared, script)
        self.assertIn('SET "LC_APP_ROOT=%~dp0"', MIGRATION.STOP_LINES, "the app folder is the folder of pre_uninstall.bat")
        self.assertTrue(command.endswith('> "%TEMP%\\labconstrictor_pre_uninstall.log" 2>&1'))
        for name in ("UNDERSCORED_PROJECT_NAME", "PROJECT_NAME", "BASE_PATH"):
            self.assertNotIn(name, "".join(MIGRATION.STOP_LINES), "no placeholder: the lines are the same in every app")

    def test_every_migration_compiles_without_a_warning(self) -> None:
        """An invalid escape such as \\l in a docstring warns at each sync run (SyntaxWarning), which reads as a fault in the sync log."""
        for path in sorted((ROOT / ".template_sync").rglob("*.py")):
            with self.subTest(file=path.name), warnings.catch_warnings():
                warnings.simplefilter("error")
                compile(path.read_text(encoding="utf-8"), str(path), "exec")

    def test_the_manifest_lists_the_migration_and_the_version(self) -> None:
        text = (ROOT / ".template_sync/manifest.yaml").read_text(encoding="utf-8")
        self.assertRegex(text, r"template_version: 0\.1\.(4[7-9]|[5-9][0-9])\b")
        self.assertIn("script: migrations/v0_1_46_to_v0_1_47.py", text)
        self.assertTrue((ROOT / ".tools/docs/migration_0_1_47.md").is_file())

    def test_the_older_tests_see_the_0_1_46_file(self) -> None:
        from _v0_1_47 import before_0_1_47

        old = before_0_1_47(BAT, live(BAT)).decode("utf-8")
        self.assertNotIn(MIGRATION.STOP_LINES[0], old)
        self.assertIn(MIGRATION.ANCHOR, old)
        self.assertEqual(before_0_1_47("construct.yaml", b"x"), b"x")


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        from _v0_1_47 import before_0_1_47

        self.repo = Path(tempfile.mkdtemp(prefix="lc_0_1_47_"))
        self.bat = self.repo / BAT
        self.bat.parent.mkdir(parents=True)
        self.bat.write_bytes(filled(before_0_1_47(BAT, live(BAT))))

    def tearDown(self) -> None:
        shutil.rmtree(self.repo, ignore_errors=True)

    def run_migration(self) -> str:
        out = StringIO()
        with redirect_stdout(out):
            MIGRATION.migrate(self.repo, {})
        return out.getvalue()

    def test_an_app_of_0_1_46_gets_the_template_file_and_a_second_run_changes_nothing(self) -> None:
        log = self.run_migration()
        self.assertEqual(self.bat.read_bytes(), filled(live(BAT)))
        self.assertIn("1 change(s)", log)
        self.assertIn("unchanged: already stops", self.run_migration())

    def test_crlf_line_endings_are_kept(self) -> None:
        self.bat.write_bytes(self.bat.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.run_migration()
        expected = filled(live(BAT)).replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        self.assertEqual(self.bat.read_bytes(), expected)

    def test_a_script_without_the_last_message_is_left_alone(self) -> None:
        self.bat.write_bytes(self.bat.read_bytes().replace(MIGRATION.ANCHOR.encode(), b"echo done"))
        before = self.bat.read_bytes()
        log = self.run_migration()
        self.assertEqual(self.bat.read_bytes(), before)
        self.assertIn("SKIPPED", log)

    def test_a_missing_script_is_not_created(self) -> None:
        self.bat.unlink()
        self.assertIn("not present", self.run_migration())
        self.assertFalse(self.bat.exists())

    def test_the_sync_script_runs_the_migration_from_0_1_46(self) -> None:
        shutil.copytree(ROOT / ".template_sync", self.repo / ".template_sync")
        manifest = self.repo / ".template_sync/manifest.yaml"
        manifest.write_text(re.sub(r"template_version: [0-9.]+", "template_version: 0.1.47", manifest.read_text(encoding="utf-8")), encoding="utf-8")
        command = [sys.executable, str(self.repo / ".template_sync/sync.py"), "--from-version", "0.1.46", "--to-version", "0.1.47", "--repository-root", str(self.repo)]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[migration 0.1.47]", result.stdout)
        self.assertEqual(self.bat.read_bytes(), filled(live(BAT)))


if __name__ == "__main__":
    unittest.main()
