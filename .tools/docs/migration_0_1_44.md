# Template 0.1.44: lock files keep the git references the requirements write

Design note for the 0.1.44 migration (`.template_sync/migrations/v0_1_43_to_v0_1_44.py`). How a change reaches an installed copy is described in [migration_0_1_16.md](migration_0_1_16.md): a new installer is needed, nothing edits an existing install.

## 1. The problem

This was found in LabConstrictor-OpticalFlow3D. The app depends on two MorphoBricks bricks:
- `morphobricks-preprocessing`, from a git tag;
- `morphobricks-normalization`, also from a git tag.

Preprocessing itself requires normalization with the same tag string:

```
morphobricks-normalization @ git+https://github.com/CellMigrationLab/morphobricks-normalization.git@v0.10.0
morphobricks-preprocessing @ git+https://github.com/CellMigrationLab/morphobricks-preprocessing.git@v0.10.0
```

`lock_requirements.py` writes uv's resolution, and uv replaces each tag with its commit (`…normalization.git@1bdeb81…`). pip compares git URLs as text. So when it installed the lock file, it saw two requirements for normalization: the lock line with the commit, and preprocessing's with the tag. It refused with `ResolutionImpossible`. The conda check of **Updates on notebook change** then failed, and the workflow reverted the app's commit.

Any app that depends on two git packages, one of which requires the other by tag, hits this. The MorphoBricks bricks all depend on one another this way.

## 2. What changes

- `lock_requirements.py`, after uv's resolution: a git package that the requirements file names directly keeps the URL the file writes (the tag). The commit uv resolved follows as a comment, for example:

  ```
  morphobricks-normalization @ git+https://…/morphobricks-normalization.git@v0.10.0  # resolved: git+https://…@1bdeb81…
  ```

  pip then finds one requirement per package and installs the same commit uv resolved.
- A git package that is only a dependency of a dependency keeps uv's line. List it in the notebook's `requirements.yaml` with the same string as the package that requires it.
- `LOCK_FORMAT` is now 3, so every lock file is written again at the next run of the requirements workflow. For apps without git requirements the content is the same.

A tag can move, so the lock now pins a git package by its tag rather than its commit. The comment records which commit the tag pointed to when the lock was written.

Checked on the OpticalFlow3D requirements with uv 0.9 and pip 25:
- before the change, `pip install --dry-run -r requirements.lock.txt` fails with `ResolutionImpossible`;
- after it, the same command succeeds and installs normalization at `1bdeb81` and preprocessing at `0a26b48`, the commits uv resolved.

## 3. What the migration does

- `lock_requirements.py` is replaced by the 0.1.44 file when it is still the template file last shipped. The comparison uses LF line endings; the frozen 0.1.43 copy is in `.template_sync/resources/v0_1_43_to_v0_1_44/previous/`. The file keeps its own line endings.
- A file the app changed is left as it is (`SKIPPED`, with what to change by hand). A missing file is not created, and nothing is deleted. A second run changes nothing.
- The lock files change at the next run of **Updates on notebook change**: a notebook change, or run it by hand.

## 4. Adopting it

1. Take this template version (the synchronization pull request).
2. Run **Actions > Updates on notebook change > Run workflow** so the lock files are written again.
3. Make a release.

An app whose commit the workflow reverted can then apply that commit again.
