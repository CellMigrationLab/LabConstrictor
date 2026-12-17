"""Tests of the 0.1.48 migration: the installers install LabConstrictor-Tools from PyPI (labconstrictor-tools==<pin>) instead of a GitHub archive."""
from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import ModuleType


ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = ROOT / ".template_sync/migrations/v0_1_47_to_v0_1_48.py"


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MIGRATION = load(MIGRATION_PATH, "migration_0_1_48")
SH, BAT = MIGRATION.POST_INSTALL_SH, MIGRATION.POST_INSTALL_BAT
SOURCES = {SH: (MIGRATION.OLD_SH_SOURCE, MIGRATION.NEW_SH_SOURCE), BAT: (MIGRATION.OLD_BAT_SOURCE, MIGRATION.NEW_BAT_SOURCE)}
PIN = {SH: re.compile(r'LC_TOOLS_PIN="([^"]*)"'), BAT: re.compile(r'SET "LC_TOOLS_PIN=([^"]*)"')}


def live(relative: Path) -> bytes:
    """The live template file (0.1.48 is the newest migration)."""
    return (ROOT / relative).read_bytes()


def before(relative: Path) -> bytes:
    from _v0_1_48 import before_0_1_48

    return before_0_1_48(relative, live(relative))


class TemplateTests(unittest.TestCase):
    def test_the_template_installs_a_pinned_tools_from_pypi(self) -> None:
        for relative in (SH, BAT):
            text = live(relative).decode("utf-8")
            old, new = SOURCES[relative]
            with self.subTest(file=str(relative)):
                self.assertEqual(text.count(new), 1)
                self.assertNotIn(old, text)
                self.assertNotIn("LabConstrictor-Tools/archive", text)
                self.assertNotIn("not on PyPI yet", text)
                for line in MIGRATION.NEW_COMMENT:
                    self.assertEqual(text.count(line), 1)
                pins = PIN[relative].findall(text)
                self.assertEqual(len(pins), 1)
                self.assertTrue(MIGRATION.on_pypi(pins[0]), pins[0])
        self.assertEqual(PIN[SH].findall(live(SH).decode()), PIN[BAT].findall(live(BAT).decode()), "both scripts pin the same tag")
        self.assertIn("\r\n", live(BAT).decode("utf-8"), "post_install.bat stays CRLF")
        self.assertNotIn("\r\n", live(SH).decode("utf-8"), "post_install.sh stays LF")

    def test_the_manifest_lists_the_migration_and_the_version(self) -> None:
        text = (ROOT / ".template_sync/manifest.yaml").read_text(encoding="utf-8")
        self.assertRegex(text, r"template_version: 0\.1\.(4[8-9]|[5-9][0-9])\b")
        self.assertIn("script: migrations/v0_1_47_to_v0_1_48.py", text)
        self.assertTrue((ROOT / ".tools/docs/migration_0_1_48.md").is_file())
        self.assertIn(".tools/docs/migration_0_1_48.md", MIGRATION_PATH.read_text(encoding="utf-8"))
        self.assertNotIn("migration_0_1_48.md", (ROOT / ".tools/docs/README.md").read_text(encoding="utf-8"))

    def test_the_older_tests_see_the_0_1_47_files(self) -> None:
        for relative in (SH, BAT):
            text = before(relative).decode("utf-8")
            old, new = SOURCES[relative]
            with self.subTest(file=str(relative)):
                self.assertEqual(text.count(old), 1)
                self.assertNotIn(new, text)
                for line in MIGRATION.OLD_COMMENT:
                    self.assertEqual(text.count(line), 1)
        self.assertEqual(before(Path("construct.yaml")), live(Path("construct.yaml")))

    def test_on_pypi_accepts_the_tags_from_alpha_6_on(self) -> None:
        for tag in ("v0.3.0-alpha.6", "v0.3.0-alpha.12", "v0.3.0-beta.1", "v0.3.0-rc.1", "v0.3.0", "v0.3.1-alpha.1", "v1.0.0"):
            with self.subTest(tag=tag):
                self.assertTrue(MIGRATION.on_pypi(tag))
        for tag in ("v0.3.0-alpha.5", "v0.3.0-alpha.1", "v0.2.0-rc.1", "v0.2.9", "0.3.0a6", "main", "", "v0.3.0-alpha.6x"):
            with self.subTest(tag=tag):
                self.assertFalse(MIGRATION.on_pypi(tag))


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp(prefix="lc_0_1_48_"))
        for relative in (SH, BAT):
            target = self.repo / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(before(relative))

    def tearDown(self) -> None:
        shutil.rmtree(self.repo, ignore_errors=True)

    def run_migration(self) -> str:
        out = StringIO()
        with redirect_stdout(out):
            MIGRATION.migrate(self.repo, {})
        return out.getvalue()

    def test_an_app_of_0_1_47_gets_the_template_files_and_a_second_run_changes_nothing(self) -> None:
        log = self.run_migration()
        for relative in (SH, BAT):
            with self.subTest(file=str(relative)):
                self.assertEqual((self.repo / relative).read_bytes(), live(relative))
        self.assertEqual(log.count("is installed from PyPI (labconstrictor-tools==v0.3.0-alpha.6) instead of the GitHub archive\n"), 2, log)
        self.assertIn("2 change(s)", log)
        second = self.run_migration()
        self.assertEqual(second.count("already installs Tools from PyPI: unchanged"), 2, second)
        self.assertIn("no repository changes were required", second)

    def test_a_pin_older_than_the_first_pypi_release_keeps_the_archive(self) -> None:
        for relative in (SH, BAT):
            path = self.repo / relative
            path.write_bytes(path.read_bytes().replace(b"v0.3.0-alpha.6", b"v0.3.0-alpha.5"))
        before_bytes = {relative: (self.repo / relative).read_bytes() for relative in (SH, BAT)}
        log = self.run_migration()
        for relative in (SH, BAT):
            with self.subTest(file=str(relative)):
                self.assertEqual((self.repo / relative).read_bytes(), before_bytes[relative])
        self.assertEqual(log.count("pins Tools v0.3.0-alpha.5, which is not on PyPI"), 2, log)
        self.assertIn("no repository changes were required", log)

    def test_a_newer_own_pin_is_kept_and_installed_from_pypi(self) -> None:
        sh = self.repo / SH
        sh.write_bytes(sh.read_bytes().replace(b"v0.3.0-alpha.6", b"v0.3.0-beta.2"))
        log = self.run_migration()
        text = sh.read_bytes().decode("utf-8")
        self.assertIn('LC_TOOLS_PIN="v0.3.0-beta.2"', text)
        self.assertIn(MIGRATION.NEW_SH_SOURCE, text)
        self.assertIn("labconstrictor-tools==v0.3.0-beta.2", log)

    def test_an_own_source_is_left_alone(self) -> None:
        sh = self.repo / SH
        sh.write_bytes(sh.read_bytes().replace(MIGRATION.OLD_SH_SOURCE.encode(), b'"${LC_TOOLS_SPEC:-https://example.org/tools.zip}"'))
        own = sh.read_bytes()
        log = self.run_migration()
        self.assertEqual(sh.read_bytes(), own)
        self.assertIn(f"{SH}: has its own Tools source", log)
        self.assertEqual((self.repo / BAT).read_bytes(), live(BAT))

    def test_two_pin_lines_are_left_alone(self) -> None:
        bat = self.repo / BAT
        bat.write_bytes(bat.read_bytes().replace(b'SET "LC_TOOLS_PIN=v0.3.0-alpha.6"\r\n', b'SET "LC_TOOLS_PIN=v0.3.0-alpha.6"\r\nSET "LC_TOOLS_PIN=v0.3.0-alpha.6"\r\n'))
        two = bat.read_bytes()
        log = self.run_migration()
        self.assertEqual(bat.read_bytes(), two)
        self.assertIn(f"{BAT}: has 2 LC_TOOLS_PIN lines", log)

    def test_an_own_comment_is_kept_and_the_source_still_changes(self) -> None:
        sh = self.repo / SH
        sh.write_bytes(sh.read_bytes().replace(MIGRATION.OLD_COMMENT[1].encode(), b"our own words."))
        log = self.run_migration()
        text = sh.read_bytes().decode("utf-8")
        self.assertIn(MIGRATION.NEW_SH_SOURCE, text)
        self.assertIn(MIGRATION.OLD_COMMENT[0], text)
        self.assertIn("our own words.", text)
        self.assertIn("the comment above the pin is not the template's text: left as it is", log)

    def test_a_script_without_the_hook_or_files_missing_are_left_alone(self) -> None:
        (self.repo / SH).write_text("#!/bin/bash\necho hi\n", encoding="utf-8")
        (self.repo / BAT).unlink()
        log = self.run_migration()
        self.assertIn("has no Tools bridge hook", log)
        self.assertIn(f"{BAT}: not present in this repository", log)
        self.assertFalse((self.repo / BAT).exists())

    def test_the_sync_script_runs_the_migration_from_0_1_47(self) -> None:
        shutil.copytree(ROOT / ".template_sync", self.repo / ".template_sync")
        manifest = self.repo / ".template_sync/manifest.yaml"
        manifest.write_text(re.sub(r"template_version: [0-9.]+", "template_version: 0.1.48", manifest.read_text(encoding="utf-8")), encoding="utf-8")
        command = [sys.executable, str(self.repo / ".template_sync/sync.py"), "--from-version", "0.1.47", "--to-version", "0.1.48", "--repository-root", str(self.repo)]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[migration 0.1.48]", result.stdout)
        self.assertEqual((self.repo / SH).read_bytes(), live(SH))
        self.assertEqual((self.repo / BAT).read_bytes(), live(BAT))


if __name__ == "__main__":
    unittest.main()
