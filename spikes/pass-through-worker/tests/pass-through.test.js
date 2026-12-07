// Checks of the pass-through Worker at its one seam: HTTP.
//
// The Worker runs locally under `wrangler dev`. Its upstream address is a
// recording server in front of the hello service of path 1, which runs as
// a real process. The checks read what the Worker answers and what the
// upstream address got.

import assert from "node:assert/strict";
import { after, before, test } from "node:test";

import { startHelloService, startOtherAddress, startUpstream, startWorker } from "./harness.js";

/** @type {Awaited<ReturnType<typeof startHelloService>>} */
let hello;
/** @type {Awaited<ReturnType<typeof startUpstream>>} */
let upstream;
/** @type {Awaited<ReturnType<typeof startOtherAddress>>} */
let other;
/** @type {Awaited<ReturnType<typeof startWorker>>} */
let worker;

before(async () => {
  hello = await startHelloService();
  upstream = await startUpstream(hello.url);
  other = await startOtherAddress();
  worker = await startWorker(`${upstream.url}/hello`);
});

after(async () => {
  await worker?.stop();
  await other?.stop();
  await upstream?.stop();
  await hello?.stop();
});

test("GET /hello gives the status and the body of the hello service, unchanged", async () => {
  const requestsBefore = upstream.requests.length;

  const answer = await fetch(`${worker.url}/hello`);
  const body = Buffer.from(await answer.arrayBuffer());

  assert.equal(answer.status, 200);
  assert.deepEqual(body, upstream.lastBody());
  const helloAnswer = JSON.parse(body.toString());
  assert.equal(helloAnswer.path, "render");
  assert.equal(typeof helloAnswer.instance_id, "string");
  assert.equal(typeof helloAnswer.request_count, "number");
  assert.equal(answer.headers.get("content-type"), "application/json");

  assert.equal(upstream.requests.length, requestsBefore + 1);
  assert.equal(upstream.requests.at(-1)?.method, "GET");
  assert.equal(upstream.requests.at(-1)?.url, "/hello");
});

test("the answer carries x-upstream-ms: the milliseconds that the Worker waited", async () => {
  const quick = await fetch(`${worker.url}/hello`);
  await quick.arrayBuffer();
  assert.match(quick.headers.get("x-upstream-ms") ?? "", /^\d+$/);

  upstream.answerNextWith({ status: 200, body: "slow", delayMs: 400 });
  const slow = await fetch(`${worker.url}/hello`);
  await slow.arrayBuffer();
  const waited = Number(slow.headers.get("x-upstream-ms"));
  assert.ok(waited >= 390 && waited < 5000, `x-upstream-ms was ${waited}`);
});

/** Send one request that the Worker must refuse, and check that it made no upstream request. */
async function assertRefused(pathAndQuery, init = {}) {
  const upstreamBefore = upstream.requests.length;
  const otherBefore = other.requests.length;

  const answer = await fetch(worker.url + pathAndQuery, init);
  await answer.arrayBuffer();

  const what = `${init.method ?? "GET"} ${pathAndQuery}`;
  assert.equal(answer.status, 404, what);
  assert.equal(answer.headers.get("x-upstream-ms"), null, what);
  assert.equal(upstream.requests.length, upstreamBefore, `${what} made an upstream request`);
  assert.equal(other.requests.length, otherBefore, `${what} reached the other address`);
}

test("another path gets HTTP 404, and the Worker makes no upstream request", async () => {
  for (const path of ["/", "/other", "/hello/", "/hello/more", "/HELLO", "//hello", "/hello.json"]) {
    await assertRefused(path);
  }
});

test("another method gets HTTP 404, and the Worker makes no upstream request", async () => {
  for (const method of ["POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]) {
    await assertRefused("/hello", { method });
  }
});

test("a request that names another upstream address gets HTTP 404, and no address gets a request", async () => {
  const named = encodeURIComponent(`${other.url}/hello`);
  for (const pathAndQuery of [
    `/hello?upstream=${named}`,
    `/hello?url=${named}`,
    `/hello?${named}`,
    `/${other.url}/hello`,
    `/hello/${named}`,
  ]) {
    await assertRefused(pathAndQuery);
  }
});

test("the upstream request carries the Accept header of the request, and no other part of it", async () => {
  const answer = await fetch(`${worker.url}/hello`, {
    headers: {
      accept: "application/json",
      authorization: "Bearer not-a-real-token",
      cookie: "session=not-a-real-session",
      "x-forwarded-host": new URL(other.url).host,
      "x-upstream-url": `${other.url}/hello`,
      forwarded: `host=${new URL(other.url).host}`,
      "x-custom": "anything",
    },
  });
  await answer.arrayBuffer();

  assert.equal(answer.status, 200);
  const got = upstream.requests.at(-1)?.headers ?? {};
  assert.equal(got.accept, "application/json");
  assert.equal(got.host, new URL(upstream.url).host);
  for (const name of ["authorization", "cookie", "x-forwarded-host", "x-upstream-url", "forwarded", "x-custom"]) {
    assert.equal(got[name], undefined, `the upstream request carried ${name}`);
  }
  assert.equal(other.requests.length, 0);
});

test("an error answer of the upstream address comes back unchanged, with no retry", async () => {
  const requestsBefore = upstream.requests.length;
  upstream.answerNextWith({
    status: 503,
    headers: { "content-type": "text/html" },
    body: "<html>the service is starting</html>",
  });

  const answer = await fetch(`${worker.url}/hello`);
  const body = await answer.text();

  assert.equal(answer.status, 503);
  assert.equal(body, "<html>the service is starting</html>");
  assert.equal(answer.headers.get("content-type"), "text/html");
  assert.match(answer.headers.get("x-upstream-ms") ?? "", /^\d+$/);
  assert.equal(upstream.requests.length, requestsBefore + 1);
});

test("a redirect of the upstream address comes back unchanged, and the Worker does not follow it", async () => {
  const requestsBefore = upstream.requests.length;
  upstream.answerNextWith({ status: 302, headers: { location: `${other.url}/hello` } });

  const answer = await fetch(`${worker.url}/hello`, { redirect: "manual" });
  await answer.arrayBuffer();

  assert.equal(answer.status, 302);
  assert.equal(answer.headers.get("location"), `${other.url}/hello`);
  assert.equal(upstream.requests.length, requestsBefore + 1);
  assert.equal(other.requests.length, 0);
});
