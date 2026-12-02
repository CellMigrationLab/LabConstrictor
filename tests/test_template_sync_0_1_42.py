"""Tests of the 0.1.42 migration: menuinst 2.5.2 excluded in environment.yaml, and a wrapped conclusion_text bumped by the release."""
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

ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = ROOT / ".template_sync/migrations/v0_1_41_to_v0_1_42.py"
SYNC_PATH = ROOT / ".template_sync/sync.py"
DOCS = ROOT / ".tools/docs"


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MIGRATION = load(MIGRATION_PATH, "migration_0_1_42")
BUMP = load(ROOT / ".tools/python/bump_version.py", "bump_version_0_1_42")
ENVIRONMENT = MIGRATION.ENVIRONMENT
# environment.yaml of an initialised 0.1.41 app (the template file with its placeholders filled in)
ENVIRONMENT_0_1_41 = """name: careamics
channels:
  - conda-forge
  - bioconda
  - nodefaults
dependencies:
  - python=3.12
  - conda
  - git
  - pip>=24.2
  - setuptools
  - wheel
  - menuinst>=2
  - truststore>=0.10.4
  - certifi
  - jupyterlab=4.4.0
"""
ENVIRONMENT_0_1_42 = ENVIRONMENT_0_1_41.replace("  - menuinst>=2\n", "  - menuinst>=2,!=2.5.2\n")


def lf(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def live(relative: Path) -> bytes:
    return (ROOT / relative).read_bytes()


def previous(relative: Path) -> bytes:
    """The 0.1.41 template file (the frozen copy)."""
    return (MIGRATION.PREVIOUS_ROOT / relative).read_bytes()


def with_version(text: str, version: str) -> str:
    return re.sub(r"template_version: [0-9.]+", f"template_version: {version}", text)


class TemplateTests(unittest.TestCase):
    def test_the_manifest_lists_the_migration_and_the_new_version(self) -> None:
        text = lf(ROOT / ".template_sync/manifest.yaml")
        self.assertRegex(text, r"template_version: 0\.1\.(4[2-9]|[5-9][0-9])\b")
        self.assertIn("  - from: 0.1.41\n    to: 0.1.42\n    script: migrations/v0_1_41_to_v0_1_42.py\n", text)

    def test_chains_from_older_versions_reach_0_1_42(self) -> None:
        sync = load(SYNC_PATH, "sync_for_0_1_42")
        manifest = sync.parse_manifest(ROOT / ".template_sync/manifest.yaml")
        for start in ("0.0.0", "0.1.9", "0.1.16", "0.1.40", "0.1.41"):
            chain = sync.resolve_migration_chain(manifest["migrations"], start, "0.1.42")
            self.assertEqual(chain[-1]["to"], "0.1.42", start)

    def test_the_design_note_exists_and_is_not_in_the_docs_index(self) -> None:
        self.assertIn(".tools/docs/migration_0_1_42.md", MIGRATION_PATH.read_text(encoding="utf-8"))
        self.assertTrue((DOCS / "migration_0_1_42.md").is_file())
        self.assertNotIn("migration_0_1_42.md", lf(DOCS / "README.md"))

    def test_the_resources_are_the_live_files_and_the_0_1_41_ones(self) -> None:
        for relative in MIGRATION.FILES:
            with self.subTest(file=str(relative)):
                self.assertEqual((MIGRATION.RESOURCE_ROOT / relative).read_bytes(), live(relative))
                self.assertNotEqual(previous(relative), live(relative))
        resources = sorted(p.relative_to(MIGRATION.RESOURCE_ROOT) for p in MIGRATION.RESOURCE_ROOT.rglob("*") if p.is_file())
        expected = sorted([*MIGRATION.FILES, *(Path("previous") / relative for relative in MIGRATION.FILES)])
        self.assertEqual(resources, expected)

    def test_the_live_environment_excludes_menuinst_2_5_2(self) -> None:
        lines = lf(ROOT / ENVIRONMENT).split("\n")
        self.assertIn(f"  - {MIGRATION.MENUINST_NEW}", lines)
        self.assertNotIn(f"  - {MIGRATION.MENUINST_OLD}", lines)

    def test_the_older_tests_see_the_0_1_41_files(self) -> None:
        from _v0_1_42 import before_0_1_42

        for relative in MIGRATION.FILES:
            with self.subTest(file=str(relative)):
                self.assertEqual(before_0_1_42(relative, live(relative)), previous(relative))
        older = before_0_1_42(ENVIRONMENT, live(ENVIRONMENT)).decode("utf-8")
        self.assertEqual(older, lf(ROOT / ENVIRONMENT).replace(f"- {MIGRATION.MENUINST_NEW}\n", f"- {MIGRATION.MENUINST_OLD}\n"))
        self.assertEqual(before_0_1_42(ENVIRONMENT, ENVIRONMENT_0_1_42.replace("\n", "\r\n").encode()), ENVIRONMENT_0_1_41.replace("\n", "\r\n").encode())
        self.assertEqual(before_0_1_42("construct.yaml", b"x"), b"x")


class BumpConclusionTests(unittest.TestCase):
    """bump_construct_text of the live bump_version.py on the conclusion_text forms construct.yaml has."""

    def bump(self, conclusion: str, old: str = "0.0.2", new: str = "0.0.3") -> str:
        text = f"name: LabConstrictor-CAREamics\nversion: {old}\n{conclusion}icon_image: app/logo/logo.png\n"
        updated = BUMP.bump_construct_text(text, old, new)
        self.assertIn(f"version: {new}\n", updated)
        self.assertTrue(updated.startswith("name: LabConstrictor-CAREamics\n"))
        self.assertTrue(updated.endswith("icon_image: app/logo/logo.png\n"))
        return updated.split("\n")[2] + "\n"

    def test_a_wrapped_plain_scalar_is_joined_on_one_line_with_the_new_version(self) -> None:
        wrapped = "conclusion_text: Thank you! You have successfully installed LabConstrictor-CAREamics\n  0.0.2.\n"
        self.assertEqual(self.bump(wrapped), "conclusion_text: Thank you! You have successfully installed LabConstrictor-CAREamics 0.0.3.\n")

    def test_a_scalar_wrapped_from_the_key_line_and_over_three_lines(self) -> None:
        wrapped = "conclusion_text:\n    Thank you! You have successfully\n    installed Demo\n    0.0.2.\n"
        self.assertEqual(self.bump(wrapped), "conclusion_text: Thank you! You have successfully installed Demo 0.0.3.\n")

    def test_crlf_is_kept(self) -> None:
        text = "version: 0.0.2\r\nconclusion_text: Thank you! Installed Demo\r\n  0.0.2.\r\nicon_image: a.png\r\n"
        self.assertEqual(
            BUMP.bump_construct_text(text, "0.0.2", "0.0.3"),
            "version: 0.0.3\r\nconclusion_text: Thank you! Installed Demo 0.0.3.\r\nicon_image: a.png\r\n",
        )

    def test_a_one_line_quoted_value_is_bumped_as_before(self) -> None:
        self.assertEqual(self.bump("conclusion_text: 'Thank you! Installed Demo 0.0.2.'\n"), "conclusion_text: 'Thank you! Installed Demo 0.0.3.'\n")
        self.assertEqual(self.bump('conclusion_text: "Thank you! Installed Demo 0.0.2." # end\n'), 'conclusion_text: "Thank you! Installed Demo 0.0.3." # end\n')

    def test_a_one_line_bare_value_is_bumped_as_before(self) -> None:
        self.assertEqual(self.bump("conclusion_text: Thank you! Installed Demo 0.0.2.\n"), "conclusion_text: Thank you! Installed Demo 0.0.3.\n")

    def test_the_version_placeholder_is_filled_in(self) -> None:
        conclusion = "conclusion_text: 'Thank you! You have successfully installed Demo VERSION_NUMBER.'\n"
        self.assertEqual(self.bump(conclusion, "0.0.0", "0.0.1"), "conclusion_text: 'Thank you! You have successfully installed Demo 0.0.1.'\n")
        wrapped = "conclusion_text: Thank you! You have successfully installed LabConstrictor-CAREamics\n  VERSION_NUMBER.\n"
        self.assertEqual(self.bump(wrapped, "0.0.0", "0.0.1"), "conclusion_text: Thank you! You have successfully installed LabConstrictor-CAREamics 0.0.1.\n")

    def test_a_block_scalar_and_the_template_line_are_left_to_the_one_line_update(self) -> None:
        block = "conclusion_text: >\n  Thank you! Installed Demo 0.0.2.\n"
        self.assertEqual(BUMP.join_wrapped_conclusion(block), block)
        template = lf(ROOT / "construct.yaml")
        self.assertEqual(BUMP.join_wrapped_conclusion(template), template)

    def test_the_previous_script_missed_the_wrapped_value(self) -> None:
        # run from its source, without a __pycache__ next to the frozen copy (the resources are compared file by file)
        source = MIGRATION.PREVIOUS_ROOT / MIGRATION.BUMP
        old: dict[str, object] = {"__name__": "bump_version_0_1_41", "__file__": str(source)}
        exec(compile(source.read_text(encoding="utf-8"), str(source), "exec"), old)
        bump_construct_text = old["bump_construct_text"]
        assert callable(bump_construct_text)
        text = "version: 0.0.2\nconclusion_text: Thank you! Installed LabConstrictor-CAREamics\n  0.0.2.\n"
        self.assertIn("\n  0.0.2.\n", bump_construct_text(text, "0.0.2", "0.0.3"))


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp(prefix="lc_0_1_42_"))
        self.put(ENVIRONMENT, ENVIRONMENT_0_1_41.encode())
        for relative in MIGRATION.FILES:
            self.put(relative, previous(relative))

    def tearDown(self) -> None:
        shutil.rmtree(self.repo, ignore_errors=True)

    def put(self, relative: Path, data: bytes) -> Path:
        target = self.repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def run_migration(self) -> str:
        out = StringIO()
        with redirect_stdout(out):
            MIGRATION.migrate(self.repo, {})
        return out.getvalue()

    def assert_template_state(self) -> None:
        self.assertEqual(lf(self.repo / ENVIRONMENT), ENVIRONMENT_0_1_42)
        for relative in MIGRATION.FILES:
            with self.subTest(file=str(relative)):
                self.assertEqual((self.repo / relative).read_bytes().replace(b"\r\n", b"\n"), live(relative))

    def test_an_app_of_0_1_41_gets_the_changes_and_a_second_run_changes_nothing(self) -> None:
        log = self.run_migration()
        self.assert_template_state()
        self.assertIn(f"{ENVIRONMENT}: updated: `menuinst>=2` changed to `menuinst>=2,!=2.5.2`", log)
        self.assertIn(f"{MIGRATION.BUMP}: updated: replaced by the 0.1.42 file", log)
        self.assertIn("done: 2 file(s) changed", log)
        again = self.run_migration()
        self.assertIn(f"{ENVIRONMENT}: unchanged: already up to date", again)
        self.assertIn("no repository changes were required", again)
        self.assert_template_state()

    def test_only_the_menuinst_line_of_a_customised_environment_changes(self) -> None:
        own = ENVIRONMENT_0_1_41.replace("  - certifi\n", "  - certifi\n  - napari=0.5  # our own\n").replace("  - menuinst>=2\n", "  - menuinst>=2   # menus\n")
        self.put(ENVIRONMENT, own.encode())
        self.run_migration()
        self.assertEqual(lf(self.repo / ENVIRONMENT), own.replace("  - menuinst>=2   # menus\n", "  - menuinst>=2,!=2.5.2   # menus\n"))

    def test_crlf_is_kept(self) -> None:
        self.put(ENVIRONMENT, ENVIRONMENT_0_1_41.replace("\n", "\r\n").encode())
        for relative in MIGRATION.FILES:
            self.put(relative, previous(relative).replace(b"\n", b"\r\n"))
        self.assertNotIn("SKIPPED", self.run_migration())
        self.assert_template_state()
        for relative in (ENVIRONMENT, *MIGRATION.FILES):
            with self.subTest(file=str(relative)):
                self.assertNotIn(b"\n", (self.repo / relative).read_bytes().replace(b"\r\n", b""))

    def test_another_menuinst_requirement_is_skipped_with_what_to_do_by_hand(self) -> None:
        for spec in ("menuinst>=2.1", "menuinst", "conda-forge::menuinst>=2", "menuinst=2.5.1"):
            with self.subTest(spec=spec):
                own = ENVIRONMENT_0_1_41.replace("  - menuinst>=2\n", f"  - {spec}\n")
                path = self.put(ENVIRONMENT, own.encode())
                log = self.run_migration()
                self.assertIn(f"{ENVIRONMENT}: SKIPPED: customised menuinst requirement ({spec})", log)
                self.assertIn("exclude menuinst 2.5.2", log)
                self.assertEqual(path.read_text(encoding="utf-8"), own)

    def test_an_environment_without_menuinst_gets_a_note_and_no_line(self) -> None:
        own = ENVIRONMENT_0_1_41.replace("  - menuinst>=2\n", "")
        path = self.put(ENVIRONMENT, own.encode())
        log = self.run_migration()
        self.assertIn(f"{ENVIRONMENT}: unchanged: no menuinst requirement (nothing was added)", log)
        self.assertEqual(path.read_text(encoding="utf-8"), own)
        self.assertNotIn("SKIPPED", log)

    def test_a_customised_bump_version_is_skipped_with_what_to_do_by_hand(self) -> None:
        own = previous(MIGRATION.BUMP) + b"\n# our own change\n"
        path = self.put(MIGRATION.BUMP, own)
        log = self.run_migration()
        self.assertIn(f"{MIGRATION.BUMP}: SKIPPED: customised (not the 0.1.41 template file)", log)
        self.assertIn("join_wrapped_conclusion", log)
        self.assertEqual(path.read_bytes(), own)
        self.assertIn("done: 1 file(s) changed", log)

    def test_missing_files_are_not_created(self) -> None:
        for relative in (ENVIRONMENT, *MIGRATION.FILES):
            (self.repo / relative).unlink()
        log = self.run_migration()
        for relative in (ENVIRONMENT, *MIGRATION.FILES):
            self.assertIn(f"{relative}: not present in this repository (nothing was created)", log)
        self.assertEqual([p for p in self.repo.rglob("*") if p.is_file()], [])

    def test_an_unreadable_file_is_skipped_and_the_migration_does_not_raise(self) -> None:
        self.put(ENVIRONMENT, b"\xff\xfe not utf-8\n")
        log = self.run_migration()
        self.assertIn(f"{ENVIRONMENT}: SKIPPED:", log)
        self.assertIn(f"{MIGRATION.BUMP}: updated", log)

    def sync(self, start: str) -> subprocess.CompletedProcess[str]:
        manifest = self.repo / ".template_sync/manifest.yaml"
        if not manifest.exists():
            shutil.copytree(ROOT / ".template_sync", self.repo / ".template_sync")
            manifest.write_text(with_version(manifest.read_text(encoding="utf-8"), "0.1.42"), encoding="utf-8")
        command = [
            sys.executable, str(self.repo / ".template_sync/sync.py"), "--from-version", start, "--to-version", "0.1.42",
            "--repository-root", str(self.repo),
        ]
        env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
        return subprocess.run(command, capture_output=True, text=True, env=env, check=False)

    def test_the_sync_script_runs_the_migration_from_0_1_41(self) -> None:
        result = self.sync("0.1.41")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[migration 0.1.42]", result.stdout)
        self.assert_template_state()
        again = self.sync("0.1.41")
        self.assertIn("[migration 0.1.42] done: no repository changes were required", again.stdout)


if __name__ == "__main__":
    unittest.main()
