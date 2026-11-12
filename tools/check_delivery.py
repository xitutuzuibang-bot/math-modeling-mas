"""Check a declared delivery bundle, with explicit historical inspection."""
import argparse
import json
from pathlib import Path

if __package__:
    from .quality_gates import check_delivery_manifest
else:
    from quality_gates import check_delivery_manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="Delivery bundle path inside the run")
    parser.add_argument("--root", type=Path, required=True, help="Run root")
    parser.add_argument("--allow-legacy", action="store_true", help="Inspect historical v1–v4 bundles")
    args = parser.parse_args(argv)
    result = check_delivery_manifest(args.root, args.manifest, allow_legacy=args.allow_legacy)
    print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
