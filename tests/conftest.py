import os
from pathlib import Path

import pytest

os.environ.setdefault("RAIL_REGION", "tamilnadu")      # the statewide tests check known Tamil Nadu trains
READY = (Path(__file__).resolve().parents[1] / "data" / "tamilnadu" / "trains.json.gz").exists()
collect_ignore = [] if READY else ["test_tamilnadu.py", "test_web.py", "test_live.py", "test_monitor.py"]


def pytest_report_header(config):
    return None if READY else "Tamil Nadu tests skipped: run  python scripts/setup_data.py  first"
