import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """테스트가 실제 data/ 를 건드리지 않게 한다."""
    from app import config
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    return tmp_path / "data"


SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "운영체제_프로세스와_스레드.md"
