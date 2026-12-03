"""Tests of the 0.1.41 migration: the PyTorch CPU index in requirements.txt and the best-match index strategy of the lock."""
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
MIGRATION_PATH = ROOT / ".template_sync/migrations/v0_1_40_to_v0_1_41.py"
SYNC_PATH = ROOT / ".template_sync/sync.py"
DOCS = ROOT / ".tools/docs"


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MIGRATION = load(MIGRATION_PATH, "migration_0_1_41")
MERGE = load(ROOT / ".tools/python/merge_requirements.py", "merge_requirements_0_1_41")
LOCK = load(ROOT / ".tools/python/lock_requirements.py", "lock_requirements_0_1_41")


def lf(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def live(relative: Path) -> bytes:
    """The live template file without the later changes (0.1.44 replaces lock_requirements.py): tests/_v0_1_44.py."""
    from _v0_1_44 import before_0_1_44

    return before_0_1_44(relative, (ROOT / relative).read_bytes())


def previous(relative: Path) -> bytes:
    """The 0.1.40 template file (the frozen copy)."""
    return (MIGRATION.PREVIOUS_ROOT / relative).read_bytes()


def with_version(text: str, version: str) -> str:
    return re.sub(r"template_version: [0-9.]+", f"template_version: {version}", text)


class TemplateTests(unittest.TestCase):
    def test_the_manifest_lists_the_migration_and_the_new_version(self) -> None:
        text = lf(ROOT / ".template_sync/manifest.yaml")
        self.assertRegex(text, r"template_version: 0\.1\.(4[1-9]|[5-9][0-9])\b")
        self.assertIn("  - from: 0.1.40\n    to: 0.1.41\n    script: migrations/v0_1_40_to_v0_1_41.py\n", text)

    def test_chains_from_older_versions_reach_0_1_41(self) -> None:
        sync = load(SYNC_PATH, "sync_for_0_1_41")
        manifest = sync.parse_manifest(ROOT / ".template_sync/manifest.yaml")
        for start in ("0.0.0", "0.1.16", "0.1.39", "0.1.40"):
            chain = sync.resolve_migration_chain(manifest["migrations"], start, "0.1.41")
            self.assertEqual(chain[-1]["to"], "0.1.41", start)

    def test_the_design_note_exists_and_is_not_in_the_docs_index(self) -> None:
        self.assertIn(".tools/docs/migration_0_1_41.md", MIGRATION_PATH.read_text(encoding="utf-8"))
        self.assertTrue((DOCS / "migration_0_1_41.md").is_file())
        self.assertNotIn("migration_0_1_41.md", lf(DOCS / "README.md"))

    def test_the_resources_are_the_live_files_and_the_0_1_40_ones(self) -> None:
        for relative in MIGRATION.FILES:
            with self.subTest(file=str(relative)):
                self.assertEqual((MIGRATION.RESOURCE_ROOT / relative).read_bytes(), live(relative))
                self.assertNotEqual(previous(relative), live(relative))
        resources = sorted(p.relative_to(MIGRATION.RESOURCE_ROOT) for p in MIGRATION.RESOURCE_ROOT.rglob("*") if p.is_file())
        expected = sorted([*MIGRATION.FILES, *(Path("previous") / relative for relative in MIGRATION.FILES)])
        self.assertEqual(resources, expected)

    def test_the_older_tests_see_the_0_1_40_files(self) -> None:
        from _v0_1_41 import before_0_1_41

        for relative in MIGRATION.FILES:
            with self.subTest(file=str(relative)):
                self.assertEqual(before_0_1_41(relative, live(relative)), previous(relative))

    def test_the_lock_command_takes_the_best_version_of_every_index(self) -> None:
        source = live(Path(".tools/python/lock_requirements.py")).decode("utf-8")
        self.assertIn('"--index-strategy", "unsafe-best-match"', source)
        self.assertIn('LOCK_FORMAT = "2"', source, "a new format writes every lock file again")


class MergeTests(unittest.TestCase):
    """merge_requirements.py on a small app: the CPU index goes to requirements.txt only, the CUDA index to requirements_gpu.txt."""

    def run_merge(self, dependencies: list[str]) -> tuple[str, str]:
        work = Path(tempfile.mkdtemp(prefix="lc_0_1_41_merge_"))
        self.addCleanup(shutil.rmtree, work, True)
        (work / "notebooks" / "nb").mkdir(parents=True)
        lines = "\n".join(f"  - {dependency}" for dependency in dependencies)
        (work / "notebooks" / "nb" / "requirements.yaml").write_text(
            f'python_version: "3.12"\ndescription: test\ndependencies:\n{lines}\n', encoding="utf-8"
        )
        (work / "environment.yaml").write_text(
            "name: app\ndependencies:\n  - python=3.12\n  - jupyterlab=4.4.0\n", encoding="utf-8"
        )
        shutil.copy(ROOT / ".tools/python/merge_requirements.py", work / "merge_requirements.py")
        env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
        command = [sys.executable, "merge_requirements.py", "--source-dir", "notebooks", "--output", "requirements.txt"]
        result = subprocess.run(command, cwd=work, capture_output=True, text=True, env=env, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return lf(work / "requirements.txt"), lf(work / "requirements_gpu.txt")

    def test_a_pytorch_app_gets_the_cpu_index_and_the_gpu_file_keeps_the_cuda_index(self) -> None:
        cpu, gpu = self.run_merge(["torch==2.11.0", "pandas==2.2.2"])
        self.assertIn(MERGE.CPU_TORCH_EXTRA_INDEX_URL + "\n", cpu)
        self.assertNotIn("whl/cu128", cpu)
        self.assertIn(MERGE.GPU_TORCH_EXTRA_INDEX_URL + "\n", gpu)
        self.assertNotIn("whl/cpu", gpu)
        self.assertLess(cpu.index("whl/cpu"), cpu.index("torch=="), "the index comes before the packages")

    def test_an_app_without_pytorch_is_unchanged(self) -> None:
        cpu, gpu = self.run_merge(["pandas==2.2.2"])
        self.assertNotIn("download.pytorch.org", cpu)
        self.assertNotIn("download.pytorch.org", gpu)

    def test_an_index_the_notebook_names_is_kept_and_no_other_is_added(self) -> None:
        lines = ["--extra-index-url https://download.pytorch.org/whl/cu126", "torch==2.11.0"]
        self.assertEqual(MERGE.build_cpu_lines(lines), lines)
        self.assertEqual(MERGE.build_gpu_lines(lines), lines)


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp(prefix="lc_0_1_41_"))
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

    def test_an_app_of_0_1_40_gets_the_files_and_a_second_run_changes_nothing(self) -> None:
        log = self.run_migration()
        self.assert_template_state()
        self.assertIn(f"done: {len(MIGRATION.FILES)} file(s) changed", log)
        self.assertIn("Updates on notebook change", log)
        again = self.run_migration()
        self.assertIn("no repository changes were required", again)
        self.assert_template_state()

    def test_crlf_is_kept(self) -> None:
        for relative in MIGRATION.FILES:
            self.put(relative, previous(relative).replace(b"\n", b"\r\n"))
        self.assertNotIn("SKIPPED", self.run_migration())
        self.assert_template_state()
        for relative in MIGRATION.FILES:
            with self.subTest(file=str(relative)):
                self.assertNotIn(b"\n", (self.repo / relative).read_bytes().replace(b"\r\n", b""))

    def test_a_customised_script_is_skipped_with_what_to_do_by_hand(self) -> None:
        relative = MIGRATION.LOCK
        own = previous(relative) + b"\n# our own change\n"
        path = self.put(relative, own)
        log = self.run_migration()
        self.assertIn(f"{relative}: SKIPPED: customised (not the 0.1.40 template file)", log)
        self.assertIn("unsafe-best-match", log)
        self.assertEqual(path.read_bytes(), own)
        self.assertIn(f"done: {len(MIGRATION.FILES) - 1} file(s) changed", log)

    def test_missing_files_are_not_created(self) -> None:
        for relative in MIGRATION.FILES:
            (self.repo / relative).unlink()
        log = self.run_migration()
        for relative in MIGRATION.FILES:
            self.assertIn(f"{relative}: not present in this repository (nothing was created)", log)
        self.assertEqual([p for p in self.repo.rglob("*") if p.is_file()], [])

    def sync(self, start: str) -> subprocess.CompletedProcess[str]:
        manifest = self.repo / ".template_sync/manifest.yaml"
        if not manifest.exists():
            shutil.copytree(ROOT / ".template_sync", self.repo / ".template_sync")
            manifest.write_text(with_version(manifest.read_text(encoding="utf-8"), "0.1.41"), encoding="utf-8")
        command = [
            sys.executable, str(self.repo / ".template_sync/sync.py"), "--from-version", start, "--to-version", "0.1.41",
            "--repository-root", str(self.repo),
        ]
        env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
        return subprocess.run(command, capture_output=True, text=True, env=env, check=False)

    def test_the_sync_script_runs_the_migration_from_0_1_40(self) -> None:
        result = self.sync("0.1.40")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[migration 0.1.41]", result.stdout)
        self.assert_template_state()
        again = self.sync("0.1.40")
        self.assertIn("[migration 0.1.41] done: no repository changes were required", again.stdout)


if __name__ == "__main__":
    unittest.main()
