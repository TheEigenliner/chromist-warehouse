"""What the checks of the Worker share: one work copy of its folder."""

from pathlib import Path

import pytest

from workcopy import make_work_copy


@pytest.fixture(scope="session")
def work_copy(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Give one work copy of the Worker's folder, with its tools installed."""
    return make_work_copy(tmp_path_factory.mktemp("work") / "hello-python-worker")
