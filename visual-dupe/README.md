# VISUAL DUPE

*Find duplicate and visually similar images — by what they look like, not their filenames.*

## Overview

Visual Dupe is a local-first desktop application designed to find duplicate and visually similar images across your folders. Unlike traditional duplicate finders that rely on filenames, file sizes, or exact byte matching, Visual Dupe analyzes the **actual image content (pixels)** to find duplicates that have been resized, re-saved, compressed, or had their metadata changed.

## Detection Pipeline

1. **Fast Filtering (Hashing):** The engine reads basic file statistics and calculates a SHA-256 hash to instantly group 100% exact duplicate files.
2. **Visual Processing:** For non-exact matches, images are safely loaded, EXIF orientation is applied, and they are resized to a standardized dimension.
3. **Perceptual Fingerprinting:** `pHash` (perceptual hash) and `dHash` (difference hash) are calculated. These hashes represent the visual structure and gradients of the image.
4. **Similarity Scoring:** Using the Hamming distance between perceptual hashes, a similarity score (0-100%) is generated.
5. **Clustering:** Images that score above the user-defined threshold (e.g., 85%) are grouped together using a Union-Find algorithm.
6. **Ranking:** Within each group, the highest quality image (based on resolution, size, and format) is recommended as the "Keep Best".

## Exact Duplicates vs. Visual Duplicates

- **Exact Duplicates (100%):** Two files that are identical byte-for-byte. A copy-pasted file will trigger this. SHA-256 is used here.
- **Visual Duplicates / Similar Images:** Two files that look identical to a human but are technically different files. For example, a `PNG` converted to a `JPEG`, a photo resized for web, or a slight crop. `pHash` and `dHash` detect these differences.

## Features

- 🖥️ **Modern Dark UI:** PySide6 powered desktop interface.
- ⚡ **High Performance:** Background scanning via QThread so UI remains responsive. SQLite caching makes repeated scans blazing fast.
- 🔒 **Privacy First:** 100% local. No cloud, no internet required. Images never leave your device.
- 🛡️ **Safe Deletion:** Sends duplicates to the OS Recycle Bin. Never permanently deletes directly.

## Installation and Running

**Requirements:** Python 3.11+

1. Create a virtual environment and install dependencies:
   ```bash
   python -m venv venv
   .\venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Run the Desktop GUI:
   ```bash
   python app.py
   ```

3. Run the CLI:
   ```bash
   python cli.py "C:\Path\To\Photos" --threshold 90.0
   ```

## Building Windows EXE (PyInstaller)

You can compile Visual Dupe into a single standalone `.exe` using PyInstaller.
Run this command from the `visual-dupe` folder:

```bash
pyinstaller --name "VisualDupe" --windowed --onefile --hidden-import PySide6 app.py
```

The executable will be located in the `dist` folder: `dist/VisualDupe.exe`.

## Known Limitations

- **Aggressive Thresholds:** Setting the similarity threshold below 75% may result in false positives (e.g., two different photos of the same beach with similar colors). The default is conservative (85%).
- **Large Video Files:** This tool currently only supports images (JPG, PNG, WEBP, BMP, TIFF, HEIC).
- **Advanced AI (Semantic Matching):** V1 uses perceptual hashing (structural similarity). It does not use deep learning (like CLIP) to understand the *meaning* of the photo (e.g., "a dog on a couch").
- **Rotation/Flipping:** Perceptual hashes are sensitive to large rotations (e.g., 90 degrees) unless EXIF orientation is provided and successfully applied.
