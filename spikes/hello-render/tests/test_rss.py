"""Checks of the reader of the resident memory.

The reader takes the path of the `statm` file and the page size, so these
checks do not depend on the operating system of the laptop.
"""

import resource
from pathlib import Path

import pytest

from rss import read_rss_bytes


# The fields of `statm` count pages: size, resident, shared, text, lib, data,
# dt. This line holds 5,120 resident pages.
STATM_LINE = "24601 5120 1300 2 0 9000 0\n"


@pytest.mark.parametrize(
    ("page_size", "expected_bytes"),
    [(4096, 20_971_520), (16384, 83_886_080)],
)
def test_resident_memory_is_the_second_field_of_statm_in_bytes(
    tmp_path: Path, page_size: int, expected_bytes: int
) -> None:
    statm = tmp_path / "statm"
    statm.write_text(STATM_LINE)

    assert read_rss_bytes(statm, page_size=page_size) == expected_bytes


def test_the_page_size_of_the_runtime_is_the_default(tmp_path: Path) -> None:
    statm = tmp_path / "statm"
    statm.write_text(STATM_LINE)

    assert read_rss_bytes(statm) == 5120 * resource.getpagesize()


def test_a_runtime_with_no_statm_file_gives_none(tmp_path: Path) -> None:
    assert read_rss_bytes(tmp_path / "no-such-file", page_size=4096) is None


def test_a_statm_file_that_cannot_be_parsed_gives_none(tmp_path: Path) -> None:
    statm = tmp_path / "statm"
    statm.write_text("not a statm line\n")

    assert read_rss_bytes(statm, page_size=4096) is None
