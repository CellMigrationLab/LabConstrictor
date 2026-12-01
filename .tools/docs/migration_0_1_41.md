# Template 0.1.41: the CPU build of PyTorch, and the best version of every package

Design note for the 0.1.41 migration (`.template_sync/migrations/v0_1_40_to_v0_1_41.py`). How a change reaches an installed copy is described in [migration_0_1_16.md](migration_0_1_16.md): a new installer is needed, nothing edits an existing install.

## 1. The problem

Found while building LabConstrictor-CAREamics (PyTorch, CAREamics):

* **Linux installs without a GPU downloaded about 2.5 GB they never use.** `requirements.txt` takes torch from PyPI, and PyPI's Linux torch is the CUDA build: the lock lists 15 `nvidia-*` wheels and `cuda-toolkit`, installed on every Linux computer, GPU or not.
* **The GPU lock had old copies of common packages.** `requirements_gpu.txt` adds the PyTorch CUDA index, and `uv pip compile` takes a package from the first index that has it. The PyTorch index also hosts torchmetrics, lightning-utilities, idna, packaging, tqdm, xarray, numpy...: the GPU lock had `torchmetrics==1.0.3` where the CPU lock had `1.8.2`, `lightning-utilities==0.11.8` against `0.15.3`. A notebook that pinned a version only PyPI has (`torchmetrics==1.8.2`) made the GPU lock fail, and the installer fell back to the unlocked file.

## 2. What changes

* `merge_requirements.py`: when torch, torchvision or torchaudio is required and the notebooks name no PyTorch index, `requirements.txt` gets `--extra-index-url https://download.pytorch.org/whl/cpu`. `requirements_gpu.txt` is built from the lines without it and keeps the CUDA 12.8 index (a CPU index there would remove the CUDA build).
* `lock_requirements.py`: `uv pip compile ... --index-strategy unsafe-best-match`, and `LOCK_FORMAT` 2 so every lock file is written again. With the two indexes, the lock takes `torch==2.11.0+cpu` (CPU file) or `+cu128` (GPU file) on Linux and Windows, `torch==2.11.0` from PyPI on macOS, and every other package at its best version.
* `notebook_requirements.md`: one paragraph on the PyTorch indexes.

Measured on LabConstrictor-CAREamics (careamics 0.3.5, torch 2.11): the CPU lock went from 125 to 105 lines (no `nvidia-*`, no `cuda-toolkit`); the GPU lock has the same torchmetrics, lightning-utilities and xarray as the CPU lock. The index strategy is safe here because the extra indexes are PyTorch's own.

Apps without PyTorch are not affected: their requirements files do not change, and their lock files are written again with the same content.

## 3. What the migration does

* Each file is replaced by the 0.1.41 file when it is still the template file last shipped, compared with LF line endings (the frozen 0.1.40 copies are in `.template_sync/resources/v0_1_40_to_v0_1_41/previous/`). The file keeps its own line endings.
* A file the app changed is left as it is (`SKIPPED`, with what to change by hand). A missing file is not created, and nothing is deleted. A second run changes nothing.
* `requirements.txt` and the lock files change at the next run of **Updates on notebook change** (a notebook change, or run it by hand).

## 4. Adopting it

Take this template version (the synchronization pull request), then run **Actions > Updates on notebook change > Run workflow** so that `requirements.txt` and the lock files are written again, and make a release.

## 5. What is checked here

* Tests (`tests/test_template_sync_0_1_41.py`): the resources are the live files and differ from the 0.1.40 ones; a 0.1.40 app reaches the live files with LF and CRLF line endings, and a second run changes nothing; a customised file is skipped with its note; a missing file is not created; the sync from 0.1.40 and the chain from older versions; the merge writes the CPU index into `requirements.txt` only, the CUDA index into `requirements_gpu.txt`, and nothing for an app without PyTorch; the lock command carries the index strategy.
* The older tests compare with the 0.1.40 files (`tests/_v0_1_41.py`, `before_0_1_41`).
