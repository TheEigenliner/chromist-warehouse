"""Checks of the stub API at its one seam: HTTP.

Each test starts the stub as a real process, as the checks of a unit do.
The expected values are written here by hand, from the streaming page of
the Claude API and from the counting task of the M0-4 spec.
"""

import http.client
import json
from collections.abc import Iterator

import pytest

from sse_reader import Answer, request
from stub_client import StubApi, running_stub

# A request body in the form of the Messages API. The stub does not judge it.
MESSAGES_BODY = {
    "model": "claude-haiku-5-5",
    "max_tokens": 300,
    "stream": True,
    "messages": [{"role": "user", "content": "Count."}],
}


@pytest.fixture
def stub() -> Iterator[StubApi]:
    # A short gap keeps the checks fast. One check sets its own gap.
    with running_stub(gap_ms=5) as stub_api:
        yield stub_api


def post_messages(stub_api: StubApi, headers: dict[str, str] | None = None) -> Answer:
    return request(
        f"{stub_api.base_url}/v1/messages",
        method="POST",
        headers={"content-type": "application/json", **(headers or {})},
        body=json.dumps(MESSAGES_BODY).encode(),
    )


def test_a_messages_request_gets_the_recorded_stream_in_the_documented_order(
    stub: StubApi,
) -> None:
    answer = post_messages(stub)

    assert answer.status == 200
    assert (answer.header("content-type") or "").startswith("text/event-stream")
    assert answer.complete
    names = answer.names()
    assert names[:3] == ["message_start", "content_block_start", "ping"]
    assert names[3:-3] == ["content_block_delta"] * 20
    assert names[-3:] == ["content_block_stop", "message_delta", "message_stop"]
    # Each event names its type in its data too, as the API does.
    assert [event.data["type"] for event in answer.events] == names

    start = answer.events[0].data["message"]
    assert start["role"] == "assistant"
    assert start["content"] == []
    assert start["model"] == "claude-haiku-5-5"
    assert start["stop_reason"] is None
    assert start["usage"] == {"input_tokens": 24, "output_tokens": 1}

    deltas = [event.data for event in answer.named("content_block_delta")]
    assert all(delta["delta"]["type"] == "text_delta" for delta in deltas)
    lines = "".join(delta["delta"]["text"] for delta in deltas).splitlines()
    assert len(lines) == 60
    assert lines[0] == "one"
    assert lines[12] == "thirteen"
    assert lines[20] == "twenty-one"
    assert lines[59] == "sixty"

    message_delta = answer.named("message_delta")[0].data
    assert message_delta["delta"]["stop_reason"] == "end_turn"
    assert message_delta["usage"] == {"output_tokens": 187}


def test_the_text_deltas_arrive_with_a_fixed_gap_after_the_one_ping() -> None:
    with running_stub(gap_ms=50) as stub_api:
        answer = post_messages(stub_api)

    assert answer.names().count("ping") == 1
    arrivals = [event.at_s for event in answer.named("content_block_delta")]
    assert answer.named("ping")[0].at_s <= arrivals[0]
    gaps = [later - earlier for earlier, later in zip(arrivals, arrivals[1:])]
    assert len(gaps) == 19
    # 19 gaps of 50 ms are 950 ms. The bounds leave room for a slow laptop.
    assert all(gap >= 0.030 for gap in gaps)
    assert 0.900 <= arrivals[-1] - arrivals[0] <= 1.900


def test_the_stub_keeps_each_request_and_never_the_value_of_a_key_header(
    stub: StubApi,
) -> None:
    post_messages(stub, headers={"x-api-key": "value-that-must-not-be-kept"})
    post_messages(stub)
    post_messages(stub, headers={"authorization": "Bearer value-that-must-not-be-kept"})

    kept = {"method": "POST", "path": "/v1/messages", "body": MESSAGES_BODY}
    # The names of the headers that the reader of the checks sends.
    names = ["accept-encoding", "content-length", "content-type", "host"]
    assert stub.requests() == [
        {**kept, "key_header": True, "header_names": [*names, "x-api-key"]},
        {**kept, "key_header": False, "header_names": names},
        {**kept, "key_header": True, "header_names": ["accept-encoding", "authorization", *names[1:]]},
    ]
    # The stub keeps the name of each header, and the value of none.
    assert "value-that-must-not-be-kept" not in stub.requests_text()
    assert "application/json" not in stub.requests_text()


ID_HEADERS = ("request-id", "anthropic-organization-id", "anthropic-workspace-id")


def test_the_stub_answers_with_an_error_status_when_told(stub: StubApi) -> None:
    stub.answer_with_error(529, "overloaded_error")

    answer = post_messages(stub)

    assert answer.status == 529
    assert (answer.header("content-type") or "").startswith("application/json")
    body = answer.json()
    assert body["type"] == "error"
    assert body["error"]["type"] == "overloaded_error"
    assert answer.events == []
    # The stub kept the request, and the control call is not a request.
    assert [kept["path"] for kept in stub.requests()] == ["/v1/messages"]


def test_each_answer_carries_ids_with_the_marker_as_the_api_carries_ids(
    stub: StubApi,
) -> None:
    stream = post_messages(stub)
    stub.answer_with_error(400, "invalid_request_error")
    error = post_messages(stub)

    for answer in (stream, error):
        for name in ID_HEADERS:
            assert "STUBMARK" in (answer.header(name) or ""), name
    assert "STUBMARK" in stream.events[0].data["message"]["id"]
    assert "STUBMARK" in error.json()["request_id"]
    assert "STUBMARK" in error.json()["error"]["message"]


def test_a_request_to_another_path_gets_404_and_is_kept(stub: StubApi) -> None:
    answer = request(f"{stub.base_url}/v1/models")

    assert answer.status == 404
    assert answer.json()["error"]["type"] == "not_found_error"
    assert stub.requests() == [
        {
            "method": "GET",
            "path": "/v1/models",
            "body": None,
            "key_header": False,
            "header_names": ["accept-encoding", "host"],
        }
    ]


FIRST_THREE = ["message_start", "content_block_start", "ping"]


def test_the_stub_breaks_its_stream_after_some_events_when_told(stub: StubApi) -> None:
    stub.break_after(6)

    answer = post_messages(stub)

    assert answer.status == 200
    assert answer.names() == FIRST_THREE + ["content_block_delta"] * 3
    # The connection ended in the middle of the body, with no last chunk.
    assert not answer.complete


def test_the_stub_sends_an_error_event_in_its_stream_when_told(stub: StubApi) -> None:
    stub.send_error_event_after(5, "overloaded_error")

    answer = post_messages(stub)

    assert answer.status == 200
    assert answer.names() == FIRST_THREE + ["content_block_delta"] * 2 + ["error"]
    error = answer.events[-1].data
    assert error["type"] == "error"
    assert error["error"]["type"] == "overloaded_error"
    assert "STUBMARK" in error["error"]["message"]
    assert answer.complete


def test_a_reset_forgets_the_requests_and_gives_the_recorded_stream_again(
    stub: StubApi,
) -> None:
    stub.answer_with_error(500, "api_error")
    post_messages(stub)

    stub.reset()

    assert stub.requests() == []
    answer = post_messages(stub)
    assert answer.status == 200
    assert answer.names()[-1] == "message_stop"
    assert len(stub.requests()) == 1


def test_the_stub_closes_the_connection_with_no_answer_when_told(stub: StubApi) -> None:
    stub.give_no_answer()

    with pytest.raises((http.client.RemoteDisconnected, ConnectionError)):
        post_messages(stub)

    # The stub kept the request that it did not answer.
    assert [kept["path"] for kept in stub.requests()] == ["/v1/messages"]
