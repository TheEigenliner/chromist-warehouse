"""The check of the stream command against the local units of the spike.

It is the row "The script against local units" of "Checks before the
deploy" in the M0-4 spec. The hello service of path 1 and the Python Worker
of path 2 are the real ones, started as processes. The stub API stands at
the base address of the Claude API, so no check calls the real API and no
check needs a key. A test proxy holds a stream back, and the script must
judge that stream as buffered.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from local_units import (
    holding_proxy,
    make_python_worker_copy,
    running_hello_render,
    running_python_worker,
    sync_hello_render,
)
from stream_stubs import of_step, quick, run
from stub_api import INPUT_TOKENS, MARKER, MODEL, OUTPUT_TOKENS, TEXT_DELTAS
from stub_client import StubApi, running_stub

from stream_summary import render_streams, summarize_streams
from streams import main

# What the `end` event of a unit carries when the stub answers.
STUB_END = {
    "stop_reason": "end_turn",
    "deltas": len(TEXT_DELTAS),
    "input_tokens": INPUT_TOKENS,
    "output_tokens": OUTPUT_TOKENS,
    "model": MODEL,
    "client": "sdk",
}
STUB_TEXT_CHARS = sum(len(text) for text in TEXT_DELTAS)


@pytest.fixture(scope="module")
def stub_api() -> Iterator[StubApi]:
    # The stub sends one text delta every 40 ms: a spread of 760 ms.
    with running_stub() as found:
        yield found


@pytest.fixture
def stub(stub_api: StubApi) -> StubApi:
    """The stub, with no kept request and with the recorded stream."""
    stub_api.reset()
    return stub_api


@pytest.fixture(scope="module")
def hello_render(stub_api: StubApi) -> Iterator[str]:
    sync_hello_render()
    with running_hello_render(stub_api.base_url) as address:
        yield address


@pytest.fixture(scope="module")
def python_worker(
    stub_api: StubApi, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[str]:
    work_copy = make_python_worker_copy(
        tmp_path_factory.mktemp("work") / "hello-python-worker"
    )
    with running_python_worker(work_copy, stub_api.base_url) as address:
        yield address


def test_the_command_measures_both_local_units_with_the_stub(
    hello_render: str,
    python_worker: str,
    stub: StubApi,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    results = tmp_path / "results.jsonl"

    code = main(
        ["--path1", hello_render, "--path2", python_worker, "--timed", "1"]
        + ["--gzip", "1", "--claude", "2", "--series", "2", "--results", str(results)]
    )

    assert code == 0
    text = results.read_text()
    lines = [json.loads(row) for row in text.splitlines()]
    assert [(row["step"], row["path"]) for row in lines] == [
        ("wake", "path-1"),
        ("timed", "path-1"),
        ("timed", "path-2"),
        ("timed-gzip", "path-1"),
        ("timed-gzip", "path-2"),
        ("claude", "path-1"),
        ("claude", "path-1"),
        ("claude", "path-2"),
        ("claude", "path-2"),
        ("series", "path-2"),
        ("series", "path-2"),
    ]
    assert lines[0]["hello"] is True

    # Each timed stream: 20 ticks and the end, each tick at its own time.
    for line in lines[1:5]:
        assert (line["status"], line["kind"]) == (200, "stream")
        assert line["content_type"].startswith("text/event-stream")
        assert [found["name"] for found in line["events"]] == ["tick"] * 20 + ["end"]
        ticks = line["events"][:20]
        assert [tick["i"] for tick in ticks] == list(range(1, 21))
        assert 4_500 <= ticks[19]["unit_ms"] <= 5_500
        assert 4_000 <= ticks[19]["client_ms"] <= 5_500
        assert line["end"] == {"ticks": 20}

    # Each call: the deltas of the stub in order, and the usage of the stub.
    calls = lines[5:]
    for line in calls:
        assert (line["status"], line["kind"]) == (200, "stream")
        deltas = [found for found in line["events"] if found["name"] == "delta"]
        assert [delta["i"] for delta in deltas] == list(range(1, len(deltas) + 1))
        assert line["end"] == {**STUB_END, "deltas": len(deltas)}
        assert line["text_chars"] == STUB_TEXT_CHARS
        assert line["first_text_ms"] <= line["end_ms"] <= line["request_ms"]
    # One request of the stub for each call: 2 and 2, and 2 in the series.
    assert len(stub.requests()) == 6

    # The file holds no text of the answer, no id of the stub and no address.
    assert "forty-two" not in text and MARKER not in text
    assert "127.0.0.1" not in text and "localhost" not in text

    printed = capsys.readouterr().out
    assert "Summary of 11 recorded requests" in printed
    assert len(re.findall(r"^    run 1: pass\. ", printed, flags=re.MULTILINE)) == 4
    whole_call = r"^    call \d: passes through\. not buffered: pass"
    passed = re.findall(whole_call, printed, flags=re.MULTILINE)
    assert len(passed) == 4
    assert "the SDK streams: pass (2 of 2 calls end with the client sdk)" in printed
    assert "0 requests got Error 1102 and 0 responses are cut short" in printed
    assert "calls to the Claude stream in this file: 6" in printed
    # 6 calls with 24 input tokens and 187 output tokens each.
    assert "144 input tokens and 1122 output tokens, US$0.000575" in printed


def test_a_stream_that_a_proxy_holds_back_is_judged_as_buffered(
    hello_render: str, stub: StubApi, tmp_path: Path
) -> None:
    with holding_proxy(hello_render) as held:
        # The proxy gives nothing for the 5 seconds of a timed stream.
        counts = {"timed_runs": 1, "gzip_runs": 1, "claude_calls": 10}
        lines = run(tmp_path, quick(path_1=held, stream_budget_s=30.0, **counts))

    summary = summarize_streams(lines)
    path_1 = summary.paths["path-1"]
    # The 20 ticks arrive together: no spread and no gap at the client.
    for held_run in path_1.timed + path_1.gzip:
        assert held_run.verdict == "fail"
        assert held_run.reasons == ["the spread", "the gaps"]
        assert held_run.ticks == 20
        assert held_run.spread_ms < 100
    # Every call is a valid run: the unit saw a spread of about 760 ms.
    assert [call.buffering for call in path_1.calls] == ["fail"] * 10
    assert all(call.unit_spread_ms >= 500 for call in path_1.calls)
    assert all(call.share < 0.5 for call in path_1.calls)
    # The events are whole and in order: only their times are wrong.
    assert [call.through for call in path_1.calls] == ["pass"] * 10
    verdicts = {check.name: check.verdict for check in path_1.checks}
    assert verdicts["the timed stream is not buffered"] == "fail"
    assert verdicts["the timed stream with gzip asked"] == "fail"
    assert verdicts["the Claude stream is not buffered"] == "fail"
    printed = render_streams(summary)
    assert "the Claude stream is not buffered: fail (under 50% in call 1, 2" in printed


def test_the_script_reads_the_failures_of_a_local_unit(
    hello_render: str, stub: StubApi, tmp_path: Path
) -> None:
    def one_call(name: str, address: str) -> dict:
        folder = tmp_path / name
        folder.mkdir()
        (line,) = of_step(run(folder, quick(path_1=address, claude_calls=1)), "claude")
        return line

    # The API refuses the request: HTTP 502 from the unit, with the type
    # and the status of the API.
    stub.answer_with_error(529, "overloaded_error")
    refused = one_call("refused", hello_render)
    # The stream of the API breaks: the unit sends an `error` event.
    stub.break_after(6)
    broken = one_call("broken", hello_render)
    # A unit with no key makes no call.
    stub.reset()
    with running_hello_render(stub.base_url, key=None) as with_no_key:
        closed = one_call("closed", with_no_key)
        asked = stub.requests()

    assert (refused["status"], refused["kind"]) == (502, "api-error")
    assert (refused["error_type"], refused["api_status"]) == ("overloaded_error", 529)
    assert (broken["status"], broken["kind"]) == (200, "error-event")
    assert broken["error_type"] == "APIConnectionError"
    assert broken["end"] is None
    assert (closed["status"], closed["kind"]) == (503, "no-key")
    assert asked == []
    for line in (refused, broken, closed):
        assert MARKER not in json.dumps(line)
