import argparse
import json
import logging
import os
import sys

from core.paths import canonical_path_key
from core.ranking import rank_group
from core.scanner import Scanner

logging.basicConfig(level=logging.ERROR)


def format_size(size_bytes: int) -> str:
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def _calculate_unique_recoverable(exact_groups: list, visual_groups: list) -> int:
    all_keys = {}
    kept_keys = set()
    for g in exact_groups + visual_groups:
        best, _ = rank_group(g)
        if best:
            kept_keys.add(canonical_path_key(best.get("filepath", "")))
        for r in g:
            key = canonical_path_key(r.get("filepath", ""))
            if key:
                all_keys[key] = r.get("file_size", 0)
    return sum(sz for key, sz in all_keys.items() if key not in kept_keys)


def _serialize_groups(groups: list) -> list[dict]:
    out = []
    for g in groups:
        best, others = rank_group(g)
        out.append({
            "keep": best["filepath"] if best else None,
            "duplicates": [o["filepath"] for o in others],
        })
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="Visual Dupe CLI - Find visually similar images")
    parser.add_argument("directory", help="Directory to scan")
    parser.add_argument("--threshold", type=float, default=85.0, help="Similarity threshold (0-100)")
    parser.add_argument("--exact-only", action="store_true", help="Only find exact duplicates")
    parser.add_argument("--no-recursive", action="store_true", help="Do not scan subfolders")
    parser.add_argument("--db-path", default=None, help="Path to SQLite cache database")
    parser.add_argument("--list", action="store_true", dest="list_groups", help="Print group members")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output JSON summary")

    args = parser.parse_args(argv)

    if args.threshold < 0.0 or args.threshold > 100.0:
        print("Error: --threshold must be between 0 and 100.")
        sys.exit(2)

    if not os.path.isdir(args.directory):
        print(f"Error: {args.directory} is not a valid directory.")
        sys.exit(1)

    app_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = args.db_path or os.path.join(app_dir, "cache.db")

    if not args.as_json:
        print(f"Scanning directory: {args.directory}")
        print(f"Similarity threshold: {args.threshold}%")
        print("-" * 50)

    def scan_progress(curr, tot, msg):
        if not args.as_json:
            print(f"\rScanning... {curr}/{tot} images processed", end="", flush=True)

    with Scanner(db_path=db_path) as scanner:
        records = scanner.scan_directories(
            [args.directory],
            recursive=not args.no_recursive,
            progress_callback=scan_progress,
        )
        if not args.as_json:
            print()

        if not records:
            if args.as_json:
                print(json.dumps({
                    "scanned": 0,
                    "exact_groups": [],
                    "visual_groups": [],
                    "potential_saved_bytes": 0,
                }))
            else:
                print("No images found.")
            return

        if not args.as_json:
            print(f"Scanned: {len(records)} images")
            print("Analyzing similarity...")

        exact_groups, visual_groups, _ = scanner.analyze_similarity(
            records,
            exact_only=args.exact_only,
            sim_threshold=args.threshold,
        )

    saved_bytes = _calculate_unique_recoverable(exact_groups, visual_groups)

    if args.as_json:
        print(json.dumps({
            "scanned": len(records),
            "exact_groups": _serialize_groups(exact_groups),
            "visual_groups": _serialize_groups(visual_groups),
            "potential_saved_bytes": saved_bytes,
        }, indent=2))
        return

    print("-" * 50)
    print(f"Exact duplicates: {len(exact_groups)} groups")
    print(f"Visual duplicates/similar: {len(visual_groups)} groups")
    print(f"Potential space saved: {format_size(saved_bytes)}")

    if args.list_groups:
        for kind, groups in (("EXACT", exact_groups), ("VISUAL", visual_groups)):
            for idx, g in enumerate(groups, start=1):
                best, others = rank_group(g)
                print(f"\n[{kind} Group #{idx}]")
                if best:
                    print(f"  KEEP: {best['filepath']}")
                for o in others:
                    print(f"  DUP:  {o['filepath']}")


if __name__ == "__main__":
    main()
