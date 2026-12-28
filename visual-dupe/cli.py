import argparse
import sys
import os
from core.scanner import Scanner
import logging

logging.basicConfig(level=logging.ERROR) # Only show errors and our print statements

def format_size(size_bytes):
    return f"{size_bytes / (1024*1024):.2f} MB"

def main():
    parser = argparse.ArgumentParser(description="Visual Dupe CLI - Find visually similar images")
    parser.add_argument("directory", help="Directory to scan")
    parser.add_argument("--threshold", type=float, default=85.0, help="Similarity threshold (0-100)")
    parser.add_argument("--exact-only", action="store_true", help="Only find exact duplicates")
    
    args = parser.parse_args()
    
    if not os.path.isdir(args.directory):
        print(f"Error: {args.directory} is not a valid directory.")
        sys.exit(1)
        
    print(f"Scanning directory: {args.directory}")
    print(f"Similarity threshold: {args.threshold}%")
    print("-" * 50)
    
    scanner = Scanner()
    
    def scan_progress(curr, tot, msg):
        # Overwrite current line for progress
        print(f"\rScanning... {curr}/{tot} images processed", end="", flush=True)
        
    records = scanner.scan_directories([args.directory], progress_callback=scan_progress)
    print() # New line after progress
    
    if not records:
        print("No images found.")
        sys.exit(0)
        
    print(f"Scanned: {len(records)} images")
    print("Analyzing similarity...")
    
    exact_groups, similar_groups, _ = scanner.analyze_similarity(
        records, 
        exact_only=args.exact_only, 
        sim_threshold=args.threshold
    )
    
    print("-" * 50)
    print(f"Exact duplicates: {len(exact_groups)} groups")
    print(f"Visual duplicates/similar: {len(similar_groups)} groups")
    
    # Calculate potential space saved
    saved = 0
    for g in exact_groups + similar_groups:
        total = sum(r.get('file_size', 0) for r in g)
        best = max(g, key=lambda x: x.get('file_size', 0)) # simplified for CLI
        saved += (total - best.get('file_size', 0))
        
    print(f"Potential space saved: {format_size(saved)}")
    
if __name__ == "__main__":
    main()
