// Checks of the two stream routes of the pass-through Worker, over HTTP.
//
// The Worker runs locally under `wrangler dev`. Its upstream is a recording
// server in front of the hello service of path 1, which runs as a real
// process. The stub API stands at the base address of the Claude API,
// behind the hello service. No check calls the real API, and no check
// needs a key.
//
// The checks read what the Worker answers, when each event arrives, and
// what the upstream and the stub got.

import assert from "node:assert/strict";
import { after, before, test } from "node:test";

import {
  readStream,
  startHelloService,
  startOtherAddress,
  startStubApi,
  startUpstream,
  startWorker,
} from "./harness.js";

// The stub key is plainly not a secret. It goes into the environment of
// the hello service process only, with the address of the stub.
const STUB_KEY = "stub-key-that-is-not-a-secret";
// The gap between two text deltas of the stub. The 20 deltas then have a
// spread of 1,900 ms at the unit, so a call is a valid run of the spec.
const STUB_GAP_MS = 100;
// Every id of the stub's answer holds this marker.
const STUB_MARKER = "STUBMARK";

/** @type {Awaited<ReturnType<typeof startStubApi>>} */
let stub;
/** @type {Awaited<ReturnType<typeof startHelloService>>} */
let hello;
/** @type {Awaited<ReturnType<typeof startUpstream>>} */
let upstream;
/** @type {Awaited<ReturnType<typeof startOtherAddress>>} */
let other;
/** @type {Awaited<ReturnType<typeof startWorker>>} */
let worker;

before(async () => {
  stub = await startStubApi(STUB_GAP_MS);
  hello = await startHelloService({ ANTHROPIC_BASE_URL: stub.url, ANTHROPIC_API_KEY: STUB_KEY });
  upstream = await startUpstream(hello.url);
  other = await startOtherAddress();
  worker = await startWorker(upstream.url);
});

after(async () => {
  await worker?.stop();
  await other?.stop();
  await upstream?.stop();
  await hello?.stop();
  await stub?.stop();
});

/** The milliseconds between each two events that follow each other. */
function gapsOf(events) {
  return events.slice(1).map((event, index) => event.atMs - events[index].atMs);
}

test("GET /stream/timed passes through event by event, with the status and the headers of the upstream", async () => {
  const upstreamBefore = upstream.requests.length;
  const stubBefore = (await stub.requests()).length;

  const answer = await readStream(`${worker.url}/stream/timed`);

  assert.equal(answer.status, 200);
  assert.match(answer.headers["content-type"] ?? "", /^text\/event-stream/);
  assert.equal(answer.headers["cache-control"], "no-store");
  // The Worker changes no event: the body is the body of the upstream.
  assert.deepEqual(answer.body, upstream.lastBody());
  assert.deepEqual(answer.names(), [...Array(20).fill("tick"), "end"]);
  const ticks = answer.named("tick");
  assert.deepEqual(
    ticks.map((tick) => tick.data.i),
    Array.from({ length: 20 }, (_, index) => index + 1),
  );

  // The two rules of the spec for a stream that is not buffered: the
  // spread at the client, and the gaps between the ticks.
  const spread = ticks.at(-1).atMs - ticks[0].atMs;
  assert.ok(spread >= 3800, `the spread of the ticks at the client was ${spread} ms`);
  const gaps = gapsOf(ticks);
  const longGaps = gaps.filter((gap) => gap >= 100).length;
  assert.ok(longGaps >= 15, `only ${longGaps} of the 19 gaps were 100 ms or more: ${gaps}`);

  // The wait ends with the headers of the upstream answer, and not with
  // the end of its body. The body takes 4,750 ms.
  const waited = Number(answer.headers["x-upstream-ms"]);
  assert.match(String(answer.headers["x-upstream-ms"] ?? ""), /^\d+$/);
  assert.ok(waited < 2000, `x-upstream-ms was ${waited}`);

  assert.equal(upstream.requests.length, upstreamBefore + 1);
  assert.equal(upstream.requests.at(-1)?.method, "GET");
  assert.equal(upstream.requests.at(-1)?.url, "/stream/timed");
  assert.equal((await stub.requests()).length, stubBefore, "the timed stream made a request to the stub");
});

test("GET /stream/claude passes through event by event, against the stub", async () => {
  const upstreamBefore = upstream.requests.length;
  const stubBefore = (await stub.requests()).length;

  const answer = await readStream(`${worker.url}/stream/claude`);

  assert.equal(answer.status, 200);
  assert.match(answer.headers["content-type"] ?? "", /^text\/event-stream/);
  assert.equal(answer.headers["cache-control"], "no-store");
  assert.deepEqual(answer.body, upstream.lastBody());
  assert.deepEqual(answer.names(), [...Array(20).fill("delta"), "end"]);

  // The text of the stub arrives in order: the count from "one" to "sixty".
  const deltas = answer.named("delta");
  const lines = deltas
    .map((delta) => delta.data.text)
    .join("")
    .trim()
    .split("\n");
  assert.equal(lines.length, 60);
  assert.equal(lines[0], "one");
  assert.equal(lines.at(-1), "sixty");
  const end = answer.named("end")[0].data;
  assert.equal(end.stop_reason, "end_turn");
  assert.equal(end.deltas, 20);
  assert.equal(end.client, "sdk");

  // The deltas arrive spread out and not together. The first rule is the
  // rule of the spec: the spread at the client is 50% or more of the
  // spread at the unit, in a valid run.
  const spreadAtUnit = deltas.at(-1).data.unit_ms;
  const spreadAtClient = deltas.at(-1).atMs - deltas[0].atMs;
  assert.ok(spreadAtUnit >= 500, `the spread at the unit was ${spreadAtUnit} ms`);
  assert.ok(
    spreadAtClient >= 0.5 * spreadAtUnit,
    `the spread was ${spreadAtClient} ms at the client and ${spreadAtUnit} ms at the unit`,
  );
  const gaps = gapsOf(deltas);
  const longGaps = gaps.filter((gap) => gap >= STUB_GAP_MS / 2).length;
  assert.ok(longGaps >= 15, `only ${longGaps} of the 19 gaps were ${STUB_GAP_MS / 2} ms or more: ${gaps}`);

  assert.match(String(answer.headers["x-upstream-ms"] ?? ""), /^\d+$/);
  // Nothing of the stub's answer but the events reaches the caller.
  assert.ok(!answer.body.includes(STUB_MARKER));
  assert.ok(!JSON.stringify(answer.headers).includes(STUB_MARKER));

  // One request of the caller is one upstream request and one call.
  assert.equal(upstream.requests.length, upstreamBefore + 1);
  assert.equal(upstream.requests.at(-1)?.url, "/stream/claude");
  assert.equal((await stub.requests()).length, stubBefore + 1);
});

test("the upstream request of a stream route carries the Accept header, and no other part of the request", async () => {
  const stubBefore = (await stub.requests()).length;

  const answer = await readStream(`${worker.url}/stream/claude`, {
    accept: "text/event-stream",
    authorization: "Bearer not-a-real-token",
    "x-api-key": "not-a-real-key",
    "anthropic-beta": "anything",
    "x-model": "claude-opus-5-5",
    "x-max-tokens": "9000",
    "x-forwarded-host": new URL(other.url).host,
    cookie: "session=not-a-real-session",
  });

  assert.equal(answer.status, 200);
  const got = upstream.requests.at(-1)?.headers ?? {};
  assert.equal(got.accept, "text/event-stream");
  assert.equal(got.host, new URL(upstream.url).host);
  for (const name of [
    "authorization",
    "x-api-key",
    "anthropic-beta",
    "x-model",
    "x-max-tokens",
    "x-forwarded-host",
    "cookie",
  ]) {
    assert.equal(got[name], undefined, `the upstream request carried ${name}`);
  }
  // The call to the stub is still the fixed request of the spec: the
  // headers of the caller changed no model and no cap.
  const stubAfter = await stub.requests();
  assert.equal(stubAfter.length, stubBefore + 1);
  assert.equal(stubAfter.at(-1).body.model, "claude-haiku-5-5");
  assert.equal(stubAfter.at(-1).body.max_tokens, 400);
  assert.equal(other.requests.length, 0);
});

/** Send one request that the Worker must refuse, and check that no unit behind it got a request. */
async function assertRefused(pathAndQuery, init = {}) {
  const upstreamBefore = upstream.requests.length;
  const otherBefore = other.requests.length;
  const stubBefore = (await stub.requests()).length;

  const answer = await fetch(worker.url + pathAndQuery, init);
  await answer.arrayBuffer();

  const what = `${init.method ?? "GET"} ${pathAndQuery}`;
  assert.equal(answer.status, 404, what);
  assert.equal(answer.headers.get("x-upstream-ms"), null, what);
  assert.equal(upstream.requests.length, upstreamBefore, `${what} made an upstream request`);
  assert.equal(other.requests.length, otherBefore, `${what} reached the other address`);
  assert.equal((await stub.requests()).length, stubBefore, `${what} made a request to the stub`);
}

test("a path beside the three routes gets HTTP 404, and the Worker makes no upstream request", async () => {
  for (const path of [
    "/stream",
    "/stream/",
    "/stream/timed/",
    "/stream/claude/",
    "/stream/claude/more",
    "/stream/other",
    "/STREAM/TIMED",
    "/Stream/Claude",
    "//stream/claude",
    "/stream/timed.json",
    "/hello/stream/timed",
    "/v1/messages",
  ]) {
    await assertRefused(path);
  }
});

test("another method on a stream route gets HTTP 404, and the Worker makes no upstream request", async () => {
  for (const route of ["/stream/timed", "/stream/claude"]) {
    for (const method of ["POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]) {
      await assertRefused(route, { method });
    }
  }
  // A body that names another prompt, model and cap changes nothing.
  await assertRefused("/stream/claude", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      model: "claude-opus-5-5",
      max_tokens: 9000,
      messages: [{ role: "user", content: "another prompt" }],
    }),
  });
});

test("a query string on a stream route gets HTTP 404, and the Worker makes no upstream request", async () => {
  const otherAddress = encodeURIComponent(other.url);
  for (const pathAndQuery of [
    "/stream/timed?ticks=2000",
    "/stream/timed?x",
    "/stream/claude?model=claude-opus-5-5",
    "/stream/claude?max_tokens=9000",
    "/stream/claude?prompt=another",
    `/stream/claude?upstream=${otherAddress}`,
    `/stream/claude?${otherAddress}`,
  ]) {
    await assertRefused(pathAndQuery);
  }
});

test("an error answer of the upstream on a stream route comes back unchanged, with no retry", async () => {
  const upstreamBefore = upstream.requests.length;
  upstream.answerNextWith({
    status: 503,
    headers: { "content-type": "application/json" },
    body: '{"error":"no-key"}',
  });

  const answer = await fetch(`${worker.url}/stream/claude`);
  const body = await answer.text();

  assert.equal(answer.status, 503);
  assert.equal(body, '{"error":"no-key"}');
  assert.equal(answer.headers.get("content-type"), "application/json");
  assert.match(answer.headers.get("x-upstream-ms") ?? "", /^\d+$/);
  assert.equal(upstream.requests.length, upstreamBefore + 1);
});
