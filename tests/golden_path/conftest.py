import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness"))

from harness import Harness

SAMPLE = Path(__file__).resolve().parent / "sample"


@pytest.fixture(scope="session")
def harness():
    """A cluster for this run. Set KEEP_CLUSTER=1 to look around in it afterwards."""
    harness = Harness("golden-path")
    try:
        harness.create()
        yield harness
    finally:
        if not os.environ.get("KEEP_CLUSTER"):
            harness.delete()
