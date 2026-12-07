"""The reader of the resident memory of the service process."""

import os
from pathlib import Path

# Linux gives the memory of the calling process here, in pages. The second
# field is the resident set now, not its peak.
STATM_PATH = Path("/proc/self/statm")


def read_rss_bytes(
    statm_path: Path = STATM_PATH, page_size: int | None = None
) -> int | None:
    """Give the current resident memory in bytes, or `None`.

    `None` means that the runtime cannot report the figure: it has no
    `statm` file, as on macOS, or the file does not have the known form.
    """
    try:
        resident_pages = int(statm_path.read_text().split()[1])
        if page_size is None:
            page_size = os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError):
        return None
    return resident_pages * page_size
