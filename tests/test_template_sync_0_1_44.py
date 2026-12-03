"""Tests of the 0.1.44 migration: lock files keep the git references the requirements write (pip can then install them)."""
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
MIGRATION_PATH = ROOT / ".template_sync/migrations/v0_1_43_to_v0_1_44.py"
SYNC_PATH = ROOT / ".template_sync/sync.py"
DOCS = ROOT / ".tools/docs"
NORM = "git+https://github.com/CellMigrationLab/morphobricks-normalization.git"
PREP = "git+https://github.com/CellMigrationLab/morphobricks-preprocessing.git"


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MIGRATION = load(MIGRATION_PATH, "migration_0_1_44")
LOCK = load(ROOT / ".tools/python/lock_requirements.py", "lock_requirements_0_1_44")


def lf(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def live(relative: Path) -> bytes:
    return (ROOT / relative).read_bytes()


def previous(relative: Path) -> bytes:
    """The 0.1.43 template file (the frozen copy)."""
    return (MIGRATION.PREVIOUS_ROOT / relative).read_bytes()


def with_version(text: str, version: str) -> str:
    return re.sub(r"template_version: [0-9.]+", f"template_version: {version}", text)


class TemplateTests(unittest.TestCase):
    def test_the_manifest_lists_the_migration_and_the_new_version(self) -> None:
        text = lf(ROOT / ".template_sync/manifest.yaml")
        self.assertRegex(text, r"template_version: 0\.1\.(4[4-9]|[5-9][0-9])\b")
        self.assertIn("  - from: 0.1.43\n    to: 0.1.44\n    script: migrations/v0_1_43_to_v0_1_44.py\n", text)

    def test_chains_from_older_versions_reach_0_1_44(self) -> None:
        sync = load(SYNC_PATH, "sync_for_0_1_44")
        manifest = sync.parse_manifest(ROOT / ".template_sync/manifest.yaml")
        for start in ("0.0.0", "0.1.16", "0.1.40", "0.1.43"):
            chain = sync.resolve_migration_chain(manifest["migrations"], start, "0.1.44")
            self.assertEqual(chain[-1]["to"], "0.1.44", start)

    def test_the_design_note_exists_and_is_not_in_the_docs_index(self) -> None:
        self.assertIn(".tools/docs/migration_0_1_44.md", MIGRATION_PATH.read_text(encoding="utf-8"))
        self.assertTrue((DOCS / "migration_0_1_44.md").is_file())
        self.assertNotIn("migration_0_1_44.md", lf(DOCS / "README.md"))

    def test_the_resources_are_the_live_file_and_the_0_1_43_one(self) -> None:
        for relative in MIGRATION.FILES:
            with self.subTest(file=str(relative)):
                self.assertEqual((MIGRATION.RESOURCE_ROOT / relative).read_bytes(), live(relative))
                self.assertNotEqual(previous(relative), live(relative))
        resources = sorted(p.relative_to(MIGRATION.RESOURCE_ROOT) for p in MIGRATION.RESOURCE_ROOT.rglob("*") if p.is_file())
        self.assertEqual(resources, sorted([*MIGRATION.FILES, *(Path("previous") / r for r in MIGRATION.FILES)]))

    def test_the_older_tests_see_the_0_1_43_file(self) -> None:
        from _v0_1_44 import before_0_1_44

        for relative in MIGRATION.FILES:
            with self.subTest(file=str(relative)):
                self.assertEqual(before_0_1_44(relative, live(relative)), previous(relative))

    def test_a_new_lock_format_writes_every_lock_file_again(self) -> None:
        self.assertEqual(LOCK.LOCK_FORMAT, "3")
        self.assertIn('LOCK_FORMAT = "2"', previous(MIGRATION.LOCK).decode("utf-8"))


class LockTests(unittest.TestCase):
    """keep_requested_git_references on uv's output (no network: the resolution is given)."""

    REQUIREMENTS = f"numpy==2.2.6\nmorphobricks-normalization @ {NORM}@v0.10.0\nmorphobricks_Preprocessing @ {PREP}@v0.10.0\n"
    RESOLVED = [
        "numpy==2.2.6",
        f"morphobricks-normalization @ {NORM}@1bdeb817aeb5cd3078596eecb215342ae38b1d4c",
        f"morphobricks-preprocessing @ {PREP}@0a26b48af8adca5345e06f44aceb4f96fc62bd28",
        "pyarrow==26.0.1",
    ]

    def test_a_git_package_named_directly_keeps_its_tag_with_the_commit_as_a_comment(self) -> None:
        kept = LOCK.keep_requested_git_references(self.REQUIREMENTS, self.RESOLVED)
        self.assertEqual(kept[0], "numpy==2.2.6")
        self.assertEqual(
            kept[1],
            f"morphobricks-normalization @ {NORM}@v0.10.0  # resolved: {NORM}@1bdeb817aeb5cd3078596eecb215342ae38b1d4c",
        )
        self.assertTrue(kept[2].startswith(f"morphobricks-preprocessing @ {PREP}@v0.10.0  # resolved: "))  # name compared as pip does
        self.assertEqual(kept[3], "pyarrow==26.0.1")

    def test_a_git_package_not_named_directly_and_a_commit_pin_keep_uvs_line(self) -> None:
        commit = f"morphobricks-normalization @ {NORM}@1bdeb817aeb5cd3078596eecb215342ae38b1d4c"
        self.assertEqual(LOCK.keep_requested_git_references("numpy==2.2.6\n", self.RESOLVED), self.RESOLVED)
        self.assertEqual(LOCK.keep_requested_git_references(commit + "\n", [commit]), [commit])

    def test_extras_and_markers_are_kept(self) -> None:
        line = f"morphobricks-normalization[histology] @ {NORM}@1bdeb81 ; sys_platform == 'linux'"
        kept = LOCK.keep_requested_git_references(f"morphobricks-normalization[histology] @ {NORM}@v0.10.0\n", [line])
        self.assertEqual(kept, [f"morphobricks-normalization[histology] @ {NORM}@v0.10.0 ; sys_platform == 'linux'  # resolved: {NORM}@1bdeb81"])

    def test_render_lock_writes_the_requested_references(self) -> None:
        work = Path(tempfile.mkdtemp(prefix="lc_0_1_44_lock_"))
        self.addCleanup(shutil.rmtree, work, True)
        requirements = work / "requirements.txt"
        requirements.write_text(self.REQUIREMENTS, encoding="utf-8")
        text = LOCK.render_lock(requirements, "\n".join(self.RESOLVED) + "\n", "0" * 64, "3.11", "uv test")
        self.assertIn(f"morphobricks-normalization @ {NORM}@v0.10.0  # resolved: ", text)
        self.assertNotIn(f"\nmorphobricks-normalization @ {NORM}@1bdeb81", text)


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp(prefix="lc_0_1_44_"))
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
        for relative in MIGRATION.FILES:
            with self.subTest(file=str(relative)):
                self.assertEqual((self.repo / relative).read_bytes().replace(b"\r\n", b"\n"), live(relative))

    def test_an_app_of_0_1_43_gets_the_file_and_a_second_run_changes_nothing(self) -> None:
        log = self.run_migration()
        self.assert_template_state()
        self.assertIn("done: 1 file(s) changed", log)
        self.assertIn("Updates on notebook change", log)
        self.assertIn("no repository changes were required", self.run_migration())
        self.assert_template_state()

    def test_crlf_is_kept(self) -> None:
        for relative in MIGRATION.FILES:
            self.put(relative, previous(relative).replace(b"\n", b"\r\n"))
        self.assertNotIn("SKIPPED", self.run_migration())
        self.assert_template_state()
        for relative in MIGRATION.FILES:
            self.assertNotIn(b"\n", (self.repo / relative).read_bytes().replace(b"\r\n", b""))

    def test_a_customised_script_is_skipped_with_what_to_do_by_hand(self) -> None:
        own = previous(MIGRATION.LOCK) + b"\n# our own change\n"
        path = self.put(MIGRATION.LOCK, own)
        log = self.run_migration()
        self.assertIn(f"{MIGRATION.LOCK}: SKIPPED: customised (not the 0.1.43 template file)", log)
        self.assertIn("keep_requested_git_references", log)
        self.assertEqual(path.read_bytes(), own)

    def test_a_missing_file_is_not_created(self) -> None:
        (self.repo / MIGRATION.LOCK).unlink()
        log = self.run_migration()
        self.assertIn(f"{MIGRATION.LOCK}: not present in this repository (nothing was created)", log)
        self.assertEqual([p for p in self.repo.rglob("*") if p.is_file()], [])

    def sync(self, start: str) -> subprocess.CompletedProcess[str]:
        manifest = self.repo / ".template_sync/manifest.yaml"
        if not manifest.exists():
            shutil.copytree(ROOT / ".template_sync", self.repo / ".template_sync")
            manifest.write_text(with_version(manifest.read_text(encoding="utf-8"), "0.1.44"), encoding="utf-8")
        command = [
            sys.executable, str(self.repo / ".template_sync/sync.py"), "--from-version", start, "--to-version", "0.1.44",
            "--repository-root", str(self.repo),
        ]
        env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
        return subprocess.run(command, capture_output=True, text=True, env=env, check=False)

    def test_the_sync_script_runs_the_migration_from_0_1_43(self) -> None:
        result = self.sync("0.1.43")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[migration 0.1.44]", result.stdout)
        self.assert_template_state()
        again = self.sync("0.1.43")
        self.assertIn("[migration 0.1.44] done: no repository changes were required", again.stdout)


if __name__ == "__main__":
    unittest.main()
