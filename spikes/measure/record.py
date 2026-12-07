"""The names in a line of the results file.

The script writes them and the summary reads them.
"""

PATH_1 = "path-1"
PATH_2 = "path-2"

# The two phases of a measurement.
AFTER_IDLE = "after-idle"
BURST = "burst"

# The code of Cloudflare for a Worker over its CPU limit or its memory limit.
ERROR_1102 = 1102

# The steps of the stream measurement of M0-4, in the order of a run.
WAKE = "wake"
TIMED = "timed"
TIMED_GZIP = "timed-gzip"
CLAUDE = "claude"
SERIES = "series"

# One run of the stream measurement sends this number of calls to the
# Claude stream at most (M0-4 spec, section 5, "The guard of the spend").
# High-risk value (Money): it is fixed, and no argument and no setting
# changes it. `streams.py` holds the two guards that use it.
CLAUDE_CALL_LIMIT = 140

# What a response of a stream route was. The other kinds are those of M0-3.
STREAM = "stream"
ERROR_EVENT = "error-event"
CUT_SHORT = "cut-short"
NO_KEY = "no-key"
API_ERROR = "api-error"
