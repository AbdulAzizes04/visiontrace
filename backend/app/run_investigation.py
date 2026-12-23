import os
import sys
import argparse
import time

# Ensure backend root is in PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.investigation_engine import investigation_engine
from app.config.investigation_config import (
    validate_config,
    CCTV_VIDEO_PATH,
    SUSPECT_IMAGES,
    OUTPUT_DIRECTORY
)

def main():
    parser = argparse.ArgumentParser(
        description="VisionTrace AI — Automated CCTV Suspect Investigation Pipeline"
    )
    parser.add_argument(
        "--investigation-id",
        type=str,
        default="investigation_001",
        help="Identifier for the investigation run (default: investigation_001)"
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Validate inputs and exit without running video processing"
    )

    args = parser.parse_args()

    print("\n" + "=" * 80)
    print("  VISIONTRACE AI — FORENSIC CCTV AUTOMATED INVESTIGATION SYSTEM")
    print("  Version: 2.2.0 | Deep Re-ID & Multi-Suspect Tracking Pipeline")
    print("=" * 80 + "\n")

    try:
        print("[*] Validating configured inputs in investigation_config.py...")
        cfg = validate_config()
        print(f"    [+] CCTV Video Source : {cfg['video_path']}")
        print(f"    [+] Configured Suspects: {len(cfg['suspects'])} target profile(s)")
        for s in cfg['suspects']:
            print(f"        - {s['suspect_id']} ({s['name']}): {len(s['image_paths'])} reference photo(s)")
        output_path = cfg.get('output_dir', cfg.get('output_directory', OUTPUT_DIRECTORY))
        print(f"    [+] Output Root Path   : {output_path}\n")

        if args.check_only:
            print("[✓] All configured inputs exist and are valid. Ready for automated execution.")
            sys.exit(0)

        # Run automated investigation
        engine = investigation_engine
        engine.investigation_id = args.investigation_id

        print(f"[*] Launching automated investigation: '{args.investigation_id}'...\n")
        start_time = time.time()
        summary = engine.run_investigation()
        total_time = time.time() - start_time

        print("\n" + "=" * 80)
        print("  INVESTIGATION COMPLETE — FORENSIC SUMMARY")
        print("=" * 80)
        print(f"  Investigation ID       : {summary['investigation_id']}")
        print(f"  Execution Time         : {total_time:.2f} seconds")
        print(f"  Frames Analyzed        : {summary['metrics']['frames_processed']}")
        print(f"  Confirmed Tracks       : {summary['metrics']['confirmed_tracks_count']}")
        print(f"  Timeline Events        : {summary['metrics']['activity_events_count']}")
        print(f"  Evidence Snapshots     : {summary['metrics']['evidence_items_count']}")
        print("\n  SUSPECT IDENTIFICATION RANKINGS:")
        for sid, rankings in summary['suspect_rankings'].items():
            top = rankings[0] if rankings else None
            if top:
                print(f"    Target {sid:12s} -> Top Lead: Track #{top['tracker_id']} (Sim: {top['similarity_score']:.3f}, Window: {top['time_window']})")
            else:
                print(f"    Target {sid:12s} -> No candidate tracks identified")

        print("\n  GENERATED ARTIFACTS:")
        print(f"    Consolidated PDF Report: {summary['generated_reports']['consolidated_pdf']}")
        for sid, pdf_p in summary['generated_reports']['suspect_pdfs'].items():
            print(f"    Suspect {sid} Dossier : {pdf_p}")

        print("=" * 80 + "\n")
        sys.exit(0)

    except FileNotFoundError as fnf_err:
        print(f"\n[!] CONFIGURATION ERROR: {fnf_err}", file=sys.stderr)
        print("    Please check backend/app/config/investigation_config.py and ensure all configured file paths exist.\n", file=sys.stderr)
        sys.exit(1)
    except Exception as err:
        print(f"\n[!] PIPELINE EXECUTION FAILED: {err}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
