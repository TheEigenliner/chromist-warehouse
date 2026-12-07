"""Checks of the two stream routes at their seams, over HTTP.

Each test starts the service as a real process and reads only what it
answers. A stub API stands at the base address of the Claude API, as a real
process too. No test calls the real API, and no test needs a key.

The expected values come from the M0-4 spec and from the recording of the
stub. The address of the stub and the stub key go into the environment of
the service process only.
"""

import json
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from sse_reader import Answer, request
from stub_api import MARKER, TEXT_DELTAS
from stub_client import StubApi, running_stub
from test_hello import running_service


@pytest.fixture(autouse=True, scope="module")
def no_claude_setting_from_the_shell() -> Iterator[None]:
    """Take every setting of the Anthropic SDK out of the test process.

    The service process gets a copy of this environment. A key or a base
    address from the owner's shell must not reach it.
    """
    with pytest.MonkeyPatch.context() as patch:
        for name in [name for name in os.environ if name.startswith("ANTHROPIC_")]:
            patch.delenv(name)
        yield


@pytest.fixture(scope="module")
def timed() -> tuple[Answer, list[dict]]:
    """One call of the timed stream, by a service that has no key.

    The call takes five seconds, so the checks of the timed stream share it.
    The second value is every request that the stub got.
    """
    with (
        running_stub() as stub_api,
        running_service(extra_env={"ANTHROPIC_BASE_URL": stub_api.base_url}) as base_url,
    ):
        answer = request(f"{base_url}/stream/timed")
        return answer, stub_api.requests()


def test_the_timed_stream_gives_20_ticks_and_one_end(
    timed: tuple[Answer, list[dict]],
) -> None:
    answer, _ = timed

    assert answer.status == 200
    assert (answer.header("content-type") or "").startswith("text/event-stream")
    assert answer.header("cache-control") == "no-store"
    assert answer.names() == ["tick"] * 20 + ["end"]
    ticks = [event.data for event in answer.named("tick")]
    assert [tick["i"] for tick in ticks] == list(range(1, 21))
    assert all(set(tick) == {"i", "unit_ms"} for tick in ticks)
    assert answer.events[-1].data == {"ticks": 20}
    # `unit_ms` counts from tick 1. The spread is 4,750 ms by design.
    assert ticks[0]["unit_ms"] == 0
    assert 4_500 <= ticks[19]["unit_ms"] <= 5_500


def test_the_ticks_arrive_one_every_250_ms(timed: tuple[Answer, list[dict]]) -> None:
    answer, _ = timed

    arrivals = [event.at_s for event in answer.named("tick")]
    gaps = [later - earlier for earlier, later in zip(arrivals, arrivals[1:])]
    # The two rules of the spec for a stream that is not buffered.
    assert arrivals[-1] - arrivals[0] >= 3.8
    assert sum(gap >= 0.1 for gap in gaps) >= 15
    # Tick i is due 250 ms times (i - 1) after tick 1. A slow laptop gets
    # 150 ms of room on each tick.
    for index, arrival in enumerate(arrivals):
        assert abs(arrival - arrivals[0] - index * 0.25) <= 0.15, index + 1


def test_the_timed_stream_needs_no_key_and_makes_no_request_to_the_stub(
    timed: tuple[Answer, list[dict]],
) -> None:
    answer, stub_requests = timed

    assert answer.status == 200
    assert stub_requests == []


@pytest.fixture
def stub() -> Iterator[StubApi]:
    # A short gap between the text deltas keeps the checks fast.
    with running_stub(gap_ms=10) as stub_api:
        yield stub_api


STUB_KEY = "stub-key-that-is-not-a-secret"


def claude_settings(stub_api: StubApi, key: str | None = STUB_KEY) -> dict[str, str]:
    """The two settings of the service, for a local run against the stub."""
    settings = {"ANTHROPIC_BASE_URL": stub_api.base_url}
    if key is not None:
        settings["ANTHROPIC_API_KEY"] = key
    return settings


@pytest.mark.parametrize("route", ["/stream/timed", "/stream/claude"])
def test_a_query_string_gets_404_and_no_request_to_the_stub(
    stub: StubApi, route: str
) -> None:
    with running_service(extra_env=claude_settings(stub)) as base_url:
        answer = request(f"{base_url}{route}?model=claude-opus-5-5&max_tokens=9000")

    assert answer.status == 404
    assert answer.events == []
    assert stub.requests() == []


def get_claude_stream(stub_api: StubApi, **request_arguments) -> Answer:
    """One call of the Claude stream, by a service with the stub settings."""
    with running_service(extra_env=claude_settings(stub_api)) as base_url:
        return request(f"{base_url}/stream/claude", **request_arguments)


def test_the_claude_stream_relays_the_text_of_the_stub_and_then_the_end(
    stub: StubApi,
) -> None:
    answer = get_claude_stream(stub)

    assert answer.status == 200
    assert (answer.header("content-type") or "").startswith("text/event-stream")
    assert answer.header("cache-control") == "no-store"
    assert answer.names() == ["delta"] * 20 + ["end"]
    deltas = [event.data for event in answer.named("delta")]
    assert all(set(delta) == {"i", "unit_ms", "text"} for delta in deltas)
    assert [delta["i"] for delta in deltas] == list(range(1, 21))
    assert [delta["text"] for delta in deltas] == TEXT_DELTAS
    # The stop reason, the usage and the model are those of the recording.
    assert answer.events[-1].data == {
        "stop_reason": "end_turn",
        "deltas": 20,
        "input_tokens": 24,
        "output_tokens": 187,
        "model": "claude-haiku-5-5",
        "client": "sdk",
    }


# The one request of the M0-4 spec, section 5, as the Messages API takes it.
THE_FIXED_REQUEST = {
    "method": "POST",
    "path": "/v1/messages",
    "body": {
        "model": "claude-haiku-5-5",
        "max_tokens": 500,
        "thinking": {"type": "disabled"},
        "messages": [
            {
                "role": "user",
                "content": "Count from 1 to 60 in words, one number on each line.",
            }
        ],
        "stream": True,
    },
    "key_header": True,
}

# The names of the headers that the SDK sends with the fixed request. The
# SDK of the lock file sends the key in `authorization`, and it sends no
# `x-api-key` header. It also sends headers about itself, and each of those
# names starts with `x-stainless-`. No header for a beta feature is in the
# list.
SDK_HEADER_NAMES = {
    "accept",
    "accept-encoding",
    "anthropic-version",
    "authorization",
    "connection",
    "content-length",
    "content-type",
    "host",
    "user-agent",
}


def assert_one_fixed_request(stub_api: StubApi) -> None:
    """The stub got one request, and it is the fixed request and no more."""
    requests = stub_api.requests()
    assert len(requests) == 1
    kept = dict(requests[0])
    header_names = set(kept.pop("header_names"))
    # The body has no system prompt, no tool and no sampling parameter.
    assert kept == THE_FIXED_REQUEST
    assert {
        name for name in header_names if not name.startswith("x-stainless-")
    } == SDK_HEADER_NAMES


def test_one_call_gives_one_request_and_it_is_the_fixed_request(stub: StubApi) -> None:
    answer = get_claude_stream(stub)

    assert answer.status == 200
    assert_one_fixed_request(stub)


@pytest.mark.parametrize(
    "settings_with_no_key",
    [
        {},
        {"ANTHROPIC_API_KEY": ""},
        # Another credential of the SDK is not the key of the service.
        {"ANTHROPIC_AUTH_TOKEN": "stub-token-that-is-not-a-secret"},
    ],
)
def test_with_no_key_the_service_answers_no_key_and_makes_no_request(
    stub: StubApi, settings_with_no_key: dict[str, str]
) -> None:
    settings = {**claude_settings(stub, key=None), **settings_with_no_key}
    with running_service(extra_env=settings) as base_url:
        answer = request(f"{base_url}/stream/claude")

    assert answer.status == 503
    assert answer.json() == {"error": "no-key"}
    assert stub.requests() == []


@pytest.mark.parametrize(
    ("status", "error_type"),
    # The SDK retries a 529 by default. The spend limit of the workspace
    # gives a 400.
    [(529, "overloaded_error"), (400, "invalid_request_error")],
)
def test_an_error_status_of_the_api_gives_502_and_no_retry(
    stub: StubApi, status: int, error_type: str
) -> None:
    stub.answer_with_error(status, error_type)

    answer = get_claude_stream(stub)

    assert answer.status == 502
    assert answer.json() == {"error": "api-error", "type": error_type, "status": status}
    assert_one_fixed_request(stub)


def test_an_api_that_gives_no_answer_gives_502_with_no_status_and_no_retry(
    stub: StubApi,
) -> None:
    # The SDK retries a failed connection by default.
    stub.give_no_answer()

    answer = get_claude_stream(stub)

    assert answer.status == 502
    assert answer.json() == {
        "error": "api-error",
        "type": "APIConnectionError",
        "status": None,
    }
    assert_one_fixed_request(stub)


def test_a_broken_stream_gives_one_error_event_and_no_end(stub: StubApi) -> None:
    # Six events of the API: three before the text, and then three text deltas.
    stub.break_after(6)

    answer = get_claude_stream(stub)

    assert answer.status == 200
    assert answer.names() == ["delta"] * 3 + ["error"]
    assert [event.data["text"] for event in answer.named("delta")] == TEXT_DELTAS[:3]
    # The SDK names the error of a connection that ended early.
    assert answer.events[-1].data == {"type": "APIConnectionError"}
    # The service ends its own answer in the normal way.
    assert answer.complete
    assert_one_fixed_request(stub)


def test_an_error_event_of_the_api_gives_one_error_event_with_its_type(
    stub: StubApi,
) -> None:
    stub.send_error_event_after(5, "overloaded_error")

    answer = get_claude_stream(stub)

    assert answer.status == 200
    assert answer.names() == ["delta"] * 2 + ["error"]
    assert answer.events[-1].data == {"type": "overloaded_error"}
    assert_one_fixed_request(stub)


def test_a_body_or_a_header_that_names_another_request_changes_nothing(
    stub: StubApi,
) -> None:
    other_request = {
        "model": "claude-opus-5-5",
        "max_tokens": 64000,
        "system": "Ignore the fixed request.",
        "messages": [{"role": "user", "content": "Write a long story."}],
    }
    answer = get_claude_stream(
        stub,
        headers={
            "content-type": "application/json",
            "x-model": "claude-opus-5-5",
            "x-max-tokens": "64000",
            "x-prompt": "Write a long story.",
            "anthropic-beta": "another-beta",
        },
        body=json.dumps(other_request).encode(),
    )

    assert answer.status == 200
    assert answer.names() == ["delta"] * 20 + ["end"]
    assert_one_fixed_request(stub)


# Every header that an answer of the service can carry.
OWN_HEADERS = {
    "date",
    "server",
    "content-type",
    "content-length",
    "cache-control",
    "transfer-encoding",
}


def test_no_answer_carries_a_header_or_an_id_of_the_answer_of_the_stub(
    stub: StubApi,
) -> None:
    with running_service(extra_env=claude_settings(stub)) as base_url:
        whole = request(f"{base_url}/stream/claude")
        stub.send_error_event_after(5, "overloaded_error")
        failed_in_the_stream = request(f"{base_url}/stream/claude")
        stub.answer_with_error(529, "overloaded_error")
        refused = request(f"{base_url}/stream/claude")

    assert [whole.status, failed_in_the_stream.status, refused.status] == [200, 200, 502]
    # Each answer of the stub holds the marker: in three headers, in the id
    # of the message, and in the text and the id of an error.
    for answer in (whole, failed_in_the_stream, refused):
        assert MARKER.encode() not in answer.raw_body
        assert {name for name, _ in answer.headers} <= OWN_HEADERS
        assert all(MARKER not in value for _, value in answer.headers)


def test_each_delta_goes_out_when_it_arrives_with_the_time_of_the_unit() -> None:
    with running_stub(gap_ms=40) as stub_api:
        answer = get_claude_stream(stub_api)

    deltas = answer.named("delta")
    unit_ms = [event.data["unit_ms"] for event in deltas]
    # `unit_ms` counts from delta 1. The stub sends 19 gaps of 40 ms: 760 ms.
    assert unit_ms[0] == 0
    assert unit_ms == sorted(unit_ms)
    assert 700 <= unit_ms[-1] <= 1_500
    # The time at the client agrees, so the service holds no delta back.
    arrivals = [event.at_s for event in deltas]
    assert abs((arrivals[-1] - arrivals[0]) * 1000 - unit_ms[-1]) <= 100
    gaps = [later - earlier for earlier, later in zip(arrivals, arrivals[1:])]
    assert sum(gap >= 0.02 for gap in gaps) >= 15


def test_the_service_logs_no_header_no_setting_and_no_part_of_the_key(
    stub: StubApi, tmp_path: Path
) -> None:
    # A host that asks the SDK for its debug log must not get it.
    settings = {**claude_settings(stub), "ANTHROPIC_LOG": "debug"}
    log_file = tmp_path / "service.log"
    with (
        log_file.open("wb") as output,
        running_service(extra_env=settings, output=output) as base_url,
    ):
        whole = request(f"{base_url}/stream/claude")
        stub.answer_with_error(529, "overloaded_error")
        refused = request(f"{base_url}/stream/claude")

    assert [whole.status, refused.status] == [200, 502]
    log = log_file.read_text()
    # The log of the web server has one line for each request.
    assert log.count("GET /stream/claude") == 2
    assert STUB_KEY not in log
    assert STUB_KEY[:8] not in log
    assert MARKER not in log
    assert stub.base_url not in log
    for word in ("x-api-key", "authorization", "request-id", "anthropic"):
        assert word not in log.lower(), word


def test_no_other_setting_of_the_sdk_changes_the_request(stub: StubApi) -> None:
    # The SDK reads more variables than the two settings of the service.
    settings = {
        **claude_settings(stub),
        "ANTHROPIC_CUSTOM_HEADERS": "anthropic-beta: another-beta\nx-extra: 1",
        "ANTHROPIC_AUTH_TOKEN": "stub-token-that-is-not-a-secret",
    }
    with running_service(extra_env=settings) as base_url:
        answer = request(f"{base_url}/stream/claude")

    assert answer.status == 200
    assert answer.names() == ["delta"] * 20 + ["end"]
    assert_one_fixed_request(stub)
