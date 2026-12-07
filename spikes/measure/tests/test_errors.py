"""Checks of what the script does with a response that is not a hello answer.

Each response is recorded, and none stops the script.
"""

import itertools
import time
from pathlib import Path

import pytest
from stubs import (
    FakeInstance,
    Reply,
    closed_address,
    html_reply,
    json_reply,
    quick,
    run,
    stub,
    warm,
)

LOADING_PAGE = "<!doctype html><html><body>The service wakes up.</body></html>"


def test_it_asks_again_until_the_hello_answer_and_holds_both_figures(
    tmp_path: Path,
) -> None:
    waking = FakeInstance("render", wake_s=0.05, upstream_ms="12")

    def play(number: int) -> Reply:
        if number == 1:
            return html_reply(LOADING_PAGE, status=503)
        if number == 2:
            return json_reply({"detail": "Bad Gateway"}, status=502)
        return waking.answer()

    with stub(play) as path_1:
        lines = run(
            tmp_path,
            quick(path_1=path_1.address, retry_every_s=0.1, max_attempts=3),
        )
        asked_at = [at for at, _, _ in path_1.requests]

    # The run is a valid cold run, so the attempts stop after the first one.
    assert [(line["attempt"], line["request"]) for line in lines] == [
        (1, 1),
        (1, 2),
        (1, 3),
    ]
    first, second, answer = lines
    assert (first["status"], first["hello"], first["hello_ms"]) == (503, False, None)
    assert first["first_response_ms"] > 0
    assert (second["status"], second["hello"]) == (502, False)
    assert (answer["status"], answer["hello"]) == (200, True)
    assert (answer["request_count"], answer["x_upstream_ms"]) == (1, 12)
    # It asks again after the interval, not sooner.
    assert asked_at[1] - asked_at[0] >= 0.1
    assert asked_at[2] - asked_at[1] >= 0.1
    # The time until the hello answer starts at the first request of the run:
    # it holds the two intervals before the third request.
    assert answer["hello_ms"] >= 200
    assert answer["hello_ms"] > answer["request_ms"]
    assert answer["uptime_s"] < answer["hello_ms"] / 1000


def test_it_stops_asking_after_the_time_of_the_run_and_goes_on(tmp_path: Path) -> None:
    started = time.monotonic()

    with (
        stub(lambda number: html_reply(LOADING_PAGE)) as path_1,
        stub(warm("python-worker")) as path_2,
    ):
        lines = run(
            tmp_path,
            quick(
                path_1=path_1.address,
                path_2=path_2.address,
                retry_every_s=0.1,
                run_budget_s=0.45,
            ),
        )
        took = time.monotonic() - started
        asked = len(path_1.requests)

    of_path_1 = [line for line in lines if line["path"] == "path-1"]
    # At 0.1 seconds between the requests, 0.45 seconds hold five at most.
    assert 2 <= len(of_path_1) <= 5
    assert asked == len(of_path_1)
    assert [line["request"] for line in of_path_1] == list(range(1, asked + 1))
    assert not any(line["hello"] for line in of_path_1)
    assert all(line["kind"] == "html-page" for line in of_path_1)
    assert took < 1.5
    # The script goes on to path 2.
    assert [line["hello"] for line in lines if line["path"] == "path-2"] == [True]


def test_a_timeout_is_recorded_and_does_not_stop_the_script(tmp_path: Path) -> None:
    def slow(number: int) -> Reply:
        time.sleep(1.0)
        return FakeInstance("render").answer()

    with stub(slow) as path_1, stub(warm("python-worker")) as path_2:
        lines = run(
            tmp_path,
            quick(path_1=path_1.address, path_2=path_2.address, run_budget_s=0.3),
        )

    assert [line["path"] for line in lines] == ["path-1", "path-2"]
    timeout = lines[0]
    assert (timeout["kind"], timeout["status"], timeout["hello"]) == (
        "timeout",
        None,
        False,
    )
    assert timeout["first_response_ms"] is None
    # The stub answers after 1 second, so the script gave up before the answer.
    assert 250 <= timeout["request_ms"] < 1_000
    assert lines[1]["hello"]


def test_a_refused_connection_is_recorded_and_does_not_stop_the_script(
    tmp_path: Path,
) -> None:
    with stub(warm("python-worker")) as path_2:
        lines = run(
            tmp_path,
            quick(
                path_1=closed_address(),
                path_2=path_2.address,
                retry_every_s=0.1,
                run_budget_s=0.25,
                burst=1,
            ),
        )

    refused = [line for line in lines if line["path"] == "path-1"]
    assert len(refused) >= 2
    assert {line["kind"] for line in refused} == {"refused"}
    assert {line["status"] for line in refused} == {None}
    assert refused[-1]["phase"] == "burst"
    assert [line["hello"] for line in lines if line["path"] == "path-2"] == [True, True]


def test_an_error_status_is_recorded(tmp_path: Path) -> None:
    def play(number: int) -> Reply:
        return json_reply({"detail": "Internal Server Error"}, status=500)

    with stub(play) as path_1:
        lines = run(tmp_path, quick(path_1=path_1.address, run_budget_s=0.01))

    assert [(line["status"], line["kind"], line["hello"]) for line in lines] == [
        (500, "error-status", False)
    ]
    assert lines[0]["cf_error"] is None
    assert lines[0]["instance_id"] is None


# The page that a browser gets, cut to the parts that name the error. It
# holds what a real page can hold: an address of the caller and a Ray ID.
CLOUDFLARE_HTML = """<!DOCTYPE html>
<html><head><title>Worker exceeded resource limits | Cloudflare</title></head>
<body><h1><span class="cf-error-type">Error</span>
<span class="cf-error-code">{code}</span></h1>
<p>Your IP: <span>203.0.113.9</span></p>
<p>Ray ID: <strong>8f00ba5eba11ca11</strong></p></body></html>"""


def cloudflare_json(code: int, status: int) -> Reply:
    return json_reply(
        {
            "type": "https://developers.cloudflare.com/support/troubleshooting/",
            "title": f"Error {code}",
            "status": status,
            "error_code": code,
            "cloudflare_error": True,
            "ray_id": "8f00ba5eba11ca11",
            "zone": "example.workers.dev",
        },
        status=status,
    )


@pytest.mark.parametrize(
    ("reply", "kind", "cf_error"),
    [
        (Reply(503, b"error code: 1102"), "error-1102", 1102),
        (html_reply(CLOUDFLARE_HTML.format(code=1102), 503), "error-1102", 1102),
        (
            html_reply("<html><title>Error 1102</title></html>", 503),
            "error-1102",
            1102,
        ),
        (cloudflare_json(1102, 503), "error-1102", 1102),
        (Reply(500, b"error code: 1101"), "cloudflare-error", 1101),
        (html_reply(CLOUDFLARE_HTML.format(code=1101), 500), "cloudflare-error", 1101),
        (cloudflare_json(522, 522), "cloudflare-error", 522),
        (Reply(522, b"error code: 522"), "cloudflare-error", 522),
    ],
)
def test_an_error_page_of_cloudflare_is_recorded_with_its_code(
    tmp_path: Path, reply: Reply, kind: str, cf_error: int
) -> None:
    with stub(lambda number: reply) as path_2:
        lines = run(tmp_path, quick(path_2=path_2.address, run_budget_s=0.01, burst=1))

    assert [(line["phase"], line["kind"], line["cf_error"]) for line in lines] == [
        ("after-idle", kind, cf_error),
        ("burst", kind, cf_error),
    ]
    assert {line["status"] for line in lines} == {reply.status}
    # No part of the page goes into the file.
    text = (tmp_path / "results.jsonl").read_text()
    assert "203.0.113.9" not in text
    assert "8f00ba5eba11ca11" not in text
    assert "workers.dev" not in text


def test_a_page_with_status_200_that_is_no_hello_answer_is_recorded(
    tmp_path: Path,
) -> None:
    with stub(lambda number: html_reply(LOADING_PAGE)) as path_1:
        lines = run(tmp_path, quick(path_1=path_1.address, run_budget_s=0.01))

    assert [(line["status"], line["kind"], line["hello"]) for line in lines] == [
        (200, "html-page", False)
    ]


@pytest.mark.parametrize(
    "body",
    [
        {"message": "hello"},
        ["render"],
        {
            "path": "render",
            "instance_id": "a" * 32,
            "request_count": "1",
            "uptime_s": 0.1,
            "rss_bytes": None,
            "imports": {},
            "python": "3.13.12",
        },
    ],
)
def test_a_json_body_without_the_hello_contract_is_no_hello_answer(
    tmp_path: Path, body: object
) -> None:
    with stub(lambda number: json_reply(body)) as path_1:
        lines = run(tmp_path, quick(path_1=path_1.address, run_budget_s=0.01))

    assert [(line["status"], line["kind"], line["hello"]) for line in lines] == [
        (200, "other-body", False)
    ]


def test_the_hello_answer_of_the_other_path_is_no_hello_answer(tmp_path: Path) -> None:
    # The two addresses are swapped: path 1 gets the Python Worker.
    with stub(warm("python-worker")) as path_1:
        lines = run(tmp_path, quick(path_1=path_1.address, run_budget_s=0.01))

    assert [(line["kind"], line["hello"]) for line in lines] == [("other-body", False)]
    assert lines[0]["request_count"] is None


def test_a_request_of_the_burst_is_not_asked_again(tmp_path: Path) -> None:
    def play(number: int) -> Reply:
        return json_reply({"detail": "Internal Server Error"}, status=500)

    with stub(play) as path_1:
        lines = run(
            tmp_path,
            quick(path_1=path_1.address, run_budget_s=0.2, retry_every_s=0.05, burst=3),
        )

    # The run after the idle time asks again, and the burst does not.
    assert len([line for line in lines if line["phase"] == "after-idle"]) > 1
    assert [line["request"] for line in lines if line["phase"] == "burst"] == [1, 2, 3]


def test_a_failed_tls_handshake_is_recorded_as_such(tmp_path: Path) -> None:
    # The stub speaks plain HTTP, and the script asks it for HTTPS.
    with stub(warm("render")) as path_1:
        address = path_1.address.replace("http://", "https://")
        lines = run(tmp_path, quick(path_1=address, run_budget_s=0.01))

    assert [(line["kind"], line["status"], line["hello"]) for line in lines] == [
        ("tls-error", None, False)
    ]


def test_it_asks_again_every_interval_also_when_a_response_is_slow(
    tmp_path: Path,
) -> None:
    def slow_error(number: int) -> Reply:
        time.sleep(0.15)
        return json_reply({"detail": "Bad Gateway"}, status=502)

    with stub(slow_error) as path_1:
        run(tmp_path, quick(path_1=path_1.address, retry_every_s=0.2, run_budget_s=0.9))
        asked_at = [at for at, _, _ in path_1.requests]

    gaps = [later - sooner for sooner, later in itertools.pairwise(asked_at)]
    assert len(gaps) >= 2
    # The interval counts from request to request: 0.2 seconds, and not
    # 0.15 seconds of response and then 0.2 seconds of wait.
    assert all(0.2 <= gap < 0.3 for gap in gaps), gaps


def test_a_body_that_arrives_too_slowly_is_a_timeout(tmp_path: Path) -> None:
    def drip(number: int) -> Reply:
        reply = FakeInstance("render").answer()
        reply.drip_s = 0.02
        return reply

    with stub(drip) as path_1:
        lines = run(tmp_path, quick(path_1=path_1.address, run_budget_s=0.3))

    # The headers came in time. The body needs about 4 seconds.
    assert [(line["kind"], line["status"], line["hello"]) for line in lines] == [
        ("timeout", 200, False)
    ]
    assert lines[0]["first_response_ms"] is not None
    assert lines[0]["request_ms"] < 1_000


def test_no_time_left_for_a_request_does_not_stop_the_script(tmp_path: Path) -> None:
    def slow(number: int) -> Reply:
        time.sleep(0.2)
        return FakeInstance("render").answer()

    # The time of the run is over before the request starts.
    with stub(slow) as path_1:
        lines = run(tmp_path, quick(path_1=path_1.address, run_budget_s=-0.5, burst=1))

    assert [(line["phase"], line["kind"]) for line in lines] == [
        ("after-idle", "timeout"),
        ("burst", "timeout"),
    ]
