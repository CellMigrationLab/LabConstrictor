"""Make a small demo app from the LIVE template, ready for constructor, as an app repository is just before its release build.

Used by the installer round trip (.github/workflows/installer_roundtrip.yml, tests/smoke/installer_roundtrip.py): the installer built from
this folder is the one a release of an app would build, with the same construct.yaml, post_install / pre_uninstall scripts and release scripts.

What stands in for the setup form (LabConstrictor_streamlit fills in the placeholders of a new repository): the placeholders are filled in
with the demo values below, the images are drawn here (Pillow), the launcher icons are bundled as the form bundles them, and
app/python_scripts/hide_code_cells.py is made from its template. One notebook
(notebooks/Demo/Demo.ipynb) is added and notebooks/notebook_latest_versions.yaml written, as update_on_notebook_change.yml does. The app has Python code in src/ (package `demoapp`, tools module
`demoapp_lc_tools` with one tool), so the installer installs the package and registers the app for Napari and Fiji. Then the release scripts
run as release_constructor.yml runs them: bump_version.py, bump_constructor.py, bump_Welcome_notebook.py and check_placeholders.py.

Usage: python tests/smoke/make_demo_app.py DEST [--version 1.2.3]     (env: GITHUB_REPOSITORY_OWNER, the publisher of the Windows entry)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = "Demo App"
FOLDER = "Demo_App"  # UNDERSCORED_PROJECT_NAME: the installer's name, Uninstall-Demo_App.exe
PACKAGE = "demoapp"
OWNER = "CellMigrationLab"
REPO = "LabConstrictor-DemoApp"
PYTHON_VERSION = "3.11"
JUPYTERLAB_VERSION = "4.4.0"
LOGO = "app/logo"
# Longest first: a placeholder that contains another one is replaced before it (ICON_IMAGE_PATH before ICON_IMAGE).
PLACEHOLDERS = (
    ("UNDERSCORED_PROJECT_NAME", FOLDER),
    ("ICON_ICNS_IMAGE_PATH", f"BASE_PATH_KEYWORD/{APP}/demoapp.icns"),
    ("ICON_ICO_IMAGE_PATH", f"BASE_PATH_KEYWORD/{APP}/demoapp.ico"),
    ("ICON_IMAGE_PATH", f"BASE_PATH_KEYWORD/{APP}/demoapp.png"),
    ("HIDE_CODE_DISABLED", "False"),
    ("GITHUB_REPO_NAME", REPO),
    ("PYTHON_PROJ_NAME", PACKAGE),
    ("LOWER_PROJ_NAME", "demo_app"),
    ("PROJECT_NAME", APP),
    ("WELCOME_IMAGE", f"{LOGO}/demoapp_banner.png"),
    ("HEADER_IMAGE", f"{LOGO}/demoapp_header.png"),
    ("ICON_IMAGE", f"{LOGO}/demoapp.png"),
    ("VERSION_NUMBER", "0.0.1"),  # the initialisation value; bump_version.py writes the release version
    ("GITHUB_OWNER", OWNER),
    ("PYTHON_VERSION", PYTHON_VERSION),
    ("JUPYTERLAB_VERSION", JUPYTERLAB_VERSION),
)
# The files the form fills in (what the installer ships, and the templates the release scripts read); not .tools/python itself.
FILLED_FILES = ("construct.yaml", "setup.py", "environment.yaml", "README.md")
FILLED_FOLDERS = ("app", ".tools/templates")
SKIPPED = {".git", "tests", ".template_sync", "artifacts", "dist", "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache"}
TOOLS_MODULE = (
    "from labconstrictor_tools import Scalars, tool\n\n\n"
    '@tool("Double a number")\n'
    "def double(x: float = 2.0) -> Scalars:\n"
    '    return {"y": x * 2}\n'
)


def copy_template(dest: Path) -> None:
    def ignore(_folder: str, names: list[str]) -> set[str]:
        return {name for name in names if name in SKIPPED}

    shutil.copytree(ROOT, dest, ignore=ignore)


def fill(text: str) -> str:
    for name, value in PLACEHOLDERS:
        text = text.replace(name, value)
    return text


def fill_files(dest: Path) -> None:
    paths = [dest / name for name in FILLED_FILES if (dest / name).is_file()]
    for folder in FILLED_FOLDERS:
        paths.extend(p for p in (dest / folder).rglob("*") if p.is_file())
    for path in paths:
        try:
            data = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue  # images
        new = fill(data)
        if new != data:
            path.write_bytes(new.encode("utf-8"))


def draw_images(dest: Path) -> None:
    from PIL import Image, ImageDraw

    logo = dest / LOGO
    logo.mkdir(parents=True, exist_ok=True)

    def picture(size: tuple[int, int]) -> Image.Image:
        image = Image.new("RGB", size, (32, 96, 160))
        ImageDraw.Draw(image).text((8, 8), "Demo", fill=(255, 255, 255))
        return image

    icon = picture((256, 256))
    icon.save(logo / "demoapp.png")
    icon.save(logo / "demoapp.ico", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    icon.save(logo / "demoapp.icns")
    picture((164, 314)).save(logo / "demoapp_banner.png")
    picture((150, 57)).save(logo / "demoapp_header.png")


def add_icons_to_construct(dest: Path) -> None:
    """The form bundles the launcher icons next to the app's files (the paths of notebook_launcher.json)."""
    path = dest / "construct.yaml"
    lines = "".join(f"- {LOGO}/demoapp.{ext}: {APP}/demoapp.{ext}\n" for ext in ("icns", "ico", "png"))
    text = path.read_text(encoding="utf-8").replace("extra_files:\n", "extra_files:\n" + lines, 1)
    path.write_text(text, encoding="utf-8")


def add_package(dest: Path) -> None:
    """src/ with more than __init__.py files: bump_constructor.py then bundles setup.py, and the installer installs the package."""
    for relative, body in (
        (f"{PACKAGE}/__init__.py", '"""The demo app."""\n'),
        (f"{PACKAGE}/core.py", "def double(x: float) -> float:\n    return x * 2\n"),
        (f"{PACKAGE}_lc_tools/__init__.py", TOOLS_MODULE),
    ):
        path = dest / "src" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")


NOTEBOOK = {
    "cells": [{"cell_type": "code", "execution_count": None, "id": "version", "metadata": {}, "outputs": [], "source": ['current_version = "1.0"\n']}],
    "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
    "nbformat": 4,
    "nbformat_minor": 5,
}


def add_notebook(dest: Path) -> None:
    """One notebook, as an app has; update_on_notebook_change.yml then writes notebooks/notebook_latest_versions.yaml (here: its script)."""
    path = dest / "notebooks/Demo/Demo.ipynb"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(NOTEBOOK, indent=1) + "\n", encoding="utf-8")
    subprocess.run([sys.executable, ".tools/python/sync_notebook_versions.py"], cwd=dest, check=True)


def add_hide_code_cells(dest: Path) -> None:
    shutil.copyfile(dest / ".tools/templates/hide_code_cells.py", dest / "app/python_scripts/hide_code_cells.py")


def run_release_scripts(dest: Path, version: str) -> None:
    env = dict(os.environ)
    env.setdefault("GITHUB_REPOSITORY_OWNER", OWNER)
    for command in (
        [".tools/python/bump_version.py", version],
        [".tools/python/bump_constructor.py"],
        [".tools/python/bump_Welcome_notebook.py", OWNER, REPO],
        [".tools/python/check_placeholders.py"],
    ):
        print("+ python " + " ".join(command), flush=True)
        subprocess.run([sys.executable, *command], cwd=dest, env=env, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dest", type=Path)
    parser.add_argument("--version", default="1.2.3")
    args = parser.parse_args()
    dest: Path = args.dest.resolve()
    if dest.exists():
        raise SystemExit(f"{dest} exists; give a new folder")
    copy_template(dest)
    fill_files(dest)
    draw_images(dest)
    add_icons_to_construct(dest)
    add_package(dest)
    add_hide_code_cells(dest)
    add_notebook(dest)
    run_release_scripts(dest, args.version)
    print(f"demo app ready for constructor in {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
