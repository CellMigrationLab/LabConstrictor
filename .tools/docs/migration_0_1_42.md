# Template 0.1.42: no menuinst 2.5.2, and the installer names the version it installs

Design note for the 0.1.42 migration (`.template_sync/migrations/v0_1_41_to_v0_1_42.py`). How a change reaches an installed copy is described in [migration_0_1_16.md](migration_0_1_16.md): a new installer is needed, nothing edits an existing install.

## 1. The problem

* **No menu icon on Linux with menuinst 2.5.2.** menuinst 2.5.2 writes the line `Icon={_escape_desktop_string(self.render_key('icon')}` into the `.desktop` file, unrendered, so the menu entry of the app has no icon. Checked with a real install: menuinst 2.5.1 writes the path of the icon, 2.5.2 the broken line. It is fixed upstream (conda/menuinst#535) but not released. `environment.yaml` asked for `menuinst>=2`, so a new installer took 2.5.2.
* **The installer's last page named the previous version.** `bump_version.py` updates the version inside `conclusion_text` of `construct.yaml` with a one-line pattern. For a long project name the repository initialiser writes that value as a plain YAML scalar wrapped over two lines:

  ```yaml
  conclusion_text: Thank you! You have successfully installed LabConstrictor-CAREamics
    0.0.2.
  ```

  The pattern saw only the first line, which has no version, so the release left `0.0.2` in place: the installer of LabConstrictor-CAREamics 0.0.3 said 0.0.2 on its last page.

## 2. What changes

* `environment.yaml`: `- menuinst>=2,!=2.5.2`. A later menuinst (with the fix) is taken when it is released.
* `bump_version.py`: `bump_construct_text` first joins a plain `conclusion_text` written over several lines (the non-blank lines more indented than the key) into one line, which is how YAML reads it, then updates the version as before. The release writes the value on one line with the new version. A quoted one-line value, a bare one-line value and the `VERSION_NUMBER` placeholder are handled as before; a quoted or block (`|`, `>`) value over several lines is left to the one-line update.

## 3. What the migration does

* `environment.yaml`: only the line `- menuinst>=2` is changed, to `- menuinst>=2,!=2.5.2` (an app may have changed other lines; its comment and line endings are kept). A line that is already `menuinst>=2,!=2.5.2` is up to date. Any other menuinst requirement is left as it is (`SKIPPED`, with what to change by hand). With no menuinst line, nothing is added (a note says so).
* `bump_version.py` is replaced by the 0.1.42 file when it is still the template file last shipped, compared with LF line endings (the frozen 0.1.41 copy is in `.template_sync/resources/v0_1_41_to_v0_1_42/previous/`). The file keeps its own line endings. A customised file is left as it is (`SKIPPED`, with what to change by hand).
* A missing file is not created, nothing is deleted, and a second run changes nothing. `construct.yaml` is not edited by the migration: the next release writes `conclusion_text` on one line.

## 4. Adopting it

Take this template version (the synchronization pull request) and make a release: the new installer excludes menuinst 2.5.2 and its last page names the release version.

## 5. What is checked here

* Tests (`tests/test_template_sync_0_1_42.py`): the resources are the live file and differ from the 0.1.41 one; the live `environment.yaml` excludes 2.5.2; a 0.1.41 app reaches the 0.1.42 files with LF and CRLF line endings, and a second run changes nothing; only the menuinst line of a customised `environment.yaml` changes; another menuinst requirement and a customised `bump_version.py` are skipped with their notes; no menuinst line is added; a missing file is not created; an unreadable file does not stop the migration; the sync from 0.1.41 and the chain from older versions; `bump_construct_text` on a wrapped plain value (one line with the new version, LF and CRLF), a one-line quoted value, a one-line bare value and the `VERSION_NUMBER` placeholder.
* The older tests compare with the 0.1.41 files (`tests/_v0_1_42.py`, `before_0_1_42`).
