import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _data_dirs():
    """Use the real legacy folders if configured, otherwise the small sample."""
    from pce.settings import get_settings
    s = get_settings()
    if s.exports_dir and Path(s.exports_dir, "SE16_LFA1.txt").is_file():
        return Path(s.exports_dir), Path(s.company_dir)
    return ROOT / "sample_data" / "exports", ROOT / "sample_data" / "company_files"


@pytest.fixture(scope="session")
def dirs():
    e, c = _data_dirs()
    if not (e / "SE16_LFA1.txt").is_file():
        pytest.skip("no legacy data or sample data available")
    return e, c


@pytest.fixture(scope="session")
def ds(dirs):
    from pce.loader import load
    return load(*dirs)
