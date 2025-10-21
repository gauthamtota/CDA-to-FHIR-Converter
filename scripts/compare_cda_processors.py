import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from utils.cda_processor import CDAProcessor
from utils.cda_processor_legacy import CDAProcessor as LegacyCDAProcessor


def parse_args():
    parser = argparse.ArgumentParser(description="Compare legacy vs new CDA processor output")
    parser.add_argument(
        "input",
        nargs="?",
        default=str(ROOT_DIR / 'tests' / 'data' / 'sample_cda.xml'),
        help="Path to CDA XML file (defaults to tests/data/sample_cda.xml)",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    sample_path = Path(args.input).expanduser().resolve()
    if not sample_path.exists():
        raise SystemExit(f"Synthetic CDA file not found at {sample_path}")

    legacy_processor = LegacyCDAProcessor()
    new_processor = CDAProcessor()

    legacy_result = legacy_processor.process_cda_file(sample_path)
    new_result = new_processor.process_cda_file(str(sample_path))

    print("=== Legacy Processor Output ===")
    print(json.dumps(legacy_result, indent=2))
    print("\n=== New Processor Output ===")
    print(json.dumps(new_result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
