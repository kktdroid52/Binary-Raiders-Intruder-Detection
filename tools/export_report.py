"""Export the alert log to Excel.   python -m tools.export_report --help"""
import argparse
import sys
from datetime import date

import config
from src.monitor import BLOCKED, ENTERED, EXITED, LOITERING
from src.report import ReportError, export_report

KINDS = [ENTERED, EXITED, LOITERING, BLOCKED]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export alerts to an Excel report")
    parser.add_argument("--log", default=str(config.LOG_PATH))
    parser.add_argument("--out-dir", default=str(config.REPORT_DIR))
    parser.add_argument("--from", dest="start", type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--to", dest="end", type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--types", nargs="+", choices=KINDS, help="event types to include")
    args = parser.parse_args(argv)
    try:
        path = export_report(args.log, args.out_dir, args.start, args.end, args.types)
    except ReportError as error:
        print(f"[REPORT] {error}")
        return 1
    print(f"[REPORT] Saved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
