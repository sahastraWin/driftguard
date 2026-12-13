import shutil
from pathlib import Path

import pytest

from driftguard.config import Settings
from driftguard.spark import local_session

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def spark():
    session = local_session()
    yield session
    session.stop()


@pytest.fixture
def settings(tmp_path):
    """A private copy of everything, so tests never touch your real data."""
    shutil.copytree(ROOT / "contracts", tmp_path / "contracts")
    (tmp_path / "landing").mkdir()
    return Settings(str(tmp_path / "landing"), str(tmp_path / "lake"),
                    str(tmp_path / "contracts"), str(tmp_path / "out"))
