import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness"))

from harness import Harness


@pytest.fixture(scope="session")
def empty_cluster():
    """Two nodes with nothing on them. Set KEEP_CLUSTER=1 to look around in it afterwards."""
    harness = Harness("bootstrap")
    try:
        harness.start()
        yield harness
    finally:
        if not os.environ.get("KEEP_CLUSTER"):
            harness.delete()
