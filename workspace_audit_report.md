# Visual Dupe Workspace Audit & Technical Health Report

**Workspace Directory:** `c:\Users\chara\OneDrive\Documents\PHOTO DUPLICATOR FINDER`  
**Application Name:** Visual Dupe  
**Audit Date:** November 2026  
**Health Rating:** ⚠️ **72 / 100** (Solid core architecture and clean UI code, but crippled by environment corruption, OneDrive sync hazards, missing repository hygiene, and scalability bottlenecks)

---

## 1. Executive Summary

The workspace **PHOTO DUPLICATOR FINDER** hosts **Visual Dupe**, a local-first desktop application designed to find byte-identical duplicates (using SHA-256) and perceptual visual duplicates (using a weighted multi-hash ensemble: `pHash`, `dHash`, and `aHash`). The application features a PySide6 (Qt) dark-mode GUI and a secondary CLI runner.

### At a Glance
* **Application Code:** 48 clean files, ~250 KB total size.
* **Overhead / Artifacts:** 13,348 files, ~988 MB (dominated by an unmanaged, broken `venv`).
* **Environment Status:** ❌ **Broken runtime**. The bundled virtual environment points to a non-existent Python 3.10 interpreter path (`C:\Users\chara\AppData\Local\Programs\Python\Python310`), causing execution to fail. Python 3.11 is present via `uv` on the machine.
* **Storage / Sync Risk:** ⚠️ **Critical sync overhead**. Storing a 13,000+ file virtual environment inside a Microsoft OneDrive folder (`OneDrive\Documents`) creates ongoing sync locks and bandwidth consumption.
* **Repository Hygiene:** ⚠️ **No Git initialization and no `.gitignore` file**. Any initial git commit would stage ~1 GB of binaries and database files.

---

## 2. Complete File & Directory Inventory

```
PHOTO DUPLICATOR FINDER/
├── .pytest_cache/                  [Residual test cache - 5 files, 0.8 KB]
├── venv/                           [Broken virtual environment - 13,348 files, 988.4 MB]
│   ├── Include/
│   ├── Lib/site-packages/
│   ├── Scripts/
│   └── pyvenv.cfg
├── visual_dupe.log                 [Root orphaned log - 0 bytes]
└── visual-dupe/                    [Primary Project Directory - 48 files, ~250 KB]
    ├── .pytest_cache/              [Project-level pytest cache]
    ├── config/
    │   └── settings.py             [Configuration manager using config.json]
    ├── core/
    │   ├── grouping.py             [Union-Find and grouping algorithms]
    │   ├── hash_engine.py          [SHA-256 & perceptual hash calculations]
    │   ├── image_loader.py         [Pillow safe loader, EXIF orient, metadata]
    │   ├── ranking.py              ['Keep Best' heuristic scoring model]
    │   ├── scanner.py              [Directory traversal & pairwise comparator]
    │   └── similarity.py           [Hamming distance & multi-hash weighting]
    ├── database/
    │   └── database.py             [SQLite cache persistence layer]
    ├── tests/
    │   ├── test_e2e_headless.py    [Synthetic dataset generator & scanner tests]
    │   ├── test_gui_e2e.py         [Automated PySide6 GUI workflow test]
    │   └── test_similarity.py      [Unit tests for hashing, similarity, & ranking]
    ├── ui/
    │   ├── widgets/
    │   │   ├── group_widget.py     [Duplicate cluster container widget]
    │   │   └── image_card.py       [Individual image thumbnail card & checkbox]
    │   ├── home_view.py            [Drag & drop folder picker and scan trigger]
    │   ├── main_window.py          [PySide6 QMainWindow & QStackedWidget manager]
    │   └── results_view.py         [Review screen, recoverable space, trash handler]
    ├── workers/
    │   ├── scan_worker.py          [Background QThread for directory scan]
    │   └── thumbnail_worker.py     [Asynchronous thumbnail generator QThread]
    ├── app.py                      [Desktop application GUI entry point]
    ├── build.bat                   [PyInstaller packaging batch script]
    ├── cache.db                    [SQLite cache containing 247 image records]
    ├── cli.py                      [Headless command-line runner]
    ├── README.md                   [Project documentation and pipeline description]
    ├── requirements.txt            [Python package dependencies]
    └── visual_dupe.log             [Local app execution log - 0 bytes]
```

### Detailed File-by-File Analysis

| Path | Size | Primary Responsibility | Audit Remarks / Status |
| :--- | :--- | :--- | :--- |
| `visual_dupe.log` (root) | 0 B | Root log file | Orphaned. Created due to execution from root. |
| `.pytest_cache/` | ~0.8 KB | Pytest test execution cache | Should be added to `.gitignore`. |
| `venv/` | 988.4 MB | Python 3.10 Virtual Environment | ❌ Broken shim pointing to deleted Python 3.10. |
| `visual-dupe/app.py` | 920 B | GUI launcher | Sets working directory to script location; applies Fusion theme. |
| `visual-dupe/cli.py` | 2.15 KB | Command-line scanner | Functional, but read-only (lacks CLI deletion / action flags). |
| `visual-dupe/build.bat` | 237 B | Windows packaging script | References broken `..\venv\Scripts\activate.bat`. |
| `visual-dupe/cache.db` | 96 KB | SQLite fingerprint database | Contains 247 pre-existing cached test image records. |
| `visual-dupe/README.md` | 3.65 KB | Project documentation | Clear and accurate explanation of the 6-stage pipeline. |
| `visual-dupe/requirements.txt` | 99 B | Dependency list | Contains unused `opencv-python`; missing `pillow-heif`. |
| `visual-dupe/config/settings.py` | 1.12 KB | Settings manager | Handles JSON preferences; silent fallback on disk errors. |
| `visual-dupe/core/hash_engine.py` | 1.40 KB | Hashing logic | Computes SHA-256 in 64KB blocks, pHash, dHash, and aHash. |
| `visual-dupe/core/image_loader.py` | 2.34 KB | Image decode & EXIF | Applies EXIF rotation; resizes to max 800x800 for hashing. |
| `visual-dupe/core/ranking.py` | 1.77 KB | Quality scoring | Ranks images: resolution (50%), format (20%), file size (30%). |
| `visual-dupe/core/scanner.py` | 7.12 KB | Core discovery engine | Uses cache; performs $O(N^2)$ pairwise similarity comparison. |
| `visual-dupe/core/similarity.py` | 1.71 KB | Distance calculations | Computes Hamming distance: `0.55*pHash + 0.35*dHash + 0.10*aHash`. |
| `visual-dupe/core/grouping.py` | 2.19 KB | Disjoint Set Union (DSU) | Standard Union-Find with path compression and rank union. |
| `visual-dupe/database/database.py`| 3.46 KB | SQLite interface | Auto-migrates `ahash`; opens new connection per operation. |
| `visual-dupe/tests/test_similarity.py` | 1.51 KB | Unit tests | Tests Hamming distance and ranking heuristics. |
| `visual-dupe/tests/test_e2e_headless.py` | 13.6 KB | Headless test harness | Generates synthetic test dataset; ⚠️ Hardcoded sys.path. |
| `visual-dupe/tests/test_gui_e2e.py` | 4.53 KB | GUI test harness | Simulates Qt workflow and selection; ⚠️ Hardcoded sys.path. |
| `visual-dupe/ui/home_view.py` | 9.53 KB | Folder selection screen | Drag-and-drop support, directory list, scan button. |
| `visual-dupe/ui/main_window.py` | 4.05 KB | Application shell | Coordinates navigation between `HomeView` and `ResultsView`. |
| `visual-dupe/ui/results_view.py` | 8.78 KB | Results review screen | Duplicate grouping, statistics, send2trash deletion. |
| `visual-dupe/ui/widgets/group_widget.py` | 4.59 KB | Group cluster widget | "Select Duplicates" auto-selection, scrollable card row. |
| `visual-dupe/ui/widgets/image_card.py` | 3.74 KB | Image card widget | Spawns thumbnail worker, visual metadata labels, checkbox. |
| `visual-dupe/workers/scan_worker.py` | 2.54 KB | Scan thread | QThread emitting progress and cancellation signals. |
| `visual-dupe/workers/thumbnail_worker.py` | 1.01 KB | Thumbnail thread | In-memory JPEG stream to QPixmap conversion. |

---

## 3. Architecture & Detection Pipeline

```mermaid
flowchart TD
    A["Selected Directories"] --> B["Scanner Traversal (core/scanner.py)"]
    B --> C{"Check SQLite Cache (cache.db)"}
    
    C -- "Hit (size + mtime match)" --> D["Load Cached Hashes & Metadata"]
    C -- "Miss" --> E["Compute SHA-256"]
    E --> F["Safe Load Image (Pillow + EXIF Orient)"]
    F --> G["Compute Perceptual Hashes (pHash, dHash, aHash)"]
    G --> H["Store in SQLite Cache"]
    
    D --> I["Stage 1: Group Exact Duplicates (SHA-256 Map)"]
    H --> I
    
    I --> J["Stage 2: Pairwise Perceptual Comparison (core/similarity.py)"]
    J --> K["Stage 3: Graph Clustering (Union-Find / grouping.py)"]
    K --> L["Stage 4: Quality Ranking (ranking.py)"]
    L --> M["UI Presentation (ui/results_view.py)"]
    M --> N["Safe Deletion (send2trash to Windows Recycle Bin)"]
```

### Detection Logic & Quality Metric Formula

1. **Perceptual Similarity Ensemble:**
   $$\text{Similarity} = 100 \times \left(1.0 - \frac{\text{HammingDistance}}{64}\right)$$
   $$\text{Combined Score} = 0.55 \times \text{pHash} + 0.35 \times \text{dHash} + 0.10 \times \text{aHash}$$
   * *pHash (DCT)*: Captures low-frequency structures; immune to scale and format changes.
   * *dHash (Gradient)*: Captures edges and structural layout changes.
   * *aHash (Average)*: Low-cost color and brightness tie-breaker.

2. **Quality Heuristic Ranking Formula:**
   $$\text{Quality Score} = \min\left(50, \frac{\text{width} \times \text{height}}{3840 \times 2160} \times 50\right) + \text{FormatBonus} + \min\left(30, \frac{\text{FileSizeBytes}}{10\text{MB}} \times 30\right)$$
   * Format weights: TIFF (20) > PNG (18) > HEIC (16) > JPEG (15) > WEBP (14) > BMP (10).

---

## 4. Key Findings & Vulnerabilities

### 1. Broken Virtual Environment (`venv`)
* **Finding:** The root `venv` points to `C:\Users\chara\AppData\Local\Programs\Python\Python310\python.exe` in `pyvenv.cfg`. This path does not exist on disk, causing any invocation of `.\venv\Scripts\python.exe` or `build.bat` to fail immediately.
* **Available Alternative:** A functional CPython 3.11 environment is already installed via `uv` at:
  `C:\Users\chara\AppData\Roaming\uv\python\cpython-3.11-windows-x86_64-none\python.exe`.

### 2. OneDrive Sync Risk & Lack of Git Hygiene
* **Finding:** The workspace is located at `C:\Users\chara\OneDrive\Documents\PHOTO DUPLICATOR FINDER`.
  * The `venv` directory contains **13,348 files** taking up **~988 MB**. OneDrive continuously attempts to index, sync, and lock these small files.
  * No `.gitignore` file exists at the root, leaving local databases (`cache.db`), caches, and the entire virtual environment exposed to accidental repository tracking.

### 3. Hardcoded `sys.path` in Test Suite
* **Finding:** Both `visual-dupe/tests/test_e2e_headless.py` and `visual-dupe/tests/test_gui_e2e.py` contain:
  ```python
  sys.path.insert(0, 'c:/PHOTO DUPLICATOR FINDER/visual-dupe')
  ```
  This is a legacy hardcoded path that does not match the current OneDrive path (`c:\Users\chara\OneDrive\Documents\...`). Running these tests outside the `visual-dupe` directory results in `ModuleNotFoundError`.

### 4. Quadratic Scalability Bottleneck in Scanner ($O(N^2)$)
* **Finding:** In `core/scanner.py`, `analyze_similarity` executes nested loops over all valid images:
  ```python
  for i in range(n):
      for j in range(i + 1, n):
          sim = calculate_combined_similarity(...)
  ```
  * For 1,000 images: $\approx 5 \times 10^5$ operations (fast).
  * For 10,000 images: $\approx 5 \times 10^7$ operations (several minutes).
  * For 50,000 images: $\approx 1.25 \times 10^9$ operations (potential UI freeze or hours of execution).

### 5. Phantom Dependency (`opencv-python`)
* **Finding:** `opencv-python>=4.8.0` is specified in `requirements.txt` (~100 MB wheel, pulling additional binaries). However, `cv2` is **never imported or used anywhere** in the entire codebase.

### 6. Missing HEIC Decoder Support
* **Finding:** `.heic` is listed in `SUPPORTED_EXTENSIONS` and awarded 16 points in `ranking.py`. However, standard Pillow cannot decode HEIC files without the `pillow-heif` package. Attempting to process HEIC images throws an unhandled `UnidentifiedImageError` (caught safely, but returning `None`, meaning all HEIC photos are ignored).

### 7. Thread Saturation Risk in Thumbnail Generation
* **Finding:** In `ui/widgets/image_card.py`, each card unconditionally starts a new `ThumbnailWorker(QThread)` in `load_thumbnail()`. When viewing a scan with hundreds of duplicate groups, hundreds of OS threads are spawned concurrently, creating thread contention and potential memory spikes.

### 8. Database Connection Churn
* **Finding:** `database/database.py` establishes a new `sqlite3.connect()` connection on every individual read and write. For a library of 10,000 images, this performs 10,000 synchronous disk opens and commits.

---

## 5. Prioritized Action Plan

| Priority | Category | Recommendation |
| :--- | :--- | :--- |
| 🔴 **P1** | **Runtime** | Re-create the virtual environment using `uv venv` and install required dependencies. |
| 🔴 **P1** | **Repo Hygiene** | Add a root `.gitignore` ignoring `venv/`, `__pycache__/`, `.pytest_cache/`, `*.db`, and `*.log`. |
| 🟡 **P2** | **Test Reliability** | Replace hardcoded `sys.path.insert(0, 'c:/PHOTO DUPLICATOR FINDER/...')` with dynamic `Path(__file__).resolve().parents[...]`. |
| 🟡 **P2** | **Dependencies** | Remove `opencv-python` from `requirements.txt` to save 100+ MB; add `pillow-heif` if HEIC support is desired. |
| 🟢 **P3** | **Performance** | Replace per-card `QThread` in `ImageCard` with `QThreadPool.globalInstance()`. |
| 🟢 **P3** | **Scalability** | Optimize similarity comparisons by filtering on image aspect ratios and file size bins before calculating Hamming distance. |
