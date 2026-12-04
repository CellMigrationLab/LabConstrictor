"""Tests of the 0.1.45 migration: one entry per app in Windows "Installed apps" (post_install.bat writes none; the release names the installer's)."""
from __future__ import annotations

import importlib.util
import os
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

import yaml

ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = ROOT / ".template_sync/migrations/v0_1_44_to_v0_1_45.py"
APP = "Cool App"
FILLED = (("UNDERSCORED_PROJECT_NAME", "Cool_App"), ("PROJECT_NAME", APP), ("VERSION_NUMBER", "0.0.1"), ("GITHUB_OWNER", "SomeLab"))


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MIGRATION = load(MIGRATION_PATH, "migration_0_1_45")
BUMP_MODULE = load(ROOT / ".tools/python/bump_constructor.py", "bump_constructor_0_1_45")
BUMP, BAT = MIGRATION.BUMP, MIGRATION.POST_INSTALL_BAT


def live(relative: Path) -> bytes:
    """A template file as this migration left it (the pin move of 0.1.46 undone)."""
    from _v0_1_46 import before_0_1_46

    return before_0_1_46(relative, (ROOT / relative).read_bytes())


def filled(data: bytes) -> bytes:
    """A template file as the initialisation leaves it in an app (placeholders filled in, longest first)."""
    text = data.decode("utf-8")
    for name, value in FILLED:
        text = text.replace(name, value)
    return text.encode("utf-8")


class TemplateTests(unittest.TestCase):
    def test_post_install_writes_no_installed_apps_entry(self) -> None:
        text = live(BAT).decode("utf-8")
        self.assertNotIn("ARP_KEY", text)
        self.assertNotIn("CurrentVersion\\Uninstall", text)
        self.assertIn("\r\n".join(MIGRATION.NEW_ARP_LINES), text)
        self.assertIn("\r\n", text, "post_install.bat stays CRLF")

    def test_the_resource_is_the_live_file_and_the_previous_one_is_the_0_1_44_file(self) -> None:
        self.assertEqual(live(BUMP), (MIGRATION.RESOURCE_ROOT / BUMP).read_bytes())
        from _v0_1_45 import before_0_1_45

        self.assertEqual(before_0_1_45(BUMP, live(BUMP)), (MIGRATION.PREVIOUS_ROOT / BUMP).read_bytes())
        self.assertNotIn(b"uninstall_name", (MIGRATION.PREVIOUS_ROOT / BUMP).read_bytes())
        restored = before_0_1_45(BAT, live(BAT)).decode("utf-8")
        self.assertTrue(MIGRATION.OLD_ARP.search(restored), "the older tests see the 0.1.44 block")

    def test_the_manifest_lists_the_migration_and_the_version(self) -> None:
        text = (ROOT / ".template_sync/manifest.yaml").read_text(encoding="utf-8")
        self.assertRegex(text, r"template_version: 0\.1\.(4[5-9]|[5-9][0-9])\b")
        self.assertIn("script: migrations/v0_1_44_to_v0_1_45.py", text)
        self.assertTrue((ROOT / ".tools/docs/migration_0_1_45.md").is_file())
        self.assertIn(".tools/docs/migration_0_1_45.md", MIGRATION_PATH.read_text(encoding="utf-8"))


class ReleaseNamesTheEntryTests(unittest.TestCase):
    """bump_constructor.py writes uninstall_name and company in construct.yaml (valid YAML, replaced on the next release, not duplicated)."""

    CONSTRUCT = "name: Cool_App\nversion: 1.2.3\nregister_python: false\nextra_files:\n- app/menuinst/Welcome.ipynb: Cool App/notebooks/Welcome.ipynb\n"

    def test_both_lines_are_added_before_extra_files_and_read_as_yaml(self) -> None:
        text = BUMP_MODULE.set_windows_apps_entry(self.CONSTRUCT, APP, "Some Lab")
        data = yaml.safe_load(text)
        self.assertEqual((data["uninstall_name"], data["company"]), (APP, "Some Lab"))
        self.assertLess(text.index("uninstall_name:"), text.index("extra_files:"))
        again = BUMP_MODULE.set_windows_apps_entry(text, "Other", "Lab: two")
        self.assertEqual(again.count("uninstall_name:"), 1)
        self.assertEqual(yaml.safe_load(again)["company"], "Lab: two")

    def test_without_an_owner_or_a_name_nothing_is_written(self) -> None:
        self.assertEqual(BUMP_MODULE.set_windows_apps_entry(self.CONSTRUCT, "PROJECT" + "_NAME", None), self.CONSTRUCT)
        self.assertNotIn("company", BUMP_MODULE.set_windows_apps_entry(self.CONSTRUCT, APP, ""))

    def test_the_script_names_the_entry_in_a_repository(self) -> None:
        repo = Path(tempfile.mkdtemp(prefix="lc_0_1_45_bump_"))
        self.addCleanup(shutil.rmtree, repo, True)
        (repo / "construct.yaml").write_text(self.CONSTRUCT, encoding="utf-8")
        (repo / "requirements.txt").write_text("", encoding="utf-8")
        script = repo / "bump_constructor.py"
        script.write_bytes(filled(live(BUMP)))
        env = dict(os.environ, GITHUB_REPOSITORY_OWNER="SomeLab")
        result = subprocess.run([sys.executable, str(script)], cwd=repo, env=env, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = yaml.safe_load((repo / "construct.yaml").read_text(encoding="utf-8"))
        self.assertEqual((data["uninstall_name"], data["company"]), (APP, "SomeLab"))


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp(prefix="lc_0_1_45_"))
        from _v0_1_45 import before_0_1_45

        for relative in (BUMP, BAT):
            target = self.repo / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(filled(before_0_1_45(relative, live(relative))))

    def tearDown(self) -> None:
        shutil.rmtree(self.repo, ignore_errors=True)

    def run_migration(self) -> str:
        out = StringIO()
        with redirect_stdout(out):
            MIGRATION.migrate(self.repo, {})
        return out.getvalue()

    def test_an_app_of_0_1_44_gets_the_template_files_and_a_second_run_changes_nothing(self) -> None:
        log = self.run_migration()
        for relative in (BUMP, BAT):
            with self.subTest(file=str(relative)):
                self.assertEqual((self.repo / relative).read_bytes(), filled(live(relative)))
        self.assertIn("2 change(s)", log)
        self.assertIn("no repository changes were required", self.run_migration())

    def test_lf_line_endings_are_kept(self) -> None:
        bat = self.repo / BAT
        bat.write_bytes(bat.read_bytes().replace(b"\r\n", b"\n"))
        self.run_migration()
        self.assertEqual(bat.read_bytes(), filled(live(BAT)).replace(b"\r\n", b"\n"))

    def test_changed_files_are_left_alone_with_what_to_do(self) -> None:
        bump, bat = self.repo / BUMP, self.repo / BAT
        bump.write_bytes(bump.read_bytes() + b"# mine\n")
        bat.write_bytes(bat.read_bytes().replace(b"/v Publisher", b"/v Vendor"))
        before = (bump.read_bytes(), bat.read_bytes())
        log = self.run_migration()
        self.assertEqual((bump.read_bytes(), bat.read_bytes()), before)
        self.assertEqual(log.count("SKIPPED"), 2, log)
        self.assertIn("By hand: delete the block", log)

    def test_missing_files_are_not_created(self) -> None:
        (self.repo / BAT).unlink()
        log = self.run_migration()
        self.assertIn(f"{BAT}: not present in this repository", log)
        self.assertFalse((self.repo / BAT).exists())

    def test_the_sync_script_runs_the_migration_from_0_1_44(self) -> None:
        shutil.copytree(ROOT / ".template_sync", self.repo / ".template_sync")
        manifest = self.repo / ".template_sync/manifest.yaml"
        manifest.write_text(re.sub(r"template_version: [0-9.]+", "template_version: 0.1.45", manifest.read_text(encoding="utf-8")), encoding="utf-8")
        command = [sys.executable, str(self.repo / ".template_sync/sync.py"), "--from-version", "0.1.44", "--to-version", "0.1.45", "--repository-root", str(self.repo)]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[migration 0.1.45]", result.stdout)
        self.assertEqual((self.repo / BAT).read_bytes(), filled(live(BAT)))


if __name__ == "__main__":
    unittest.main()
