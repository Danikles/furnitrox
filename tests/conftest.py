import shutil
from pathlib import Path

import pytest

from furnitrox.workspace import Workspace

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "sample-flat"


@pytest.fixture
def ws(tmp_path) -> Workspace:
    """A private copy of the sample flat."""
    shutil.copytree(SAMPLE, tmp_path / "flat")
    return Workspace(tmp_path / "flat")
