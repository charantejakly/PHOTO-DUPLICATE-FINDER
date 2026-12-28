import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from config.settings import Settings, validate_threshold
from core.paths import CLOUD_ONLY_MASK, is_cloud_only_stat

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_settings_validation_and_corrupt_json(tmp_path: Path):
    cfg = tmp_path / "config.json"
    cfg.write_text("{corrupt json", encoding="utf-8")
    s = Settings(str(cfg))
    assert s.get("similar_threshold") == 85.0
    assert s.get("include_subfolders") is True

    cfg.write_text(json.dumps({"similar_threshold": "abc", "include_subfolders": "nope"}), encoding="utf-8")
    s2 = Settings(str(cfg))
    assert s2.get("similar_threshold") == 85.0
    assert s2.get("include_subfolders") is True

    assert validate_threshold(-10) == 85.0
    assert validate_threshold(120) == 85.0
    assert validate_threshold("77.5") == 77.5


def test_cli_flags_json_list_and_validation(tmp_path: Path):
    # Create exact duplicate pair and subfolder image
    sub = tmp_path / "sub"
    sub.mkdir()
    img1 = tmp_path / "a.jpg"
    img2 = tmp_path / "b.jpg"
    img_sub = sub / "c.jpg"
    Image.new("RGB", (200, 150), (10, 120, 200)).save(img1, "JPEG", quality=95)
    img2.write_bytes(img1.read_bytes())
    img_sub.write_bytes(img1.read_bytes())
    db_path = tmp_path / "cli_cache.db"

    # Invalid threshold rejected
    bad = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "cli.py"), str(tmp_path), "--threshold", "150", "--db-path", str(db_path)],
        capture_output=True, text=True,
    )
    assert bad.returncode == 2

    # --no-recursive sees only 2 images (a.jpg, b.jpg)
    nr = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "cli.py"), str(tmp_path), "--no-recursive", "--json", "--db-path", str(db_path)],
        capture_output=True, text=True,
    )
    assert nr.returncode == 0, nr.stderr
    data = json.loads(nr.stdout)
    assert data["scanned"] == 2
    assert len(data["exact_groups"]) == 1
    assert data["exact_groups"][0]["keep"] is not None
    assert len(data["exact_groups"][0]["duplicates"]) == 1

    # --list prints KEEP and DUP lines
    lst = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "cli.py"), str(tmp_path), "--list", "--db-path", str(db_path)],
        capture_output=True, text=True,
    )
    assert lst.returncode == 0, lst.stderr
    assert "KEEP:" in lst.stdout and "DUP:" in lst.stdout


def test_importing_app_does_not_create_log_in_caller_cwd(tmp_path: Path):
    proc = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, r'{PROJECT_ROOT}'); import app"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert not (tmp_path / "visual_dupe.log").exists()


def test_is_cloud_only_stat_flags():
    normal = SimpleNamespace(st_file_attributes=0)
    offline = SimpleNamespace(st_file_attributes=CLOUD_ONLY_MASK)
    assert is_cloud_only_stat(normal) is False
    assert is_cloud_only_stat(offline) is True
