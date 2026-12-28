# Visual Dupe — Complete Technical Investigation Report

**Project Root:** `C:\Users\chara\OneDrive\Documents\PHOTO DUPLICATOR FINDER`  
**Application Directory:** `C:\Users\chara\OneDrive\Documents\PHOTO DUPLICATOR FINDER\visual-dupe`  
**Report Date:** 2026-12-28  
**Investigation Mode:** Read-only (no project files modified, deleted, or installed; only `PROJECT_REPORT.md` created). Tests and probes ran only against temporary copies in `%TEMP%` outside OneDrive. No user photos were opened or moved.

**Audience & Convention:** Written for another AI that cannot see the repository. Every finding is labeled either:
- **`proven by running`** — executed against a temporary copy of the code outside OneDrive (or read-only SQLite query / filesystem check), with exact output quoted.
- **`found by reading`** — established directly from source code inspection without executing that code path (for example, code requiring `PySide6` or `imagehash`, which are not installed in any working Python interpreter on this machine).

---

## 1. Purpose, Features, Folder Structure, Dependencies, and How to Run

### 1.1 Purpose & Claimed Features
**Visual Dupe** (`visual-dupe/README.md`) is a local-first Windows desktop application (PySide6 GUI + secondary CLI) intended to detect:
1. **Exact byte-for-byte duplicates** using SHA-256 hashing.
2. **Visually similar / duplicate images** (resized, re-saved, compressed, format-converted) using perceptual hashes (`pHash`, `dHash`, `aHash`), Hamming distance scoring, and Union-Find clustering.
3. **Quality ranking ("Keep This")** using resolution, format bonus, and file size.
4. **Safe deletion** by moving selected images to the OS Recycle Bin via `send2trash`.
5. **Caching** of file stats, SHA-256, perceptual hashes, dimensions, and format in SQLite (`cache.db`).
6. **Background execution** via PySide6 `QThread` workers (`ScanWorker` and `ThumbnailWorker`).

### 1.2 Observed Folder Structure & Exact Sizes

```text
C:\Users\chara\OneDrive\Documents\PHOTO DUPLICATOR FINDER\
├── .pytest_cache\                  (5 files, 824 bytes; root pytest cache)
├── venv\                           (13,348 files, 1,036,415,340 bytes / 988.4 MB; BROKEN Python 3.10 venv)
├── visual_dupe.log                 (0 bytes, last modified 2026-10-07 22:28:02)
├── workspace_audit_report.md       (13,823 bytes, prior audit report copied into root)
├── PROJECT_REPORT.md               (this report — only file created by this investigation)
└── visual-dupe\                    (48 files TOTAL, 257,502 bytes / 251.47 KB)
    ├── .pytest_cache\              (pytest cache; lastfailed records deleted test_cache!)
    ├── app.py                      (920 B, 37 lines)
    ├── build.bat                   (237 B, 6 lines)
    ├── cache.db                    (98,304 B / 96 KB; SQLite DB with 247 rows — see Section 1.5)
    ├── cli.py                      (2,155 B, 64 lines)
    ├── README.md                   (3,652 B, 67 lines)
    ├── requirements.txt            (99 B, 6 lines)
    ├── visual_dupe.log             (0 B, last modified 2026-10-07 22:35:48)
    ├── config\
    │   ├── __pycache__\
    │   └── settings.py             (1,126 B, 45 lines)
    ├── core\
    │   ├── __pycache__\
    │   ├── grouping.py             (2,196 B, 71 lines)
    │   ├── hash_engine.py          (1,407 B, 43 lines)
    │   ├── image_loader.py         (2,343 B, 69 lines)
    │   ├── ranking.py              (1,778 B, 57 lines)
    │   ├── scanner.py              (7,120 B, 192 lines)
    │   └── similarity.py           (1,710 B, 49 lines)
    ├── database\
    │   ├── __pycache__\
    │   └── database.py             (3,463 B, 87 lines)
    ├── tests\
    │   ├── __pycache__\
    │   ├── test_e2e_headless.py    (13,600 B, 340 lines)
    │   ├── test_gui_e2e.py         (4,538 B, 121 lines)
    │   └── test_similarity.py      (1,517 B, 48 lines)
    ├── ui\
    │   ├── __pycache__\
    │   ├── home_view.py            (9,530 B, 234 lines)
    │   ├── main_window.py          (4,057 B, 131 lines)
    │   ├── results_view.py         (8,782 B, 220 lines)
    │   └── widgets\
    │       ├── __pycache__\
    │       ├── group_widget.py     (4,591 B, 125 lines)
    │       └── image_card.py       (3,747 B, 101 lines)
    └── workers\
        ├── __pycache__\
        ├── scan_worker.py          (2,545 B, 77 lines)
        └── thumbnail_worker.py     (1,013 B, 28 lines)
```

Exact breakdown inside `visual-dupe\`:
- **23** source/test/config/script/doc files = **82,126 bytes (80.20 KB)**
- **23** cache files (`__pycache__\` + `.pytest_cache\`) = **77,072 bytes (75.27 KB)**
- **1** `cache.db` = **98,304 bytes (96.00 KB)**
- **1** `visual_dupe.log` = **0 bytes**
- **Total:** `23 + 23 + 1 + 1 = 48` files, **257,502 bytes (251.47 KB)** (`proven by running`).

Repository hygiene (`proven by running`):
- **Not a Git repository:** `git status` exits with `fatal: not a git repository (or any of the parent directories): .git`.
- No `.gitignore` in root or in `visual-dupe\`.
- No `config.json` exists in `visual-dupe\`.
- No `__init__.py` files exist in any package directory (`config`, `core`, `database`, `ui`, `ui/widgets`, `workers`, `tests`) — Python 3 treats them as namespace packages.

### 1.3 Dependencies (`visual-dupe/requirements.txt`)
```text
PySide6>=6.5.0
Pillow>=9.5.0
opencv-python>=4.8.0
imagehash>=4.3.1
numpy>=1.24.0
send2trash>=1.8.2
```

Notes:
- **Unpinned lower bounds only** (no lockfile, no upper bounds).
- **`opencv-python>=4.8.0` is unused:** `Select-String` across all `.py` files found zero occurrences of `cv2` or `opencv` (`proven by running`), while `venv\Lib\site-packages\cv2` occupies **112.39 MB**.
- **Missing `pillow-heif`:** `.heic` is in `SUPPORTED_EXTENSIONS` and `ranking.py`, but `pillow-heif` is not listed or installed (`found by reading` + `proven by running`).
- **Missing dev/build deps:** `pytest` and `pyinstaller` are installed in the broken `venv` but absent from `requirements.txt`.
- **README vs venv mismatch:** `README.md:32` says `Requirements: Python 3.11+`, while `venv/pyvenv.cfg` records `version = 3.10.11`.

### 1.4 Environment State (`proven by running`)

#### Broken Project `venv\`
- `venv\pyvenv.cfg`:
  ```ini
  home = C:\Users\chara\AppData\Local\Programs\Python\Python310
  include-system-site-packages = false
  version = 3.10.11
  ```
- Running `.\venv\Scripts\python.exe --version` fails with exit code **103**:
  ```text
  No Python at '"C:\Users\chara\AppData\Local\Programs\Python\Python310\python.exe'
  ```
- `venv\` contains **13,348 files (988.4 MB)** inside `OneDrive\Documents\`.
- Top package directory sizes in `venv\Lib\site-packages\` (inspected by directory size only, no source contents read):
  - `PySide6`: **632.16 MB**
  - `cv2`: **112.39 MB** (unused)
  - `scipy`: **111.03 MB** (transitive dependency of `ImageHash`)
  - `numpy`: **27.50 MB**
  - `PIL`: **14.83 MB**
  - `pywt`: **7.92 MB** (transitive dependency of `ImageHash`)
  - `imagehash`: **0.05 MB**
- `.dist-info` packages present in broken `venv\Lib\site-packages\`:
  `altgraph-0.17.5`, `colorama-0.4.6`, `exceptiongroup-1.3.1`, `ImageHash-4.3.2`, `iniconfig-2.3.1`, `numpy-2.2.6`, `opencv_python-5.0.0.93`, `packaging-26.3`, `pefile-2024.8.26`, `pillow-12.3.0`, `pip-23.0.1`, `pluggy-1.6.0`, `pygments-2.21.0`, `pyinstaller-6.22.3`, `pyinstaller_hooks_contrib-2026.8`, `pyside6-6.11.2`, `pyside6_addons-6.11.2`, `pyside6_essentials-6.11.2`, `pytest-9.1.1`, `pywavelets-1.8.0`, `pywin32_ctypes-0.2.3`, `scipy-1.15.3`, `send2trash-2.1.0`, `setuptools-65.5.0`, `shiboken6-6.11.2`, `tomli-2.4.1`, `typing_extensions-4.16.0`.

#### Working Python Interpreters on This Machine (`proven by running`)
`uv python list --only-installed`:
1. `cpython-3.15.2-windows-x86_64-none` — `C:\Users\chara\AppData\Local\Programs\Python\Python315\python.exe`
   - Has `numpy 2.5.5`, `pillow 13.0.0`, `Send2Trash 2.2.0` (plus Jupyter/data packages).
   - **Missing:** `PySide6`, `imagehash`, `pytest`, `cv2`, `pillow_heif`, `scipy`, `pywt`, `PyInstaller`.
2. `cpython-3.12.16-windows-x86_64-none` — `C:\Users\chara\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\python.exe` (only `pip 26.2.2`).
3. `cpython-3.11.18-windows-x86_64-none` — `C:\Users\chara\AppData\Roaming\uv\python\cpython-3.11-windows-x86_64-none\python.exe` (only `pip 26.2.2`, `setuptools 84.2.0`).

Other environment facts:
- `where.exe python` returns `C:\Users\chara\AppData\Local\Programs\Python\Python315\python.exe` and `C:\Users\chara\AppData\Local\Microsoft\WindowsApps\python.exe`.
- `where.exe py` returns `C:\Users\chara\AppData\Local\Programs\Python\Launcher\py.exe`, yet `py -0p` outputs `No installed Pythons found!` (reason not investigated further).
- Notice: **None** of the working Python interpreters can currently run `app.py`, `cli.py`, `core.scanner`, `core.similarity`, `core.hash_engine`, or `pytest` without installing dependencies.

### 1.5 State of `visual-dupe/cache.db` (Read-Only Metadata Inspection, `proven by running`)
Queried with `file:...?mode=ro` (no photos opened):
- Schema:
  ```sql
  CREATE TABLE images (
      filepath TEXT PRIMARY KEY,
      file_size INTEGER,
      modified_time REAL,
      sha256 TEXT,
      phash TEXT,
      dhash TEXT,
      ahash TEXT,
      width INTEGER,
      height INTEGER,
      format TEXT
  )
  ```
- **Total rows:** `247` (`247` distinct `filepath` values).
- **Directory breakdown:**
  - **228 rows** point to a **non-temp local folder** `C:/phn 2 uswwer - Copy` and 6 subfolders:
    - `131` — `C:/phn 2 uswwer - Copy`
    - `71` — `C:/phn 2 uswwer - Copy\hd`
    - `14` — `C:/phn 2 uswwer - Copy\B'Day Story`
    - `6` — `C:/phn 2 uswwer - Copy\WAIFU\WAIFUUUUU`
    - `3` — `C:/phn 2 uswwer - Copy\WAIFU\senior`
    - `2` — `C:/phn 2 uswwer - Copy\pics`
    - `1` — `C:/phn 2 uswwer - Copy\WAIFU`
  - **19 rows** point to `C:\Users\chara\AppData\Local\Temp\visual_dupe_gui_test` (which no longer exists on disk — `TEMP visual_dupe_gui_test exists: False`).
- **Path separator inconsistency:** `mixed_slash=228`, `fwd_only=0`, `back_only=19`. Every real folder entry mixes `/` (from `QFileDialog.getExistingDirectory`) and `\` (from `os.path.join` inside `os.walk`).
- **Extension vs detected Pillow format:**
  - `('.heic', 'JPEG', has_phash=True, has_dhash=True, has_ahash=True, w>0, h>0): 43`
  - `('.jpg', 'JPEG', True, True, True, True, True): 200`
  - `('.jpg', 'UNKNOWN', False, False, False, False, False): 1` (the synthetic `corrupt_image.jpg` from `visual_dupe_gui_test`)
  - `('.png', 'PNG', True, True, True, True, True): 2`
  - `('.webp', 'WEBP', True, True, True, True, True): 1`
- **All 43 `.heic`-extension rows in `cache.db` were decoded by Pillow as `JPEG` format**, not true HEIF/HEIC (we did NOT open those files; this comes strictly from the `format` column in `cache.db`).
- **Non-test rows with empty hashes:** `0`.
- **Hash lengths:** `(sha256, phash, dhash, ahash)` = `(64, 16, 16, 16)` for 246 rows; `(64, 0, 0, 0)` for 1 row (corrupt test file).
- **Exact SHA-256 duplicate groups currently recorded in `cache.db`:** `4` groups totaling `13` rows (did not inspect which folders/files they belong to).
- **Sample `file_size`, `modified_time`, `width`, `height` types:** `int`, `float`, `int`, `int` (sample non-test value: `modified_time = 1787438717.0`).

### 1.6 State of `.pytest_cache\` (`proven by running`)
- Root `.pytest_cache\v\cache\nodeids`: lists the 4 tests in `visual-dupe/tests/test_similarity.py`. `lastfailed`: `{}`.
- `visual-dupe\.pytest_cache\v\cache\nodeids`: lists those 4 tests **plus** `"tests/test_e2e_headless.py::test_cache"`.
- `visual-dupe\.pytest_cache\v\cache\lastfailed`: `{"tests/test_e2e_headless.py::test_cache": true}` (stale reference to a test function that no longer exists in `test_e2e_headless.py`).

### 1.7 How to Run the App (Intended vs Current Reality)
Intended (from `README.md` and `build.bat`):
- GUI: `cd visual-dupe && python app.py`
- CLI: `cd visual-dupe && python cli.py "C:\Path\To\Photos" --threshold 90.0` (optional `--exact-only`)
- Build EXE: `cd visual-dupe && build.bat` (calls `..\venv\Scripts\activate.bat` then `pyinstaller --name "VisualDupe" --windowed --onefile --hidden-import PySide6 app.py`)

Current reality (`proven by running`):
- **Cannot run right now** using either `.\venv\Scripts\python.exe` (exit 103, missing Python 3.10) or any installed Python (3.11, 3.12, 3.15 all lack `PySide6` and `imagehash`).
- To run after fixing the environment (do NOT do this during investigation): recreate venv (e.g. with Python 3.11 or 3.12 via `uv`, preferably outside OneDrive; note PySide6 wheel availability on 3.15 is unverified), install `requirements.txt` (ideally removing unused `opencv-python` and adding `pillow-heif` if real HEIC files are needed).

---

## 2. File-by-File Inventory (Classes, Functions, Purpose)

| File | Lines | Classes & Main Functions | Purpose & Key Notes |
| --- | ---: | --- | --- |
| `visual-dupe/app.py` | 37 | `main()` | GUI entry point. Configures `logging.FileHandler("visual_dupe.log")` at module import time (line 13), **before** `main()` runs `os.chdir(application_path)` (line 25). Imports `MainWindow` (line 4), which imports `app_settings` before `os.chdir`. Sets Qt style `"Fusion"`. |
| `visual-dupe/cli.py` | 64 | `format_size(size_bytes)`, `main()` | CLI entry point. Flags: positional `directory`, `--threshold` (float, default `85.0`), `--exact-only`. Calls `Scanner()` (relative `cache.db`), `scan_directories([args.directory])` (always recursive), `analyze_similarity(...)` (no progress callback). Prints **only counts** and estimated space saved (using max `file_size`, NOT `ranking.rank_group`). Cannot print paths or delete files. |
| `visual-dupe/build.bat` | 6 | (batch script) | Calls `"..\venv\Scripts\activate.bat"` (broken), runs `pyinstaller --name "VisualDupe" --windowed --onefile --hidden-import PySide6 app.py`, unconditionally echoes `"Build complete."` without checking `%ERRORLEVEL%`. |
| `visual-dupe/requirements.txt` | 6 | (dependency list) | Lists `PySide6>=6.5.0`, `Pillow>=9.5.0`, `opencv-python>=4.8.0` (unused), `imagehash>=4.3.1`, `numpy>=1.24.0`, `send2trash>=1.8.2`. |
| `visual-dupe/README.md` | 67 | (documentation) | Documents 6-stage pipeline, exact vs visual duplicates, features, install/run, PyInstaller build, known limitations. Claims Python 3.11+ and lists HEIC as supported. |
| `visual-dupe/config/settings.py` | 45 | `Settings` (`__init__`, `load`, `save`, `get`, `set`); module global `app_settings = Settings()` | Reads/writes relative `"config.json"`. Defines 7 default keys; only 2 (`similar_threshold`, `include_subfolders`) are read anywhere. Swallows all read/write exceptions silently. Runs `load()` at import time. |
| `visual-dupe/database/database.py` | 87 | `CacheDB` (`__init__`, `_init_db`, `get_cached_info`, `update_cached_info`, `clear_cache`) | SQLite persistence for table `images`. Has `ALTER TABLE ... ADD COLUMN ahash` migration. Uses `with sqlite3.connect(...) as conn:` (does NOT close connections). Exact match on `(filepath, file_size, modified_time)`. `clear_cache()` is never called. |
| `visual-dupe/core/hash_engine.py` | 43 | `get_file_hash(filepath, block_size=65536)`, `get_perceptual_hashes(image)` | Computes SHA-256 hex digest in 64 KB blocks, and 8×8 (64-bit) `phash`, `dhash`, `average_hash` via `imagehash`. Unused import `ExifTags` (line 1). `import hashlib` inside function (line 10). |
| `visual-dupe/core/image_loader.py` | 69 | `load_image_safe(filepath, max_size=(800, 800))`, `extract_metadata(filepath)`, `get_file_stats(filepath)` | Loads image with Pillow, manually rotates EXIF orientations `3/6/8` only (misses `2/4/5/7`), converts to RGB, thumbnails with `LANCZOS`. Does not close `Image.open` handle in `load_image_safe`. Unused import `shutil` (line 4). `extract_metadata` ignores EXIF orientation. `get_file_stats` returns `{size: 0, modified: 0.0}` on error. |
| `visual-dupe/core/ranking.py` | 57 | `calculate_quality_score(record)`, `rank_group(group)` | Quality score = resolution (max 50, capped at 4K) + format bonus (max 20) + file size (max 30, capped at 10 MB), capped at 100. `rank_group` sorts descending and returns `(best_record, others)` or `(None, [])` for empty list. |
| `visual-dupe/core/similarity.py` | 49 | `calculate_similarity(hash1_str, hash2_str)`, `calculate_combined_similarity(phash1, phash2, dhash1, dhash2, ahash1="", ahash2="")` | Decodes hex strings via `imagehash.hex_to_hash`, computes Hamming distance normalized to 0–100%. Combines `0.55*p + 0.35*d + 0.10*a` when both `ahash` strings are truthy, else `0.60*p + 0.40*d`. Bare `except Exception: return 0.0`. |
| `visual-dupe/core/grouping.py` | 71 | `UnionFind` (`__init__`, `add`, `find`, `union`, `get_groups`), `group_exact_duplicates(image_records)`, `group_similar_images(image_records, similarity_matrix, threshold)` | Exact duplicates grouped by `sha256` dict. Visual duplicates clustered by single-linkage Union-Find (path compression + union by rank) for all pairs with `sim >= threshold`. |
| `visual-dupe/core/scanner.py` | 192 | Constant `SUPPORTED_EXTENSIONS`; `Scanner` (`__init__`, `scan_directories`, `analyze_similarity`, `cancel`) | Collects image paths (no deduplication), reads stats/cache or computes hashes+metadata and writes cache, groups exact duplicates, runs $O(N^2)$ pairwise perceptual comparison, clusters with Union-Find, attempts to separate exact from visual groups (buggy when exact dup also has a visual match). |
| `visual-dupe/workers/scan_worker.py` | 77 | `ScanWorker(QThread)` (`__init__`, `run`, `cancel`); signals `progress`, `finished_scan`, `error` | Runs `Scanner().scan_directories` then `Scanner().analyze_similarity` in a worker `QThread`. Discards `similarity_matrix`. Resets `is_cancelled = False` inside `run()`. Emits progress per image in Phase 1 and per 5,000 pairs in Phase 2. |
| `visual-dupe/workers/thumbnail_worker.py` | 28 | `ThumbnailWorker(QThread)` (`__init__`, `run`); signal `thumbnail_ready` | Loads image via `load_image_safe`, re-encodes to JPEG in `BytesIO`, loads into `QImage`, creates `QPixmap` **in the worker thread** (unsafe in Qt!), emits `(filepath, pixmap)`. Uses `print()` for errors. |
| `visual-dupe/ui/main_window.py` | 131 | Constant `DARK_STYLE`; `MainWindow(QMainWindow)` (`__init__`, `_start_scan`, `_cancel_scan`, `_on_scan_finished`, `_on_scan_error`, `_show_home`, `_remove_results_view`) | Top-level window (`1100×720` min) with `QStackedWidget` switching between `HomeView` and `ResultsView`. Reads only `similar_threshold` and `include_subfolders` from `app_settings`. No `closeEvent` thread shutdown. Unused import `Qt`. |
| `visual-dupe/ui/home_view.py` | 234 | `HomeView(QWidget)` (`__init__`, `_setup_ui`, `dragEnterEvent`, `dropEvent`, `add_directories`, `_add_folder`, `_remove_selected_folder`, `_refresh_list`, `_on_start_scan`, `update_progress`, `reset_ui`); signal `start_scan` | Dark-themed landing page with folder list, drag-and-drop (dirs only), `+ Add Folder` / `Remove Selected` buttons, `SCAN IMAGES` button, and hidden progress frame with `Cancel Scan`. Stores folders in unnormalized `set()`. Unused imports `QListWidgetItem`, `QSizePolicy`. No Settings UI. |
| `visual-dupe/ui/results_view.py` | 220 | `ResultsView(QWidget)` (`__init__`, `_setup_ui`, `_calculate_recoverable_space`, `_on_selection_changed`, `_update_footer`, `_delete_selected`); signal `go_home` | Displays stats bar, scrollable list of `GroupWidget`s (exact then visual; no similarity % passed for visual), empty state referencing nonexistent Settings UI, footer selection count/size, and `Move Selected to Recycle Bin` button calling `send2trash` synchronously on GUI thread. Unused import `QSizePolicy` and unused locals `exact_count`, `visual_count`. |
| `visual-dupe/ui/widgets/group_widget.py` | 125 | `GroupWidget(QFrame)` (`__init__`, `_setup_ui`, `_select_all_except_best`, `_clear_selection`); signal `selection_changed` | Renders one duplicate cluster: header (index, type, optional similarity badge, estimated MB saved, `Select Duplicates`, `Clear`) + fixed-height (`290px`) horizontal scroll area of `ImageCard`s. Compares `record == self.best_record` by value equality, not identity. Unused imports `QWidget`, `os`. |
| `visual-dupe/ui/widgets/image_card.py` | 101 | `ImageCard(QWidget)` (`__init__`, `setup_ui`, `load_thumbnail`, `_set_thumbnail`, `_on_check_toggled`, `set_checked`, `is_checked`); signal `selection_changed` | Card (`180–210px` wide) displaying thumbnail label (`"Loading..."` forever on failure), optional `"✓ Keep This"` badge, filename checkbox, and wrapped `w × h | size MB \n format \n filepath`. Immediately spawns a dedicated `ThumbnailWorker(QThread)` per card. Unused import `QImage`. |
| `visual-dupe/tests/test_similarity.py` | 48 | `test_calculate_similarity_exact`, `test_calculate_similarity_different`, `test_calculate_quality_score`, `test_rank_group` | 4 basic pytest unit tests. Unused imports `pytest`, `calculate_combined_similarity`. |
| `visual-dupe/tests/test_e2e_headless.py` | 340 | `make_realistic_photo`, `save_image`, `create_test_dataset`, `run_headless_scan`, `verify_cache` | Script (`__main__` only; 0 pytest-collected tests). Hardcodes broken `sys.path.insert(0, 'c:/PHOTO DUPLICATOR FINDER/visual-dupe')` (line 11). Generates 19 synthetic images in `%TEMP%\visual_dupe_test` (never deletes them afterward). |
| `visual-dupe/tests/test_gui_e2e.py` | 121 | `test_gui_workflow()` | GUI workflow test. Hardcodes broken `sys.path.insert(0, 'c:/PHOTO DUPLICATOR FINDER/visual-dupe')` (line 11). Imports `create_test_dataset` from `tests.test_e2e_headless`. Calls `win._start_scan([test_dir])` which writes into default `cache.db` in cwd (polluting real `visual-dupe/cache.db`). Unused imports `QTimer`, `Qt`. |

---

## 3. Full Flow: Choosing a Folder to Deleting Files

### 3.1 GUI Flow Flowchart

```mermaid
flowchart TD
    A["Launch visual-dupe/app.py"] --> B["Module load: FileHandler('visual_dupe.log') & import MainWindow -> app_settings.load('config.json')"]
    B --> C["main(): os.chdir(app_dir), QApplication, Fusion style, MainWindow.show()"]
    C --> D["HomeView: + Add Folder (QFileDialog) or Drag & Drop (QUrl.toLocalFile)"]
    D --> E["HomeView.directories.add(path) [unnormalized set]"]
    E --> F["Click 'SCAN IMAGES' -> HomeView._on_start_scan()"]
    F --> G["Emit start_scan(list(directories)) -> MainWindow._start_scan()"]
    G --> H["Read app_settings: similar_threshold (85.0), include_subfolders (True)"]
    H --> I["Spawn ScanWorker(QThread).start()"]
    I --> J["ScanWorker.run(): Scanner(db_path='cache.db')"]
    J --> K["Phase 1: scan_directories() -> collect paths -> os.stat -> CacheDB lookup"]
    K -- "Cache miss" --> L["SHA-256 + extract_metadata + load_image_safe + pHash/dHash/aHash"]
    L --> M["CacheDB.update_cached_info() (even if empty/failed!)"]
    K -- "Cache hit" --> N["Reuse cached record"]
    M --> O["Phase 2: analyze_similarity()"]
    N --> O
    O --> P["group_exact_duplicates() by SHA-256"]
    O --> Q["O(N^2) pairwise calculate_combined_similarity()"]
    Q --> R["Union-Find group_similar_images(sim >= threshold)"]
    R --> S["Filter groups with single SHA-256 in exact_group_shas (overlap bug!)"]
    S --> T["ScanWorker emits finished_scan(exact_groups, visual_groups, records) [discards similarity_matrix]"]
    T --> U["MainWindow._on_scan_finished(): reset_ui() hides progress frame"]
    U --> V["Create ResultsView(exact_groups, visual_groups, records)"]
    V --> W["For each group -> GroupWidget -> rank_group() -> ImageCard per record"]
    W --> X["Each ImageCard immediately starts its own ThumbnailWorker(QThread)"]
    X --> Y["ThumbnailWorker creates QPixmap in worker thread (unsafe!) -> signal -> QLabel"]
    W --> Z["User checks boxes or clicks 'Select Duplicates' (keeps best_record by ==)"]
    Z --> AA["ResultsView.selected_files set updated + footer recalculated"]
    AA --> AB["Click 'Move Selected to Recycle Bin' -> QMessageBox.question"]
    AB -- "Yes" --> AC["Sync loop on GUI thread: send2trash(os.path.normpath(fp))"]
    AC --> AD["QMessageBox.information('Done'); cards, stats, cache.db NOT updated"]
```

### 3.2 Step-by-Step GUI Path
1. **Startup (`app.py:1-34`):**
   - `app.py:4` imports `MainWindow`, which imports `config.settings` (`main_window.py:6`), which executes `app_settings = Settings()` (`settings.py:45`) and reads `"config.json"` from the **caller's cwd** before `os.chdir(application_path)` (`app.py:25`).
   - `app.py:13` opens `logging.FileHandler("visual_dupe.log")` in the **caller's cwd** before `os.chdir(application_path)`.
   - `app.py:25` changes cwd to the folder containing `app.py` (or `sys.executable` when frozen).
   - `MainWindow` shows `HomeView` inside a `QStackedWidget`.
2. **Folder Selection (`home_view.py:172-203`):**
   - `+ Add Folder` calls `QFileDialog.getExistingDirectory(...)` (on Windows, returns forward slashes `C:/...`).
   - Drag-and-drop reads `url.toLocalFile()` and adds only `os.path.isdir(path)`.
   - Stored verbatim in `self.directories` (`set()`), with no `normpath`/`normcase` or overlap check.
3. **Starting Scan (`home_view.py:206-218` → `main_window.py:84-92` → `scan_worker.py:25-72`):**
   - Disables `btn_scan`, shows `_progress_frame`, sets indeterminate progress bar (`maximum=0`).
   - Emits `start_scan(list(self.directories))`.
   - `MainWindow._start_scan` reads `similar_threshold` (default `85.0`) and `include_subfolders` (default `True`), creates `ScanWorker`, connects `progress`, `finished_scan`, `error`, and starts the thread.
4. **Phase 1 — Discovery & Hashing (`scanner.py:19-102`):**
   - Walks directories with `os.walk` (if `recursive`) or `os.listdir` (if not).
   - Keeps files whose lowercased extension is in `SUPPORTED_EXTENSIONS`. Does NOT deduplicate paths.
   - For each path: calls `get_file_stats`, queries `CacheDB.get_cached_info(path, size, mod_time)`.
   - On miss: calculates SHA-256, `extract_metadata`, `load_image_safe`, `get_perceptual_hashes`, and writes to `cache.db` unconditionally (even on failure).
   - Emits `progress(i + 1, total, path)` for every single image.
5. **Phase 2 — Exact & Visual Analysis (`scanner.py:104-189`):**
   - Resets `self.cancel_flag = False` (line 115).
   - Computes `exact_groups = group_exact_duplicates(records)`.
   - Filters `valid_records` to those with truthy `phash` and `dhash`.
   - Runs double loop over all `(i, j)` pairs (`i < j`), calling `calculate_combined_similarity`.
   - Appends `(fp1, fp2, sim)` to `similarity_matrix` if `sim >= sim_threshold` (or `100.0` if same SHA-256 already in `exact_group_shas`).
   - Emits progress every `5000` comparisons.
   - Clusters via `group_similar_images(valid_records, similarity_matrix, sim_threshold)`.
   - Skips clustered groups only if `len(shas_in_group) == 1 and shas_in_group.issubset(exact_group_shas)`.
   - `ScanWorker` emits `finished_scan(exact_groups, visual_groups, records)` (discarding `similarity_matrix`).
6. **Results Display (`main_window.py:99-113` → `results_view.py:14-147` → `group_widget.py` → `image_card.py`):**
   - `reset_ui()` hides `_progress_frame` and resets label to `"Ready"`.
   - If `self._worker.is_cancelled`, sets hidden `lbl_progress` to `"Scan cancelled."` and returns.
   - Builds `ResultsView`: computes stats bar and recoverable MB (calling `rank_group` per group).
   - Instantiates a `GroupWidget` per group (exact groups pass `similarity=100.0`; visual groups pass default `similarity=None`).
   - Each `GroupWidget` calls `rank_group` again, marks `record == self.best_record` with `"✓ Keep This"`, and creates one `ImageCard` per record.
   - Each `ImageCard.__init__` immediately launches a `ThumbnailWorker(QThread)`.
7. **Selection (`image_card.py:94-98`, `group_widget.py:119-125`, `results_view.py:160-181`):**
   - Toggling a card checkbox emits `(checked, filepath)` → `ResultsView._on_selection_changed` adds/discards `filepath` in `self.selected_files` (`set`).
   - Clicking `Select Duplicates` calls `card.set_checked(card.record != self.best_record)` for every card in that group.
   - Clicking `Clear` unchecks every card in that group.
8. **Deletion (`results_view.py:183-220`):**
   - Shows `QMessageBox.question` with count and MB total (default button `No`). Ignores `app_settings` (`delete_to_recycle_bin`, `confirm_deletion`).
   - Loops synchronously over `list(self.selected_files)` calling `send2trash.send2trash(os.path.normpath(filepath))`.
   - Discards succeeded paths from `self.selected_files`, collects failures, shows `QMessageBox.information("Done", msg)`, updates footer only. Does NOT update cards, groups, stats bar, or `cache.db`.

### 3.3 CLI Flow (`cli.py:12-61`)
1. Parses `directory`, `--threshold` (default `85.0`, no range check), `--exact-only`.
2. Checks `os.path.isdir(args.directory)`.
3. Creates `Scanner()` (uses `cache.db` relative to cwd).
4. Calls `scan_directories([args.directory], progress_callback=scan_progress)` (always `recursive=True`).
5. Calls `analyze_similarity(records, exact_only=args.exact_only, sim_threshold=args.threshold)` (no progress callback).
6. Prints group counts and `Potential space saved`, using `best = max(g, key=lambda x: x.get('file_size', 0))` (diverges from GUI ranking). Never lists file paths or deletes anything.

---

## 4. Exact Code for Core Algorithms

### 4.1 Hashing (`visual-dupe/core/hash_engine.py:8-43`)
```python
def get_file_hash(filepath: str, block_size: int = 65536) -> str:
    """Calculates SHA-256 hash for exact duplicate detection."""
    import hashlib
    sha256 = hashlib.sha256()
    try:
        with open(filepath, 'rb') as f:
            for block in iter(lambda: f.read(block_size), b''):
                sha256.update(block)
        return sha256.hexdigest()
    except Exception as e:
        logger.error(f"Failed to calculate SHA-256 for {filepath}: {e}")
        return ""


def get_perceptual_hashes(image: Image.Image) -> tuple:
    """
    Calculates pHash, dHash, and aHash for visual similarity.
    Returns (phash_str, dhash_str, ahash_str).
    All hashes are 8x8 (64-bit) by default.
    """
    try:
        if image is None:
            return "", "", ""

        # Ensure RGB for consistent hashing
        if image.mode != "RGB":
            image = image.convert("RGB")

        phash = imagehash.phash(image, hash_size=8)    # frequency-domain structural
        dhash = imagehash.dhash(image, hash_size=8)    # gradient/difference
        ahash = imagehash.average_hash(image, hash_size=8)  # average color

        return str(phash), str(dhash), str(ahash)
    except Exception as e:
        logger.error(f"Failed to calculate perceptual hashes: {e}")
        return "", "", ""
```

### 4.2 Similarity Scoring (`visual-dupe/core/similarity.py:3-49`)
```python
def calculate_similarity(hash1_str: str, hash2_str: str) -> float:
    """
    Calculates similarity percentage between two hash strings.
    Max Hamming distance is 64 (for 8x8 hash).
    Returns 0.0 if either hash is empty or invalid.
    """
    try:
        if not hash1_str or not hash2_str:
            return 0.0

        h1 = imagehash.hex_to_hash(hash1_str)
        h2 = imagehash.hex_to_hash(hash2_str)

        # Hamming distance
        distance = h1 - h2

        # Max distance for 8x8 hash is 64
        max_distance = len(h1.hash) * len(h1.hash[0])
        if max_distance == 0:
            return 0.0

        similarity = 1.0 - (distance / max_distance)
        return max(0.0, min(100.0, similarity * 100.0))
    except Exception:
        return 0.0


def calculate_combined_similarity(phash1: str, phash2: str, dhash1: str, dhash2: str,
                                   ahash1: str = "", ahash2: str = "") -> float:
    """
    Calculates a combined similarity score using pHash, dHash, and optionally aHash.

    pHash: perceptual hash — robust against resizing, slight compression, format changes.
    dHash: difference hash — gradient-based, catches structural layout changes.
    aHash: average hash — color/brightness average. Used as a tie-breaker.

    Weight: pHash (0.55) + dHash (0.35) + aHash (0.10)
    """
    p_sim = calculate_similarity(phash1, phash2)
    d_sim = calculate_similarity(dhash1, dhash2)

    if ahash1 and ahash2:
        a_sim = calculate_similarity(ahash1, ahash2)
        return (p_sim * 0.55) + (d_sim * 0.35) + (a_sim * 0.10)
    else:
        # Without aHash, weight pHash heavier
        return (p_sim * 0.60) + (d_sim * 0.40)
```

### 4.3 Thresholds & Settings (`visual-dupe/config/settings.py:4-14`, `visual-dupe/ui/main_window.py:85-86`, `visual-dupe/cli.py:15`)
```python
# config/settings.py:4-14
SETTINGS_FILE = "config.json"

DEFAULT_SETTINGS = {
    "theme": "dark",
    "exact_threshold": 100.0,
    "near_duplicate_threshold": 95.0,
    "similar_threshold": 85.0,
    "include_subfolders": True,
    "delete_to_recycle_bin": True,
    "confirm_deletion": True
}
```
```python
# ui/main_window.py:85-86
threshold = float(app_settings.get("similar_threshold", 85.0))
recursive = bool(app_settings.get("include_subfolders", True))
```
```python
# cli.py:15
parser.add_argument("--threshold", type=float, default=85.0, help="Similarity threshold (0-100)")
```
`theme`, `exact_threshold`, `near_duplicate_threshold`, `delete_to_recycle_bin`, and `confirm_deletion` are never read anywhere in the codebase (`proven by running` via `Select-String`).

### 4.4 Grouping & Exact/Visual Separation (`visual-dupe/core/grouping.py:1-71`, `visual-dupe/core/scanner.py:118-189`)
```python
# core/grouping.py:1-71
class UnionFind:
    def __init__(self):
        self.parent = {}
        self.rank = {}

    def add(self, item):
        if item not in self.parent:
            self.parent[item] = item
            self.rank[item] = 0

    def find(self, item):
        if self.parent[item] != item:
            self.parent[item] = self.find(self.parent[item])
        return self.parent[item]

    def union(self, item1, item2):
        root1 = self.find(item1)
        root2 = self.find(item2)

        if root1 != root2:
            if self.rank[root1] > self.rank[root2]:
                self.parent[root2] = root1
            elif self.rank[root1] < self.rank[root2]:
                self.parent[root1] = root2
            else:
                self.parent[root2] = root1
                self.rank[root1] += 1

    def get_groups(self):
        groups = {}
        for item in self.parent:
            root = self.find(item)
            if root not in groups:
                groups[root] = []
            groups[root].append(item)
        return list(groups.values())

def group_exact_duplicates(image_records: list[dict]) -> list[list[dict]]:
    """Groups images by exact SHA-256 hash."""
    hash_map = {}
    for record in image_records:
        h = record.get('sha256')
        if not h:
            continue
        if h not in hash_map:
            hash_map[h] = []
        hash_map[h].append(record)
        
    return [group for group in hash_map.values() if len(group) > 1]

def group_similar_images(image_records: list[dict], similarity_matrix: list[tuple[str, str, float]], threshold: float) -> list[list[dict]]:
    """Groups images using Union-Find based on similarity threshold."""
    uf = UnionFind()
    record_map = {r['filepath']: r for r in image_records}
    
    # Initialize all items in UF
    for r in image_records:
        uf.add(r['filepath'])
        
    for p1, p2, sim in similarity_matrix:
        if sim >= threshold:
            uf.union(p1, p2)
            
    groups = uf.get_groups()
    
    result = []
    for group_paths in groups:
        if len(group_paths) > 1:
            result.append([record_map[p] for p in group_paths])
            
    return result
```
```python
# core/scanner.py:139-189
        for i in range(n):
            if self.cancel_flag:
                break

            r1 = valid_records[i]
            for j in range(i + 1, n):
                if self.cancel_flag:
                    break

                r2 = valid_records[j]

                # Skip if both are in the same exact group (already handled)
                if (r1.get('sha256') and r2.get('sha256') and
                        r1['sha256'] == r2['sha256'] and
                        r1['sha256'] in exact_group_shas):
                    # Still add to matrix for completeness but at 100%
                    similarity_matrix.append((r1['filepath'], r2['filepath'], 100.0))
                    comparisons_done += 1
                    continue

                sim = calculate_combined_similarity(
                    r1['phash'], r2['phash'],
                    r1['dhash'], r2['dhash'],
                    r1.get('ahash', ''), r2.get('ahash', '')
                )

                if sim >= sim_threshold:
                    similarity_matrix.append((r1['filepath'], r2['filepath'], sim))

                comparisons_done += 1

                if comparisons_done % 5000 == 0 and progress_callback:
                    progress_callback(comparisons_done, total_comparisons, "Comparing images...")

        # 3. Group all images by visual similarity
        all_similar_groups = group_similar_images(valid_records, similarity_matrix, sim_threshold)

        # 4. Separate: groups where ALL members have same SHA-256 → already in exact_groups
        #              groups with mixed or different SHA-256 → visual_groups
        visual_groups = []
        for g in all_similar_groups:
            # Check if this group's members are entirely covered by a single exact group SHA
            shas_in_group = set(r.get('sha256', '') for r in g if r.get('sha256'))
            if len(shas_in_group) == 1 and shas_in_group.issubset(exact_group_shas):
                # This group is entirely an exact duplicate group — skip, already in exact_groups
                continue
            else:
                visual_groups.append(g)

        return exact_groups, visual_groups, similarity_matrix
```

### 4.5 Ranking (`visual-dupe/core/ranking.py:1-57`)
```python
def calculate_quality_score(record: dict) -> float:
    """
    Calculates a quality score for an image to determine which one is "best" to keep.
    Factors:
    - Resolution (width * height)
    - File size (often less compression means better quality, but up to a point)
    - Format preference
    """
    score = 0.0
    
    width = record.get('width', 0)
    height = record.get('height', 0)
    file_size = record.get('file_size', 0)
    fmt = record.get('format', '').upper()
    
    # 1. Resolution score (max ~50 points for 4K)
    pixels = width * height
    target_pixels = 3840 * 2160 # 4K
    res_score = min(50.0, (pixels / target_pixels) * 50.0) if target_pixels else 0
    score += res_score
    
    # 2. Format preference (max ~20 points)
    format_scores = {
        'TIFF': 20,
        'PNG': 18,
        'HEIC': 16,
        'JPEG': 15,
        'JPG': 15,
        'WEBP': 14,
        'BMP': 10
    }
    score += format_scores.get(fmt, 5)
    
    # 3. File size score (max ~30 points)
    # We prefer larger file size assuming less compression, up to a reasonable cap (e.g. 10MB)
    target_size = 10 * 1024 * 1024
    size_score = min(30.0, (file_size / target_size) * 30.0) if target_size else 0
    score += size_score
    
    return min(100.0, score)

def rank_group(group: list[dict]) -> tuple[dict, list[dict]]:
    """
    Takes a group of duplicate/similar images and returns (recommended_keep, others).
    """
    if not group:
        return None, []
        
    scored = [(record, calculate_quality_score(record)) for record in group]
    
    # Sort descending by score
    scored.sort(key=lambda x: x[1], reverse=True)
    
    best_record = scored[0][0]
    others = [item[0] for item in scored[1:]]
    
    return best_record, others
```

### 4.6 Caching (`visual-dupe/database/database.py:41-87`, `visual-dupe/core/scanner.py:56-95`)
```python
# database/database.py:41-87
    def get_cached_info(self, filepath: str, file_size: int, modified_time: float) -> Optional[Dict[str, Any]]:
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT sha256, phash, dhash, ahash, width, height, format
                    FROM images
                    WHERE filepath = ? AND file_size = ? AND modified_time = ?
                ''', (filepath, file_size, modified_time))
                row = cursor.fetchone()
                if row:
                    return {
                        'sha256': row[0],
                        'phash': row[1],
                        'dhash': row[2],
                        'ahash': row[3] or "",
                        'width': row[4],
                        'height': row[5],
                        'format': row[6]
                    }
        except sqlite3.Error as e:
            logger.error(f"Database read error: {e}")
        return None

    def update_cached_info(self, filepath: str, file_size: int, modified_time: float,
                           sha256: str, phash: str, dhash: str, ahash: str,
                           width: int, height: int, img_format: str):
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO images
                    (filepath, file_size, modified_time, sha256, phash, dhash, ahash, width, height, format)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (filepath, file_size, modified_time, sha256, phash, dhash, ahash, width, height, img_format))
                conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Database write error: {e}")

    def clear_cache(self):
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM images')
                conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Database clear error: {e}")
```
```python
# core/scanner.py:56-95 (cache hit/miss and unconditional write)
            # Check cache first
            cached = self.db.get_cached_info(path, size, mod_time)

            if cached:
                record = {
                    'filepath': path,
                    'file_size': size,
                    'modified_time': mod_time,
                    **cached
                }
            else:
                # Must calculate fresh
                sha256 = get_file_hash(path)
                meta = extract_metadata(path)

                # Perceptual hashes require loading the image
                img = load_image_safe(path)
                if img:
                    phash, dhash, ahash = get_perceptual_hashes(img)
                else:
                    phash, dhash, ahash = "", "", ""

                record = {
                    'filepath': path,
                    'file_size': size,
                    'modified_time': mod_time,
                    'sha256': sha256,
                    'phash': phash,
                    'dhash': dhash,
                    'ahash': ahash,
                    'width': meta['width'],
                    'height': meta['height'],
                    'format': meta['format']
                }

                # Cache for next scan
                self.db.update_cached_info(
                    path, size, mod_time, sha256, phash, dhash, ahash,
                    meta['width'], meta['height'], meta['format']
                )
```

### 4.7 Auto-Selection (`visual-dupe/ui/widgets/group_widget.py:109-125`)
```python
        for record in self.records:
            is_recommended = (record == self.best_record)
            card = ImageCard(record, is_recommended)
            card.selection_changed.connect(self.selection_changed.emit)
            self.cards.append(card)
            cards_row.addWidget(card)

        scroll.setWidget(cards_container)
        outer.addWidget(scroll)

    def _select_all_except_best(self):
        for card in self.cards:
            card.set_checked(card.record != self.best_record)

    def _clear_selection(self):
        for card in self.cards:
            card.set_checked(False)
```

### 4.8 Deletion (`visual-dupe/ui/results_view.py:183-220`)
```python
    def _delete_selected(self):
        if not self.selected_files:
            return

        count = len(self.selected_files)
        total_bytes = sum(
            self._record_map.get(f, {}).get('file_size', 0) for f in self.selected_files
        )

        reply = QMessageBox.question(
            self, "Confirm Deletion",
            f"You are about to move {count} image{'s' if count > 1 else ''} "
            f"({total_bytes / (1024*1024):.1f} MB) to the Recycle Bin.\n\n"
            "This action is reversible — files can be restored from the Recycle Bin.\n\n"
            "Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        success, failed, failed_paths = 0, 0, []
        for filepath in list(self.selected_files):
            try:
                send2trash.send2trash(os.path.normpath(filepath))
                success += 1
                self.selected_files.discard(filepath)
            except Exception as e:
                failed += 1
                failed_paths.append(f"{os.path.basename(filepath)}: {e}")

        msg = f"Moved {success} file{'s' if success != 1 else ''} to Recycle Bin."
        if failed:
            msg += f"\n\nFailed ({failed}):\n" + "\n".join(failed_paths)

        QMessageBox.information(self, "Done", msg)
        self._update_footer()
```

---

## 5. Complete Bug, Weakness, Crash, Threading, and Data-Loss Catalog

Severity scale: **Critical** (data loss, crash, UB, completely broken runtime), **High** (major incorrect results, broken feature, severe perf), **Medium** (moderate bug, UI/UX breakage, edge-case failure), **Low** (hygiene, minor inconsistency, dead code).

### 5.1 Critical Severity

#### C1. Broken `venv\` Python 3.10 runtime & no working runtime has required packages
- **Location:** `venv/pyvenv.cfg:1-3`, `visual-dupe/build.bat:3`
- **Snippet:** `home = C:\Users\chara\AppData\Local\Programs\Python\Python310`
- **How to trigger:** Run `.\venv\Scripts\python.exe --version`, `build.bat`, or try running `app.py`/`cli.py` with Python 3.11/3.12/3.15.
- **Effect:** App, CLI, PyInstaller build, and tests cannot run at all.
- **Evidence:** **`proven by running`** (exit code 103 on venv python; `ModuleNotFoundError` for `PySide6`, `imagehash`, `pytest` on Python 3.15).
- **Suggested fix:** Delete broken `venv\`, recreate outside OneDrive (or add `.gitignore` and use `uv venv`), pick a Python version with PySide6 wheel support (e.g., 3.11 or 3.12), install cleaned `requirements.txt`.

#### C2. `QPixmap` constructed on background `QThread` (Qt undefined behavior / crash risk)
- **Location:** `visual-dupe/workers/thumbnail_worker.py:23-26`
- **Snippet:**
  ```python
  qimg = QImage.fromData(byte_io.getvalue())
  if not qimg.isNull():
      pixmap = QPixmap.fromImage(qimg)
      self.thumbnail_ready.emit(self.filepath, pixmap)
  ```
- **How to trigger:** Display scan results so `ImageCard.load_thumbnail()` starts `ThumbnailWorker`.
- **Effect:** `QPixmap` is a GUI-thread-only type in Qt. Constructing it in `QThread.run()` is undefined behavior and can crash, abort, or corrupt thumbnails.
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Emit `QImage` via `Signal(str, QImage)` from the worker, and call `QPixmap.fromImage(qimg)` inside `ImageCard._set_thumbnail()` on the GUI thread.

#### C3. Overlapping folders / slash mismatch causes a single file to appear as an "exact duplicate" of itself (data-loss risk)
- **Location:** `visual-dupe/ui/home_view.py:16, 177-180, 184-193`, `visual-dupe/core/scanner.py:24-39`, `visual-dupe/core/grouping.py:38-49`
- **Snippet:**
  ```python
  # scanner.py:24-39
  image_paths = []
  for d in directories:
      ...
      if recursive:
          for root, _, files in os.walk(d):
              for f in files:
                  ...
                  image_paths.append(os.path.join(root, f))
  ```
  ```python
  # grouping.py:38-49
  def group_exact_duplicates(image_records: list[dict]) -> list[list[dict]]:
      hash_map = {}
      for record in image_records:
          h = record.get('sha256')
          if not h: continue
          ...
      return [group for group in hash_map.values() if len(group) > 1]
  ```
- **How to trigger:** Add both `C:\Photos` and `C:\Photos\2024` (or `C:/Photos` and `C:\Photos` via dialog + drag/drop/API). The same file enters `image_paths` twice and `group_exact_duplicates` groups it with itself. Even worse, because `self.selected_files` holds the path string, deleting that "duplicate" deletes the **only copy on disk** (sent to Recycle Bin).
- **Effect:** Fake exact duplicate groups, doubled recoverable space math, and accidental deletion of a unique photo (especially with slash mismatch `C:/dir/only_copy.jpg` vs `C:\dir\only_copy.jpg`, where `GroupWidget` doesn't even treat them as equal dicts so `"Select Duplicates"` literally checks the unique file for deletion!).
- **Evidence:** **`proven by running`** (Test B: `Same filepath twice in exact_groups -> [['C:\\dir\\only_copy.jpg', 'C:\\dir\\only_copy.jpg']]`; `Slash mismatch same file in exact_groups -> [['C:/dir/only_copy.jpg', 'C:\\dir\\only_copy.jpg']]`).
- **Suggested fix:** Normalize with `os.path.normcase(os.path.realpath(path))` when adding directories, deduplicate `image_paths` by canonical key (and inode/file-index if desired), and deduplicate by canonical path in `group_exact_duplicates`.

#### C4. No guard against deleting every copy in a group
- **Location:** `visual-dupe/ui/results_view.py:183-214`
- **Snippet:**
  ```python
  for filepath in list(self.selected_files):
      send2trash.send2trash(os.path.normpath(filepath))
  ```
- **How to trigger:** Check every card in a duplicate group (including `"✓ Keep This"`) and click `Move Selected to Recycle Bin` → `Yes`. Also possible after deleting the kept file in a previous batch or across overlapping exact/visual groups.
- **Effect:** Every copy of that photo is moved to Recycle Bin with only a generic confirmation dialog (no warning that 0 copies remain).
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Before deletion, check each group for `len(group_unique_paths - selected_files) == 0` and display a prominent warning (or block unless user explicitly confirms keeping zero copies).

#### C5. Unbounded thread spawning & missing thread shutdown (crash / hang risk)
- **Location:** `visual-dupe/ui/widgets/image_card.py:82-85`, `visual-dupe/ui/main_window.py:84-92, 127-131`, `visual-dupe/workers/thumbnail_worker.py:6-28`
- **Snippet:**
  ```python
  def load_thumbnail(self):
      self._thumbnail_worker = ThumbnailWorker(self.filepath, size=(160, 130))
      self._thumbnail_worker.thumbnail_ready.connect(self._set_thumbnail)
      self._thumbnail_worker.start()
  ```
- **How to trigger:** (a) Scan a folder with hundreds/thousands of duplicates (spawns 1 OS `QThread` per card simultaneously). (b) Click `← New Scan` or close the window while thumbnails or `ScanWorker` are still running. (c) Click Scan while a previous `ScanWorker` is still exiting.
- **Effect:** Massive thread contention/memory spike on large results; `QThread: Destroyed while thread is still running` crash/abort when destroying `ImageCard`/`ResultsView`/`MainWindow` during active worker execution.
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Replace per-card `QThread` with `QThreadPool` + `QRunnable` (capped concurrency, lazy loading for visible cards), add a cancellation flag, override `MainWindow.closeEvent` to cancel and `wait()` on active threads, and guard `_start_scan` if a worker is still running.

### 5.2 High Severity

#### H1. Single-linkage Union-Find chain matching merges unrelated photos into one group
- **Location:** `visual-dupe/core/grouping.py:51-71`
- **Snippet:**
  ```python
  for p1, p2, sim in similarity_matrix:
      if sim >= threshold:
          uf.union(p1, p2)
  ```
- **How to trigger:** Have A↔B ≥ 85%, B↔C ≥ 85%, and A↔C < 85% (e.g., gradual drift across burst shots or crops/lighting changes).
- **Effect:** All three (or hundreds across a long chain) collapse into one cluster. Clicking `Select Duplicates` checks **every photo except 1** for deletion, risking loss of distinct photos.
- **Evidence:** **`proven by running`** (Test B: `Chain A-B(90), B-C(90), A-C missing -> groups: [['A.jpg', 'B.jpg', 'C.jpg']]`).
- **Suggested fix:** Use complete-linkage clustering, medoid/seed-based clustering (require minimum similarity to cluster centroid/anchor), or show pairwise/min-similarity warnings inside the group UI and disable auto-select on low-cohesion clusters.

#### H2. Exact/visual group overlap contradicts docstring, double-counts space, and desyncs UI checkboxes
- **Location:** `visual-dupe/core/scanner.py:112, 152-158, 177-187`
- **Snippet:**
  ```python
  # Line 112 docstring: "NOTE: these do NOT overlap with exact_groups to keep UI clean."
  shas_in_group = set(r.get('sha256', '') for r in g if r.get('sha256'))
  if len(shas_in_group) == 1 and shas_in_group.issubset(exact_group_shas):
      continue
  else:
      visual_groups.append(g)
  ```
- **How to trigger:** Have exact copies `A` and `B` (`sha1`) plus a visually similar file `C` (`sha2`, e.g., resized copy of `A`). `shas_in_group` is `{sha1, sha2}` (`len == 2`), so `[A, B, C]` is added to `visual_groups` while `[A, B]` is already in `exact_groups`.
- **Effect:** `A` and `B` appear in **both** sections with independent unsynchronized checkboxes; `A` can be `"✓ Keep This"` in Exact and selected for deletion in Visual; checking in one and clearing in the other silently removes `A` from `selected_files` while the first checkbox stays visibly checked; recoverable MB is double-counted in both GUI (`results_view.py:153-157`) and CLI (`cli.py:56-59`).
- **Evidence:** **`found by reading`** (cannot import `scanner.py` without `imagehash`).
- **Suggested fix:** Either exclude exact-duplicate secondary members (keep only the single best representative of each exact group during visual comparison, and present exact duplicates nested under it), or synchronize selection state across cards by canonical filepath and deduplicate recoverable-space calculations.

#### H3. Permanent caching of failed decodes, corrupt files, and missing-decoder HEICs
- **Location:** `visual-dupe/core/scanner.py:52-95`, `visual-dupe/database/database.py:65-78`
- **Snippet:**
  ```python
  if img:
      phash, dhash, ahash = get_perceptual_hashes(img)
  else:
      phash, dhash, ahash = "", "", ""
  ...
  self.db.update_cached_info(
      path, size, mod_time, sha256, phash, dhash, ahash,
      meta['width'], meta['height'], meta['format']
  )
  ```
- **How to trigger:** Scan a real `.heic` (without `pillow-heif`), a temporarily locked file, a failed OneDrive read, or a file where `get_file_stats` failed (`{size: 0, modified: 0.0}`).
- **Effect:** Empty hashes and `0×0 UNKNOWN` are cached forever. Even after installing `pillow-heif` or fixing a transient permission error, future scans return the cached empty entry unless `cache.db` is manually deleted (since `clear_cache()` is never exposed in the UI).
- **Evidence:** **`proven by running`** (Test D: `failed-decode cached hit (even after pillow-heif installed later!)` returned the empty hashes and `UNKNOWN` format).
- **Suggested fix:** Do not cache records where `sha256 == ""` or `(phash == "" and dhash == "")` (or store a `decode_error`/`algo_version` column with retry logic), and check `get_file_stats` errors before caching.

#### H4. EXIF orientations `2`, `4`, `5`, `7` are not handled (mirroring & transpose bugs)
- **Location:** `visual-dupe/core/image_loader.py:14-31`
- **Snippet:**
  ```python
  if exif[orientation] == 3:
      img = img.rotate(180, expand=True)
  elif exif[orientation] == 6:
      img = img.rotate(270, expand=True)
  elif exif[orientation] == 8:
      img = img.rotate(90, expand=True)
  ```
- **How to trigger:** Scan a JPEG with EXIF Orientation `2` (horizontal flip), `4` (vertical flip), `5` (transpose), or `7` (transverse).
- **Effect:** Loaded pixels are flipped/transposed incorrectly relative to viewers and `ImageOps.exif_transpose`, causing perceptual hashes and thumbnails to be wrong and visually identical copies (e.g., stripped-EXIF vs EXIF-tagged) to fail to match.
- **Evidence:** **`proven by running`** (asymmetric test image vs `ImageOps.exif_transpose`: `orient=2 mean_diff=74.34`, `orient=4 mean_diff=74.31`, `orient=5 SIZE MISMATCH ref=(60, 100) got=(100, 60)`, `orient=7 SIZE MISMATCH ref=(60, 100) got=(100, 60)`).
- **Suggested fix:** Replace lines 14-31 with `img = ImageOps.exif_transpose(img)`.

#### H5. Real HEIC/HEIF files silently fail to decode (`.heic` listed as supported, `.heif` missing)
- **Location:** `visual-dupe/core/scanner.py:11`, `visual-dupe/core/ranking.py:26`, `visual-dupe/requirements.txt:1-6`
- **Snippet:**
  ```python
  SUPPORTED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tiff', '.tif', '.heic'}
  ```
- **How to trigger:** Scan genuine HEIF/HEIC photos (ISO BMFF `ftypheic` container).
- **Effect:** `load_image_safe` catches `UnidentifiedImageError` and returns `None`; `extract_metadata` returns `0×0 UNKNOWN`; empty hashes are cached permanently (see H3); visual deduplication ignores all real HEIC photos (only exact SHA-256 matching works). Note: the 43 `.heic` rows currently in `cache.db` are **JPEG-encoded** bytes with `.heic` extension, which is why Pillow opened them!
- **Evidence:** **`proven by running`** (`Pillow 13.0.0`, `heif supported: False`, `pillow_heif: False`; synthetic `realish.heic` with `ftypheic` returned `load=None, meta={'width': 0, 'height': 0, 'format': 'UNKNOWN'}`; `fake.heic` with JPEG bytes returned `load=True, meta={'format': 'JPEG'}`).
- **Suggested fix:** Add `pillow-heif` to `requirements.txt`, call `pillow_heif.register_heif_opener()` at startup, and add `.heif` to `SUPPORTED_EXTENSIONS` (or remove `.heic` from claimed support).

#### H6. Quadratic $O(N^2)$ similarity comparison with repeated hex decoding in inner loop
- **Location:** `visual-dupe/core/scanner.py:140-172`, `visual-dupe/core/similarity.py:13-14`
- **Snippet:**
  ```python
  for i in range(n):
      for j in range(i + 1, n):
          sim = calculate_combined_similarity(...)
  ```
- **How to trigger:** Scan a large library (e.g., 10,000+ images).
- **Effect:** Pair count is $N(N-1)/2$. Every pair calls `imagehash.hex_to_hash()` **6 times** (3 hashes × 2 images):
  - 1,000 images → 499,500 pairs (~3.0M `hex_to_hash` calls)
  - 10,000 images → 49,995,000 pairs (~300M `hex_to_hash` calls)
  - 50,000 images → 1,249,975,000 pairs (~7.5B `hex_to_hash` calls)
  Plus `similarity_matrix` can grow $O(N^2)$ in RAM when many images match (e.g., bursts/solid images).
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Pre-decode hex hashes to 64-bit Python `int`s or NumPy `uint64` arrays once; compute Hamming distance via `(a ^ b).bit_count()` or vectorized NumPy/BK-tree/multi-index hashing (LSH / pigeonhole band splitting on 64-bit hashes). Do not store full `similarity_matrix` in RAM unless needed.

#### H7. OneDrive online-only (Files On-Demand) files silently trigger full cloud downloads or fail
- **Location:** `visual-dupe/core/image_loader.py:58-68`, `visual-dupe/core/hash_engine.py:13`, `visual-dupe/core/scanner.py:52-75`
- **Snippet:** `stat = os.stat(filepath)` (never checks `stat.st_file_attributes`).
- **How to trigger:** Scan a OneDrive folder containing cloud-only placeholder images (`FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000`, `FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000`, `FILE_ATTRIBUTE_OFFLINE = 0x00001000`).
- **Effect:** `get_file_hash` (`open(..., 'rb')`) and `Image.open` hydrate (download) every online-only photo from the cloud, consuming bandwidth/disk, stalling scans, or failing offline (and permanently caching empty hashes per H3).
- **Evidence:** **`found by reading`** (did not test live OneDrive placeholders).
- **Suggested fix:** On Windows, inspect `os.stat(path).st_file_attributes` for offline/recall flags and provide a user option to skip cloud-only files or warn before downloading them.

#### H8. Hardcoded broken `sys.path` in both E2E test files
- **Location:** `visual-dupe/tests/test_e2e_headless.py:11`, `visual-dupe/tests/test_gui_e2e.py:11`
- **Snippet:** `sys.path.insert(0, 'c:/PHOTO DUPLICATOR FINDER/visual-dupe')`
- **How to trigger:** Run `python tests/test_e2e_headless.py` (even from inside `visual-dupe\`).
- **Effect:** `ModuleNotFoundError: No module named 'core'` because the project lives under `OneDrive\Documents\`, not `C:\PHOTO DUPLICATOR FINDER\`.
- **Evidence:** **`proven by running`** (Cmd 2 in Section 7).
- **Suggested fix:** Replace with `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`.

#### H9. `test_gui_e2e.py` pollutes the production `visual-dupe/cache.db`
- **Location:** `visual-dupe/tests/test_gui_e2e.py:45`, `visual-dupe/workers/scan_worker.py:27`, `visual-dupe/core/scanner.py:15`
- **Snippet:** `win._start_scan([test_dir])` → `ScanWorker` → `Scanner()` (default `db_path="cache.db"`).
- **How to trigger:** Run `tests/test_gui_e2e.py` from `visual-dupe\`.
- **Effect:** Synthetic temp test records are permanently inserted into the real `visual-dupe/cache.db`.
- **Evidence:** **`proven by running`** (`cache.db` currently contains 19 rows pointing to `C:\Users\chara\AppData\Local\Temp\visual_dupe_gui_test`, which no longer exists on disk).
- **Suggested fix:** Inject a `db_path` parameter into `MainWindow` / `ScanWorker` and pass a temporary DB path in tests.

#### H10. Post-deletion UI & cache are never updated (stale cards, stale stats, re-selectable deleted files)
- **Location:** `visual-dupe/ui/results_view.py:205-220`
- **Snippet:** After `send2trash`, only `self.selected_files.discard(filepath)` and `self._update_footer()` run.
- **How to trigger:** Delete any file(s) from `ResultsView`.
- **Effect:** Deleted files remain displayed as active cards, `lbl_stats` still shows old counts and recoverable MB, `Select Duplicates` re-selects deleted files, next delete attempt fails with FileNotFound, and `cache.db` still retains deleted rows.
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Remove/disable deleted cards, remove deleted paths from `exact_groups`/`visual_groups`/`records`/`_record_map`, collapse groups with ≤1 remaining member, recompute `lbl_stats`, and delete removed paths from `cache.db`.

#### H11. SQLite connections are never closed + per-image commit churn + no WAL/timeout
- **Location:** `visual-dupe/database/database.py:16, 43, 69, 82`
- **Snippet:** `with sqlite3.connect(self.db_path) as conn:`
- **How to trigger:** Scan thousands of files (one connection + commit per read and per write).
- **Effect:** Python's `sqlite3.Connection.__exit__` commits or rolls back — **it does not close the connection**! This leaks open handles until GC, causes severe synchronous disk I/O overhead on large libraries, and risks `database is locked` errors if OneDrive syncs `cache.db` or two scans run concurrently.
- **Evidence:** **`proven by running`** (Test D confirmed `with sqlite3.connect(...)` leaves the connection open after exiting the block).
- **Suggested fix:** Use a single persistent connection per scan (or `contextlib.closing`), enable `PRAGMA journal_mode=WAL;`, set `timeout=30`, and batch inserts inside a transaction (commit every N rows or at end of scan).

#### H12. `load_image_safe` never closes PIL `Image.open` file handle (Windows file-lock risk)
- **Location:** `visual-dupe/core/image_loader.py:11-40`
- **Snippet:** `img = Image.open(filepath)` (no `with` block; `rotate()`/`convert()` create new objects leaving original file handle open until GC).
- **How to trigger:** Scan or generate thumbnails for files, then immediately delete them via `send2trash` on Windows.
- **Effect:** Open file handles can cause Windows sharing violations or prevent deletion until garbage collection.
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Use `with Image.open(filepath) as raw:` and copy/transpose inside the `with` block so the file descriptor closes immediately.

### 5.3 Medium Severity

#### M1. Quality ranking rewards bloated uncompressed BMP over smaller lossless 4K PNG, caps at 4K/10MB, and crashes on `format=None`
- **Location:** `visual-dupe/core/ranking.py:14, 18, 36`
- **Snippet:**
  ```python
  fmt = record.get('format', '').upper()
  target_pixels = 3840 * 2160 # 4K
  target_size = 10 * 1024 * 1024
  ```
- **How to trigger:** (a) Compare a 25 MB 4K BMP vs a 2 MB 4K PNG. (b) Compare a 12 MP vs 48 MP photo (both cap at 50 pts). (c) Pass `{"format": None}`.
- **Effect:** 4K BMP (25 MB) scores **90.00**, beating 4K PNG (5 MB: **82.31**) and 4K PNG (2 MB: **73.72**). `format=None` crashes with `AttributeError`. Exact-duplicate ties keep whichever copy `os.walk` visited first (arbitrary, ignoring filename/folder/EXIF date). Also `format_scores` has `'JPG': 15` (Pillow uses `'JPEG'`), ranks lossy `'HEIC': 16` above `'JPEG': 15`, and `'BMP': 10` below `'WEBP': 14`.
- **Evidence:** **`proven by running`** (Test C).
- **Suggested fix:** Guard `(record.get('format') or '').upper()`; use bits-per-pixel or format-aware scoring instead of raw file size; remove/raise 4K and 10 MB caps; add deterministic tie-breakers (EXIF creation date, folder preference, shortest/cleanest filename without `"copy"`/`"(1)"`).

#### M2. Scan cancellation race conditions, reset bug, and invisible status text
- **Location:** `visual-dupe/workers/scan_worker.py:28, 31-34, 52-55`, `visual-dupe/core/scanner.py:115, 171`, `visual-dupe/ui/main_window.py:94-104`, `visual-dupe/ui/home_view.py:230-234`
- **Snippet:**
  ```python
  # scan_worker.py:28
  self.is_cancelled = False
  # scanner.py:115
  self.cancel_flag = False
  # main_window.py:100-104
  self._home.reset_ui()
  if self._worker and self._worker.is_cancelled:
      self._home.lbl_progress.setText("Scan cancelled.")
      return
  ```
- **How to trigger:** (a) Call `cancel()` right after `start()` before `run()` executes line 28 (resets `is_cancelled` to `False`). (b) Cancel during Phase 2 with `< 5000` remaining comparisons (callback `sim_cb` only fires every 5000 pairs on `scanner.py:171`, so Phase 2 finishes all work before stopping). (c) Cancel any scan — `reset_ui()` hides `_progress_frame`, so `"Scan cancelled."` is written to a hidden label and never seen. (d) `scan_directories` returns partial `processed_records` on cancel (`scanner.py:49-50, 102`), though `ScanWorker` discards them.
- **Effect:** Unresponsive/delayed cancellation, race condition, invisible cancellation feedback, `btn_cancel` remains clickable while cancelling.
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Use a `threading.Event` created in `__init__` (never reset inside `run()` or `analyze_similarity()`), check it more frequently (e.g., per outer loop iteration `i`), disable `btn_cancel` once clicked, and keep cancellation status visible outside `_progress_frame`.

#### M3. Cache key lacks path normalization & uses exact float `modified_time` equality & no schema/algorithm versioning
- **Location:** `visual-dupe/database/database.py:48`
- **Snippet:** `WHERE filepath = ? AND file_size = ? AND modified_time = ?`
- **How to trigger:** Scan the same Windows folder with `C:/dir` vs `C:\dir` vs `c:/DIR`, or after a 0.0001s filesystem timestamp rounding (e.g., OneDrive/FAT/NTFS drift).
- **Effect:** Cache misses cause redundant re-hashing and duplicate rows for the same file. Existing `cache.db` already has 228 mixed-slash rows (`C:/phn 2 uswwer - Copy\hd`). Also, if hash/EXIF logic changes, old cached hashes are silently reused forever.
- **Evidence:** **`proven by running`** (Test D: `backslash key hit: False`, `case-diff key hit: False`, `mtime +0.0001s hit: False`; `inspect_db2.py`: `mixed_slash=228`).
- **Suggested fix:** Normalize keys with `os.path.normcase(os.path.realpath(path))`, allow small mtime tolerance (e.g., `abs(m1 - m2) < 1e-3` or integer nanoseconds `st_mtime_ns`), add `algo_version` column, and prune stale rows.

#### M4. `app.py` configures logger & loads `config.json` before `os.chdir(application_path)`
- **Location:** `visual-dupe/app.py:4, 13, 25`, `visual-dupe/config/settings.py:4, 45`
- **How to trigger:** Launch `python visual-dupe/app.py` from workspace root.
- **Effect:** Creates `visual_dupe.log` in caller's cwd (explaining the 0-byte root `visual_dupe.log`) and reads `config.json` from caller's cwd instead of `visual-dupe/`. Also `FileHandler` lacks `encoding="utf-8"`, risking `UnicodeEncodeError` on cp1252 when logging non-ASCII filenames.
- **Evidence:** **`found by reading`** (in Test H under Python 3.15, `from PySide6...` failed on line 3 before line 13 ran).
- **Suggested fix:** Resolve `application_path` first (or use platform app-data dir like `%LOCALAPPDATA%\VisualDupe`), pass explicit paths to `FileHandler(..., encoding="utf-8")`, `Settings`, and `CacheDB`.

#### M5. `ResultsView` UI/UX defects: missing Settings UI, no visual similarity %, synchronous deletion, stuck `"Loading..."`, clipped paths
- **Locations:**
  - `visual-dupe/ui/results_view.py:105` — never passes `similarity` to `GroupWidget` for visual groups (`ScanWorker` discards `similarity_matrix` on `scan_worker.py:58`), so no similarity % badge is ever shown.
  - `visual-dupe/ui/results_view.py:114` — tells users `"try lowering the similarity threshold in Settings."`, but no Settings UI exists.
  - `visual-dupe/ui/results_view.py:183-220` — `send2trash` runs synchronously on the GUI thread (freezes UI for large deletions) and ignores `delete_to_recycle_bin` and `confirm_deletion` from `app_settings`.
  - `visual-dupe/ui/widgets/image_card.py:87-92` — on decode error, `thumbnail_ready` is never emitted so thumbnail label stays `"Loading..."` forever.
  - `visual-dupe/ui/widgets/group_widget.py:97` — fixed `setFixedHeight(290)` with vertical scrollbar off clips wrapped long filepaths on `ImageCard` (`maxWidth=210`).
  - `visual-dupe/ui/widgets/group_widget.py:110, 121` — uses `record == self.best_record` (dict value equality) instead of `is` (identity).
  - `visual-dupe/ui/widgets/image_card.py:75` — files `< 50 KB` display as `0.0 MB`.
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Return per-group similarity stats (min/avg/max) from `analyze_similarity`; add Settings UI (or fix message); run deletion in a worker thread with progress; emit error state on thumbnail failure; use `is` for `best_record` identity; remove fixed 290px height or elide path with tooltip.

#### M6. `image_loader.py` drops alpha channel & `extract_metadata` ignores EXIF orientation
- **Location:** `visual-dupe/core/image_loader.py:34-35, 45-56`
- **How to trigger:** Load transparent RGBA PNGs/WEBPs or EXIF-rotated JPEGs.
- **Effect:** Transparent white `(255,255,255,0)` and transparent black `(0,0,0,0)` stay raw RGB values `(255,255,255)` vs `(0,0,0)` instead of compositing onto a consistent background; `extract_metadata` returns swapped `width`/`height` for EXIF orientations `5–8`.
- **Evidence:** **`proven by running`** (Test E: `orient=6: loaded.size=(50, 100), extract_metadata={'width': 100, 'height': 50}`; `RGBA transparent white -> RGB pixel (0,0)=(255, 255, 255), black -> (0, 0, 0)`).
- **Suggested fix:** Composite RGBA/LA/PA images onto a white (or fixed) RGB background before hashing; apply EXIF orientation in `extract_metadata` when reporting display dimensions.

#### M7. CLI defects: read-only, no path output, inconsistent ranking, no threshold validation, no `--no-recursive`
- **Location:** `visual-dupe/cli.py:15, 28, 34, 44, 58`
- **How to trigger:** Run `cli.py` on any folder.
- **Effect:** Only prints counts and space saved; cannot show which files matched; accepts `--threshold -50` or `999`; ignores `ranking.rank_group` (uses `max(..., file_size)` instead); uses cwd-relative `cache.db`; no `--no-recursive`; no Phase 2 progress callback.
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Add `--threshold` validation `[0, 100]`, `--no-recursive`, `--db-path`, `--json`/`--list` output of groups and keep recommendations using `rank_group`.

#### M8. `config/settings.py` silent error swallowing, no validation, 5 unused keys
- **Location:** `visual-dupe/config/settings.py:6-14, 27-28, 34-35`, `visual-dupe/ui/main_window.py:85`
- **How to trigger:** Write invalid JSON or `{"similar_threshold": "abc"}` into `config.json`.
- **Effect:** Corrupt JSON silently resets to defaults (proven); non-numeric `similar_threshold` crashes `float(...)` in `MainWindow._start_scan`.
- **Evidence:** **`proven by running`** (Test G for silent fallback); **`found by reading`** (crash on non-numeric value in `main_window.py:85`).
- **Suggested fix:** Log errors, validate types/ranges on load, and remove or wire up unused keys (`theme`, `exact_threshold`, `near_duplicate_threshold`, `delete_to_recycle_bin`, `confirm_deletion`).

#### M9. Uncaught `os.listdir` errors in non-recursive scan & silent skips of invalid dirs / unreadable subfolders
- **Location:** `visual-dupe/core/scanner.py:26-27, 29, 35`
- **How to trigger:** Pass a non-recursive folder without read permission, or a nonexistent folder.
- **Effect:** Non-recursive `PermissionError`/`OSError` crashes the scan; recursive `os.walk` silently skips unreadable subfolders without reporting; invalid directory silently skipped.
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Catch `OSError` around `os.listdir` and pass an `onerror` handler to `os.walk` to log/report skipped paths.

#### M10. `similarity.py` inconsistency when only one image has `ahash` & bare except & `hash_size` mismatch
- **Location:** `visual-dupe/core/similarity.py:26-27, 44-49`
- **Snippet:**
  ```python
  if ahash1 and ahash2:
      return (p_sim * 0.55) + (d_sim * 0.35) + (a_sim * 0.10)
  else:
      return (p_sim * 0.60) + (d_sim * 0.40)
  ```
- **Effect:** Mixing cached legacy records (empty `ahash`) with new records shifts scoring weights inconsistently; mismatched hash lengths silently return `0.0` instead of logging.
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Log invalid hash errors, enforce consistent `hash_size` (and rehash legacy rows missing `ahash`).

#### M11. `build.bat` ignores errors & omits hidden imports
- **Location:** `visual-dupe/build.bat:3-5`
- **Effect:** Unconditionally prints `"Build complete."` even if `activate.bat` or `pyinstaller` fails. Does not check `--collect-submodules`/`--hidden-import` for `imagehash`/`scipy`/`pywt`/`PIL`.
- **Evidence:** **`found by reading`**.
- **Suggested fix:** Check `if errorlevel 1 exit /b %errorlevel%` after activation and build, and test the resulting EXE.

#### M12. `test_e2e_headless.py` top-level `stdout.reconfigure` & weak assertions & leaked temp dir
- **Location:** `visual-dupe/tests/test_e2e_headless.py:13, 242-272, 315-340`
- **Effect:** `sys.stdout.reconfigure(encoding='utf-8')` runs on import (even when imported by `test_gui_e2e.py`). Creates 19 synthetic files for 9 test scenarios, but only asserts exact group, no crash on corrupt file, no FP on 4 unrelated images, and unrelated score < 85% (does NOT assert recompression, PNG→JPEG, burst noise, photo B cluster, or WEBP grouping). Leaves `%TEMP%\visual_dupe_test` behind.
- **Evidence:** **`found by reading`** + **`proven by running`** (confirmed creation of 19 files in `%TEMP%\visual_dupe_test`).
- **Suggested fix:** Move `reconfigure` inside `__main__`, convert into proper pytest test functions using `tmp_path`, and assert every test scenario explicitly (including checking zero overlap between `exact_groups` and `visual_groups`).

### 5.4 Low Severity
- **Unused dependency:** `opencv-python>=4.8.0` (`visual-dupe/requirements.txt:3`, 112.39 MB in `venv`). (`proven by running`)
- **Unused imports** (`found by reading`): `core/hash_engine.py:1` (`ExifTags`), `core/image_loader.py:4` (`shutil`), `ui/main_window.py:2` (`Qt`), `ui/home_view.py:3-4` (`QListWidgetItem`, `QSizePolicy`), `ui/results_view.py:3` (`QSizePolicy`), `ui/widgets/group_widget.py:2,8` (`QWidget`, `os`), `ui/widgets/image_card.py:3` (`QImage`), `tests/test_similarity.py:1-2` (`pytest`, `calculate_combined_similarity`), `tests/test_gui_e2e.py:14` (`QTimer`, `Qt`).
- **Unused variables/functions** (`found by reading`): `results_view.py:51-52` (`exact_count`, `visual_count`), `tests/test_e2e_headless.py:31` (`arr`), `database.py:80` (`clear_cache`).
- **Invalid/ignored CSS rules** (`found by reading`): `main_window.py:21` (`QMainWindow::centralWidget`), `home_view.py:38` (`line-height: 1.5;`), `group_widget.py:28` (`GroupWidget, QFrame` styles descendant `QFrame`s).
- **Per-image UI progress spam** (`scan_worker.py:31-34`, `found by reading`): emits a queued Qt signal for every single file (50,000 updates for 50,000 files).
- **Forward-slash basename bug** (`home_view.py:222`, `found by reading`): checks `os.path.sep in text`, ignoring `/` on Windows.
- **`thumbnail_worker.py:28` uses `print()`** instead of `logger.error()`, and **lines 20-21** wastefully re-encode PIL image to JPEG bytes instead of passing raw RGB buffer to `QImage`. (`found by reading`)
- **Missing extensions** (`scanner.py:11`, `found by reading`): `.heif`, `.gif` (if desired), `.jfif`, etc.
- **No `.gitignore` / no Git repo** (`proven by running`).
- **Orphaned log files & stale pytest caches** (`proven by running`): root `visual_dupe.log` (0 B), `visual-dupe/visual_dupe.log` (0 B), root `.pytest_cache\`, `visual-dupe\.pytest_cache\` (with stale `test_cache`).

---

## 6. Deep-Dive Answers to Required Checks

### 6.1 Chain Matching in Groups (A↔B, B↔C, A↮C)
- **Status:** **YES — Confirmed bug (`proven by running`).**
- `core/grouping.py:51-71` uses `UnionFind` (single-linkage transitive closure). If `(A, B)` has `sim >= threshold` and `(B, C)` has `sim >= threshold`, `uf.union(A, B)` and `uf.union(B, C)` merge `{A, B, C}` into one group even if `(A, C)` is below threshold or missing.
- Tested directly in Test B: `Chain A-B(90), B-C(90), A-C missing -> groups: [['A.jpg', 'B.jpg', 'C.jpg']]`.
- **Impact:** Can chain disparate photos together across a burst/series; `Select Duplicates` then selects all but one for deletion.

### 6.2 Deleting Every Copy in a Group
- **Status:** **YES — Completely unguarded (`found by reading`).**
- `ResultsView._delete_selected()` (`results_view.py:183-220`) deletes every path in `self.selected_files` without checking whether any group would have 0 surviving copies.
- Users can manually check `"✓ Keep This"` as well as all duplicates, click delete, and receive only a generic `"You are about to move N images..."` prompt.
- Combined with the overlapping-folder bug (C3, `proven by running`), a **unique file** can even appear as its own exact duplicate group and be selected/deleted.

### 6.3 Stale Cache Entries
- **Status:** **YES — Multiple confirmed issues (`proven by running` + `found by reading`).**
  1. **No deletion/pruning:** Removed, moved, or Recycle-Binned files remain in `cache.db` forever (`results_view.py` never deletes rows; `scanner.py` never prunes). Confirmed in real `cache.db`: 19 rows remain for the deleted `%TEMP%\visual_dupe_gui_test` folder.
  2. **Permanent failure caching:** Empty hashes (`""`) and `0×0 UNKNOWN` are cached whenever decoding or `os.stat` fails (Test D, `proven by running`).
  3. **No path normalization:** `C:/foo/bar.jpg`, `C:\foo\bar.jpg`, and `c:/FOO/BAR.JPG` miss each other (Test D, `proven by running`). Real `cache.db` already has 228 mixed-slash rows.
  4. **Exact float `modified_time` equality:** `+0.0001s` causes a cache miss (Test D, `proven by running`).
  5. **No algorithm/schema version:** Changing hash size, resize dimensions, or EXIF handling leaves old hashes silently active forever (`database.py:19-30`, `found by reading`).
  6. **`clear_cache()` is dead code:** Never wired into GUI or CLI (`found by reading`).

### 6.4 Rotated or Cropped Photos
- **EXIF-rotated photos:** **Partially broken (`proven by running`).** `image_loader.py:14-31` only handles EXIF orientations `3`, `6`, `8`. Orientations `2` (H-flip), `4` (V-flip), `5` (transpose), and `7` (transverse) are completely wrong compared to `ImageOps.exif_transpose`. `extract_metadata` does not apply EXIF orientation, so `width × height` is swapped for orientations `5–8`.
- **Physically rotated (no EXIF) or flipped photos:** **Not detected (`found by reading`).** Standard 8×8 `pHash`/`dHash`/`aHash` are neither rotation-invariant nor flip-invariant (`README.md:67` acknowledges large rotations as a limitation).
- **Cropped photos:** **Weak / untested (`found by reading`).** `README.md:21` claims `"or a slight crop"`, but `test_e2e_headless.py` never tests cropping at all. Perceptual hashes (`pHash`/`dHash`/`aHash`) degrade rapidly with cropping because the 8×8 grid shifts across the whole image; minor border crops may survive at 85%, while moderate/aspect-ratio crops typically drop below threshold. (Exact cutoff not measured here because `imagehash` is unavailable.)

### 6.5 HEIC Files
- **Status:** **Broken for genuine HEIC/HEIF (`proven by running`).**
- `.heic` is in `SUPPORTED_EXTENSIONS` (`scanner.py:11`) and `ranking.py:26` gives `'HEIC': 16`, and `README.md:65` lists HEIC as supported.
- However, `pillow-heif` is NOT in `requirements.txt` and NOT installed in the broken `venv` or any working Python. Pillow 13.0.0 reports `heif supported: False`.
- Synthetic ISO BMFF `ftypheic` file failed: `load_image_safe` → `None`, `extract_metadata` → `{'width': 0, 'height': 0, 'format': 'UNKNOWN'}`.
- In real `cache.db`, **all 43 `.heic` rows have `format='JPEG'`** and valid hashes — meaning those files are JPEG-encoded bytes wearing a `.heic` extension (likely saved/renamed that way), NOT genuine HEIF/HEIC! That explains why the user's prior test run appeared to "work" on `.heic` filenames.
- `.heif` extension is not in `SUPPORTED_EXTENSIONS`.

### 6.6 OneDrive Online-Only Files
- **Status:** **Unhandled hazard (`found by reading`; not tested against live OneDrive).**
- Neither `scanner.py`, `image_loader.py`, nor `hash_engine.py` checks Windows `st_file_attributes` (`FILE_ATTRIBUTE_OFFLINE`, `FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS`, `FILE_ATTRIBUTE_RECALL_ON_OPEN`).
- `get_file_hash` (`open(filepath, 'rb')`) and `Image.open(filepath)` read file bytes, triggering silent OneDrive hydration (downloading every cloud-only photo) or failing if offline/timed out — and then permanently caching the failure (H3).
- Additionally, the project workspace itself sits inside `OneDrive\Documents\`, putting `venv\` (13,348 files, 988.4 MB) and `cache.db` (SQLite) under continuous OneDrive sync/lock contention.

### 6.7 Cancelling a Scan
- **Status:** **Multiple defects (`found by reading`).**
  1. `ScanWorker.run()` resets `self.is_cancelled = False` (`scan_worker.py:28`) — race if `cancel()` is called before thread starts.
  2. `Scanner.analyze_similarity()` resets `self.cancel_flag = False` (`scanner.py:115`).
  3. Phase 2 only invokes `progress_callback` (which bridges `is_cancelled` → `_scanner.cancel()`) every **5,000 comparisons** (`scanner.py:171`) — so cancelling on small/medium scans (e.g., N ≤ 100 → 4,950 pairs) waits until Phase 2 finishes.
  4. `MainWindow._cancel_scan()` doesn't disable `btn_cancel` or wait for completion.
  5. `MainWindow._on_scan_finished()` calls `self._home.reset_ui()` (hiding `_progress_frame`) **before** setting `self._home.lbl_progress.setText("Scan cancelled.")`, so the user never sees the cancelled message.
  6. `scan_directories()` returns partial records on cancel instead of clearly aborting.

### 6.8 Large Libraries
- **Status:** **Severe bottlenecks across CPU, memory, SQLite, UI, and threads (`found by reading`).**
  - **Pairwise $O(N^2)$ loop** (`scanner.py:140-172`) calling `imagehash.hex_to_hash()` 6 times per pair (`similarity.py:13-14`).
  - **RAM:** `similarity_matrix` stores every pair ≥ threshold (up to $O(N^2)$ tuples).
  - **SQLite:** Separate connection + synchronous `commit()` per image (`database.py:43, 69`), connections not closed, no WAL mode.
  - **Threads:** `ImageCard` spawns 1 OS `QThread` per card simultaneously (`image_card.py:82-85`) with no `QThreadPool` cap or lazy loading.
  - **UI:** Renders every `GroupWidget` and `ImageCard` upfront with no pagination/virtualization; `ScanWorker` emits 1 Qt signal per scanned file.
  - **Deletion:** `send2trash` runs synchronously on GUI thread (`results_view.py:206-210`).

---

## 7. Test Results (Exact Commands, Outputs, and Coverage Gaps)

### 7.1 Project Test Commands Run Against Temporary Copy Outside OneDrive
Temp copy created at `$env:TEMP\vd_test_run_copy\visual-dupe` (excluding `cache.db`, `visual_dupe.log`, `__pycache__`, `.pytest_cache`). Deleted afterward (`Cleaned temp copy: True`). `%TEMP%\visual_dupe_test` also cleaned up afterward (`TEMP visual_dupe_test exists: False`).

1. **Broken venv check (in project root):**
   - Command: `.\venv\Scripts\python.exe --version`
   - Exit code: `103`
   - Output: `No Python at '"C:\Users\chara\AppData\Local\Programs\Python\Python310\python.exe'`

2. **Unit test suite (temp copy):**
   - Command: `& "C:\Users\chara\AppData\Local\Programs\Python\Python315\python.exe" -m pytest tests/test_similarity.py`
   - Exit code: `1`
   - Output: `C:\Users\chara\AppData\Local\Programs\Python\Python315\python.exe: No module named pytest`

3. **Headless E2E script (temp copy, cwd = `visual-dupe`):**
   - Command: `& "C:\Users\chara\AppData\Local\Programs\Python\Python315\python.exe" tests/test_e2e_headless.py`
   - Exit code: `1`
   - Output:
     ```text
     === Creating test dataset in C:\Users\chara\AppData\Local\Temp\visual_dupe_test ===
     [EXACT] Created 3 byte-identical files with different names
     [VISUAL] Created original + resized pair
     [VISUAL] Created high-quality + low-quality JPEG pair
     [VISUAL] Created PNG + JPEG format conversion pair
     [SIMILAR] Created burst photo pair with slight noise
     [UNIQUE] Created 4 completely different complex images
     [VISUAL] Created second cluster pair (photo B)
     [ERROR] Created corrupt file to test error handling
     [FORMAT] Created WEBP format version
     Total files created: 19
     Traceback (most recent call last):
       File "...\tests\test_e2e_headless.py", line 322, in <module>
         records, exact_groups, visual_groups, errors, warnings = run_headless_scan(test_dir)
       File "...\tests\test_e2e_headless.py", line 167, in run_headless_scan
         from core.scanner import Scanner
     ModuleNotFoundError: No module named 'core'. Did you mean: 'code'?
     ```
   - Proves hardcoded `sys.path` fails even when run from `visual-dupe\`. (If `core` were found, it would next fail on `imagehash`.)

4. **GUI E2E script (temp copy, cwd = `visual-dupe`):**
   - Command: `& "C:\Users\chara\AppData\Local\Programs\Python\Python315\python.exe" tests/test_gui_e2e.py`
   - Exit code: `1`
   - Output: `ModuleNotFoundError: No module named 'PySide6'`

5. **CLI help (temp copy, cwd = `visual-dupe`):**
   - Command: `& "C:\Users\chara\AppData\Local\Programs\Python\Python315\python.exe" cli.py --help`
   - Exit code: `1`
   - Output: `ModuleNotFoundError: No module named 'imagehash'`

### 7.2 Custom Verification Probes Executed Against Temporary Copy (Python 3.15)
All tests ran in `%TEMP%\vd_report_verify_*` and `%TEMP%\vd_orient_*` (outside OneDrive; cleaned up afterward):

- **Importability:**
  - OK: `config.settings`, `core.grouping`, `core.ranking`, `core.image_loader`, `database.database`
  - Fail (`ModuleNotFoundError: No module named 'imagehash'`): `core.hash_engine`, `core.similarity`, `core.scanner`, `cli`
  - Fail (`ModuleNotFoundError: No module named 'PySide6'`): `app`, `ui.main_window`, `workers.scan_worker`, `workers.thumbnail_worker`
- **`grouping.py`:**
  - `Chain A-B(90), B-C(90), A-C missing -> groups: [['A.jpg', 'B.jpg', 'C.jpg']]`
  - `Same filepath twice in exact_groups -> [['C:\\dir\\only_copy.jpg', 'C:\\dir\\only_copy.jpg']]`
  - `Slash mismatch same file in exact_groups -> [['C:/dir/only_copy.jpg', 'C:\\dir\\only_copy.jpg']]`
  - `Duplicate filepath in group_similar_images -> [[('X.jpg', 'x2'), ('Y.jpg', 'y1')]]`
- **`ranking.py`:**
  - `4K PNG (5MB): 82.31`, `1080p JPEG (1MB): 30.36`, `4K BMP (25MB): 90.00`, `4K PNG (2MB): 73.72`, `Zero/UNKNOWN: 5.00`
  - `rank_group([1080jpg, 4kpng]) -> best=4k.png`
  - `rank_group([4k PNG 2MB, 4k BMP 25MB]) -> best=huge.bmp`
  - `format=None: CRASH -> AttributeError: 'NoneType' object has no attribute 'upper'`
  - `rank_group([]) -> (None, [])`
  - `tie rank_group([b_copy, a_orig]) -> best=b_copy.jpg (keeps first in input order)`
- **`database.py`:**
  - `exact key hit: True`, `backslash key hit: False`, `case-diff key hit: False`, `mtime +0.0001s hit: False`
  - `failed-decode cached hit (even after pillow-heif installed later!): {'sha256': 'sha_bad', 'phash': '', 'dhash': '', 'ahash': '', 'width': 0, 'height': 0, 'format': 'UNKNOWN'}`
  - `legacy migration hit: {'sha256': 'sha', 'phash': 'ph', 'dhash': 'dh', 'ahash': '', 'width': 100, 'height': 100, 'format': 'JPEG'}`
  - `sqlite3 'with sqlite3.connect(...)' leaves connection OPEN after block!`
- **`image_loader.py` (asymmetric image, `orient=2..8` vs `ImageOps.exif_transpose`):**
  - `orient=2: size=(100, 60) mean_diff=74.34` (FAIL)
  - `orient=3: size=(100, 60) mean_diff=0.00` (OK)
  - `orient=4: size=(100, 60) mean_diff=74.31` (FAIL)
  - `orient=5: SIZE MISMATCH ref=(60, 100) got=(100, 60)` (FAIL)
  - `orient=6: size=(60, 100) mean_diff=0.00` (OK)
  - `orient=7: SIZE MISMATCH ref=(60, 100) got=(100, 60)` (FAIL)
  - `orient=8: size=(60, 100) mean_diff=0.00` (OK)
  - `fake.heic (JPEG bytes): load=True, meta={'width': 100, 'height': 50, 'format': 'JPEG'}`
  - `realish.heic (ftypheic bytes): load=None, meta={'width': 0, 'height': 0, 'format': 'UNKNOWN'}`
  - `RGBA transparent white -> RGB pixel (0,0)=(255, 255, 255), black -> (0, 0, 0)`
  - `missing file stats={'size': 0, 'modified': 0.0}`
- **`config/settings.py`:**
  - `corrupt config.json loaded silently as defaults: True`

### 7.3 What the Existing Tests Do NOT Cover
- `calculate_combined_similarity` (imported in `test_similarity.py`, never called!), empty/invalid/mismatched hashes, `ahash` fallback weights.
- `ranking.py`: `format=None`, ties, BMP vs PNG bloat, 4K/10MB caps, empty group.
- `grouping.py`: chain matching, duplicate/overlapping filepaths, slash/case mismatch, empty `sha256`.
- `scanner.py`: exact-vs-visual overlap, cancellation, `exact_only`, non-recursive scanning, unreadable dirs, HEIC, OneDrive placeholders, large library performance.
- `image_loader.py`: EXIF orientations `1–8`, `extract_metadata` orientation, alpha transparency, file handle closure.
- `database.py`: failed-decode caching, stale rows, path normalization, mtime precision, connection closing, `clear_cache()`.
- `cli.py`: zero tests.
- `settings.py`: zero tests.
- UI / workers: deletion (`send2trash`), deleting every copy in a group, post-deletion refresh, `Select Duplicates` / `Clear`, cancellation, drag-and-drop, window closing during active threads, thumbnail failure state, `ThumbnailWorker` thread safety.
- Cropped, mirrored, and physically rotated photos.

---

## 8. Verdicts on `workspace_audit_report.md` Claims

| Claim in `workspace_audit_report.md` | Verdict | Evidence |
| --- | --- | --- |
| "Health Rating: 72 / 100" | **Unverified** (subjective) | Arbitrary score with no rubric. |
| "Application Code: 48 clean files, ~250 KB total size." | **Wrong** | `visual-dupe\` has 48 files **total including** 23 cache files (`__pycache__` + `.pytest_cache`), `cache.db` (96 KB), and `visual_dupe.log` (0 B). Actual source/test/config/script/doc files = **23 files, 80.20 KB**. |
| "Overhead / Artifacts: 13,348 files, ~988 MB (dominated by an unmanaged, broken `venv`)." | **Confirmed** | `venv\` alone has 13,348 files, 988.4 MB (`proven by running`). (Does not count root `.pytest_cache` 5 files / 824 B or `visual-dupe` cache/db files.) |
| "venv points to non-existent Python 3.10 path (`...\Python310`)." | **Confirmed** | `venv\pyvenv.cfg` points there; running exits 103 (`proven by running`). |
| "Python 3.11 is present via `uv` on the machine." | **Confirmed** (incomplete now) | Python 3.11.18 is still present via `uv`, plus Python 3.12.16 (`uv`) and system Python 3.15.2 are now also installed (`proven by running`). |
| "No Git initialization and no `.gitignore` file." | **Confirmed** | `git status` fails; neither root nor `visual-dupe\` has `.gitignore` (`proven by running`). |
| "`OneDrive\Documents` causes sync overhead/locks for 13,000+ file venv." | **Confirmed** (risk) / **Unverified** (active lock events) | Path is inside `OneDrive\Documents` with 13,348 files / 988.4 MB; live OneDrive lock conflicts were not directly observed. |
| "`visual_dupe.log` (root): Orphaned. Created due to execution from root." | **Confirmed** (plausible mechanism, 0 bytes) | 0-byte file exists at root; `app.py:13` opens `FileHandler("visual_dupe.log")` before `os.chdir()` on line 25 (`found by reading`). Exact historical invocation is unverified. |
| "`cache.db`: Contains 247 pre-existing cached test image records." | **Wrong** | Only **19** of 247 rows are test records (`visual_dupe_gui_test`). **228** rows are from a real user folder (`C:/phn 2 uswwer - Copy` and subfolders) (`proven by running`). |
| "`cli.py`: Functional, but read-only (lacks CLI deletion / action flags)." | **Wrong** (partially) | Read-only is true, **cannot run right now** (no `imagehash`), and omits file lists + uses different ranking than GUI (`proven by running` + `found by reading`). |
| "`build.bat`: References broken `..\venv\Scripts\activate.bat`." | **Confirmed** | Line 3 calls `"..\venv\Scripts\activate.bat"` (`found by reading`). Also misses error checking. |
| "`requirements.txt`: Contains unused `opencv-python` (~100 MB); missing `pillow-heif`." | **Confirmed** | Zero `cv2`/`opencv` references in code; `venv\Lib\site-packages\cv2` is **112.39 MB**; `pillow-heif` absent (`proven by running`). |
| "`settings.py`: Handles JSON preferences; silent fallback on disk errors." | **Confirmed** | Uses bare `except Exception: pass` on load and save (`proven by running` + `found by reading`). |
| "Hardcoded `sys.path` in `test_e2e_headless.py` and `test_gui_e2e.py`." | **Confirmed** | Both line 11 hardcode `'c:/PHOTO DUPLICATOR FINDER/visual-dupe'`. Note: the audit said "outside the `visual-dupe` directory", whereas `test_e2e_headless.py` fails **even inside** `visual-dupe\` (`proven by running`). |
| "$O(N^2)$ scalability bottleneck in `core/scanner.py`." | **Confirmed** | Nested `i, j` loop calls `calculate_combined_similarity` on all pairs (`found by reading`). |
| "Missing HEIC decoder support; HEIC images silently ignored." | **Confirmed** (with nuance) | Genuine HEIF/HEIC files fail with `UnidentifiedImageError` → `None` (`proven by running`). Nuance: the 43 `.heic` rows in `cache.db` were actually `JPEG`-format bytes, so Pillow loaded them. |
| "Per-card `ThumbnailWorker(QThread)` thread saturation risk." | **Confirmed** | `image_card.py:82-85` starts a new `QThread` per card unconditionally (`found by reading`). |
| "`database.py` opens a new `sqlite3.connect()` on every read/write." | **Confirmed** (understated!) | Audit missed that `with sqlite3.connect(...) as conn:` **also fails to close connections** (`proven by running`). |
| **Major bugs the prior audit completely missed:** | — | `QPixmap` created in worker thread (C2); overlapping-folder self-duplicate bug (C3); deleting every copy in a group (C4); `UnionFind` chain matching (H1); exact-vs-visual overlap bug (H2); permanent failure caching (H3); broken EXIF orientations 2/4/5/7 (H4); OneDrive online-only hydration (H7); `test_gui_e2e.py` polluting `cache.db` (H9); stale post-deletion UI/cache (H10); unclosed PIL handles (H12); `ranking.py` BMP bloat & `format=None` crash (M1); scan cancel bugs & hidden status label (M2); unnormalized cache keys & mixed slashes (M3); `app.py` import-time logging/config before `os.chdir` (M4); missing Settings UI & missing visual similarity % badge (M5); `app.py`/`cli.py` ranking mismatch (M7); stale `test_cache` in `visual-dupe\.pytest_cache`. |

---

## 9. Files Read & Items Not Read / Not Checked

### 9.1 Files Read Completely
All 23 source, test, config, script, and documentation files in `visual-dupe\`, plus `workspace_audit_report.md`:
1. `workspace_audit_report.md` (195 lines)
2. `visual-dupe/app.py` (37 lines)
3. `visual-dupe/cli.py` (64 lines)
4. `visual-dupe/build.bat` (6 lines)
5. `visual-dupe/README.md` (67 lines)
6. `visual-dupe/requirements.txt` (6 lines)
7. `visual-dupe/config/settings.py` (45 lines)
8. `visual-dupe/database/database.py` (87 lines)
9. `visual-dupe/core/grouping.py` (71 lines)
10. `visual-dupe/core/hash_engine.py` (43 lines)
11. `visual-dupe/core/image_loader.py` (69 lines)
12. `visual-dupe/core/ranking.py` (57 lines)
13. `visual-dupe/core/scanner.py` (192 lines)
14. `visual-dupe/core/similarity.py` (49 lines)
15. `visual-dupe/workers/scan_worker.py` (77 lines)
16. `visual-dupe/workers/thumbnail_worker.py` (28 lines)
17. `visual-dupe/ui/home_view.py` (234 lines)
18. `visual-dupe/ui/main_window.py` (131 lines)
19. `visual-dupe/ui/results_view.py` (220 lines)
20. `visual-dupe/ui/widgets/group_widget.py` (125 lines)
21. `visual-dupe/ui/widgets/image_card.py` (101 lines)
22. `visual-dupe/tests/test_similarity.py` (48 lines)
23. `visual-dupe/tests/test_e2e_headless.py` (340 lines)
24. `visual-dupe/tests/test_gui_e2e.py` (121 lines)

Metadata / small cache files also inspected:
- `venv/pyvenv.cfg` (3 lines)
- `.pytest_cache/v/cache/nodeids` and `lastfailed`
- `visual-dupe/.pytest_cache/v/cache/nodeids` and `lastfailed`
- `visual_dupe.log` (0 bytes) and `visual-dupe/visual_dupe.log` (0 bytes)
- `visual-dupe/cache.db` (read-only schema & aggregate SQL queries; no photo files accessed)
- `venv/Lib/site-packages/*.dist-info` directory names and package folder sizes (no package source files read)

### 9.2 Not Read / Not Checked (By Rule or Environment Limitation)
- **`venv\` source/binary contents:** Skipped per investigation rule (only `pyvenv.cfg`, `Scripts\` filenames, `*.dist-info` names, and aggregate sizes were inspected).
- **`__pycache__\*.pyc` binary contents:** Skipped per rule.
- **User photos (`C:/phn 2 uswwer - Copy` and subfolders):** Never opened, listed, stat'd, or moved. All statements about those 228 entries (including the 43 `.heic` rows having `format='JPEG'`) come strictly from aggregate read-only SQL queries on `visual-dupe/cache.db`.
- **Full runtime execution of `core.hash_engine`, `core.similarity`, `core.scanner`, `cli.py`, `app.py`, GUI widgets, `workers/*`, `tests/test_similarity.py`, `tests/test_e2e_headless.py`, and `tests/test_gui_e2e.py`:** Could not execute end-to-end because no working Python interpreter has `PySide6`, `imagehash`, or `pytest`, and installing packages is prohibited by investigation rules.
- **Crop/rotation/noise empirical similarity scores with `imagehash`:** Could not measure because `imagehash` is unavailable in working interpreters.
- **`build.bat` / PyInstaller build:** Not run (would modify project / requires broken venv and `pyinstaller`).
- **Live OneDrive online-only placeholder hydration & live OneDrive SQLite lock behavior:** Not tested (no placeholder files were probed).
- **Why `py -0p` reports `No installed Pythons found!`:** Not investigated beyond observing the output.
- **PySide6 wheel availability for Python 3.15.2:** Not checked (no network/installs).
