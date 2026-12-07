// The local units that the checks of the pass-through Worker need.
//
// Each unit is a real process or a real HTTP server on the loopback
// address. The checks read only what the Worker answers over HTTP, and
// what an upstream server got.

import { spawn } from "node:child_process";
import { once } from "node:events";
import http from "node:http";
import net from "node:net";
import path from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const WORKER_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const HELLO_RENDER_DIR = path.resolve(WORKER_DIR, "..", "hello-render");
const STUB_API_DIR = path.resolve(WORKER_DIR, "..", "stub-claude-api");
const START_TIMEOUT_MS = 90_000;
const STOP_TIMEOUT_MS = 10_000;

// The environment of a local unit: the environment of the test process with
// no setting of the Anthropic SDK. A key or a base address from the owner's
// shell must not reach a unit, so no check can call the real API.
function unitEnv(extra = {}) {
  const env = { ...process.env };
  for (const name of Object.keys(env)) {
    if (name.startsWith("ANTHROPIC_")) delete env[name];
  }
  return { ...env, ...extra };
}

async function freePort() {
  const server = net.createServer();
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const { port } = server.address();
  server.close();
  await once(server, "close");
  return port;
}

async function listen(server) {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  return `http://127.0.0.1:${server.address().port}`;
}

async function closeServer(server) {
  server.closeAllConnections();
  server.close();
  await once(server, "close");
}

// Start a command in its own process group, so that `stop` reaches every
// process that the command starts.
function startProcess(command, args, options) {
  const child = spawn(command, args, {
    ...options,
    detached: true,
    stdio: ["ignore", "pipe", "pipe"],
  });
  let output = "";
  child.stdout.on("data", (chunk) => (output += chunk));
  child.stderr.on("data", (chunk) => (output += chunk));
  // `ended` holds why the process is gone: a failed start, or an exit.
  // It never rejects, so a command that is not installed gives the clear
  // message of `waitUntil`.
  let ended = null;
  const gone = new Promise((resolve) => {
    child.once("error", (error) => resolve((ended = `did not start: ${error.message}`)));
    child.once("exit", (code, signal) => resolve((ended = `stopped with ${signal ?? `code ${code}`}`)));
  });
  const signalGroup = (signal) => {
    try {
      process.kill(-child.pid, signal);
    } catch {
      // The group is gone already.
    }
  };
  return {
    ended: () => ended,
    output: () => output,
    // Stop the whole group. A process of the group can outlive its
    // leader, so the signal goes out when the leader is gone too.
    async stop() {
      if (child.pid === undefined) return;
      signalGroup("SIGTERM");
      const killer = setTimeout(() => signalGroup("SIGKILL"), STOP_TIMEOUT_MS);
      await gone;
      clearTimeout(killer);
    },
  };
}

async function waitUntil(proc, what, ready) {
  const deadline = Date.now() + START_TIMEOUT_MS;
  while (Date.now() < deadline) {
    if (proc.ended() !== null) {
      await proc.stop();
      throw new Error(`${what} ${proc.ended()}:\n${proc.output()}`);
    }
    if (await ready()) return;
    await sleep(100);
  }
  await proc.stop();
  throw new Error(`${what} was not ready in time:\n${proc.output()}`);
}

async function tcpConnects(port) {
  const socket = net.connect(port, "127.0.0.1");
  try {
    await once(socket, "connect");
    return true;
  } catch {
    return false;
  } finally {
    socket.destroy();
  }
}

/**
 * Start the stub API as a real process. It stands at the base address of
 * the Claude API, behind the hello service. `gapMs` is the gap between two
 * text deltas of its recorded stream.
 */
export async function startStubApi(gapMs) {
  const proc = startProcess(
    "uv",
    ["run", "--locked", "python", "stub_api.py", "--port", "0", "--gap-ms", String(gapMs)],
    { cwd: STUB_API_DIR, env: unitEnv() },
  );
  // The stub prints one line when it listens: the port that it got. `uv`
  // can write lines of its own before it, so the wait reads each line.
  /** @type {number | null} */
  let port = null;
  await waitUntil(proc, "the stub API", async () => {
    for (const line of proc.output().split("\n").slice(0, -1)) {
      try {
        const listening = JSON.parse(line);
        if (Number.isInteger(listening?.port)) port = listening.port;
      } catch {
        // The line is not the line of the stub.
      }
    }
    return port !== null;
  });
  const url = `http://127.0.0.1:${port}`;
  return {
    url,
    /** Every request that the stub got, in order. */
    async requests() {
      const answer = await fetch(`${url}/_stub/requests`);
      return (await answer.json()).requests;
    },
    stop: proc.stop,
  };
}

/**
 * Start the hello service of path 1 as a real process.
 * The wait is a plain TCP connect, so it adds nothing to `request_count`.
 *
 * `settings` goes into the environment of the service process only: the
 * address of the stub API and a stub key, for the Claude stream.
 */
export async function startHelloService(settings = {}) {
  const port = await freePort();
  const proc = startProcess("uv", ["run", "--locked", "python", "main.py"], {
    cwd: HELLO_RENDER_DIR,
    env: unitEnv({ ...settings, PORT: String(port), HELLO_BIND_HOST: "127.0.0.1" }),
  });
  await waitUntil(proc, "the hello service", () => tcpConnects(port));
  return { url: `http://127.0.0.1:${port}`, stop: proc.stop };
}

/**
 * Start the upstream address of the Worker: a server that records every
 * request that it gets and then passes it to the hello service. It hands
 * the body on chunk by chunk, so a stream of the hello service reaches the
 * Worker as a stream.
 *
 * `answerNextWith` replaces the answer of the next request, so a check
 * can show the Worker an upstream that is slow, that fails or that
 * redirects.
 */
export async function startUpstream(helloUrl) {
  /** @type {{ method: string, url: string, headers: http.IncomingHttpHeaders }[]} */
  const requests = [];
  /** @type {Buffer | null} */
  let lastBody = null;
  /** @type {{ status: number, headers?: Record<string, string>, body?: string, delayMs?: number } | null} */
  let nextAnswer = null;

  const server = http.createServer(async (req, res) => {
    requests.push({ method: req.method ?? "", url: req.url ?? "", headers: req.headers });
    const scripted = nextAnswer;
    nextAnswer = null;
    if (scripted) {
      if (scripted.delayMs) await sleep(scripted.delayMs);
      lastBody = Buffer.from(scripted.body ?? "");
      res.writeHead(scripted.status, scripted.headers ?? {});
      res.end(lastBody);
      return;
    }
    try {
      const headers = req.headers.accept ? { accept: req.headers.accept } : {};
      const answer = await fetch(helloUrl + req.url, { method: req.method, headers });
      /** @type {Record<string, string>} */
      const relayed = {
        "content-type": answer.headers.get("content-type") ?? "application/octet-stream",
      };
      const cacheControl = answer.headers.get("cache-control");
      if (cacheControl !== null) relayed["cache-control"] = cacheControl;
      res.writeHead(answer.status, relayed);
      const chunks = [];
      for await (const chunk of answer.body ?? []) {
        chunks.push(chunk);
        res.write(chunk);
      }
      lastBody = Buffer.concat(chunks);
      res.end();
    } catch (error) {
      // The hello service gave no answer, or its answer broke. The check
      // then fails on this status or on the short body, and no request
      // hangs.
      lastBody = Buffer.from(`the hello service gave no answer: ${error}`);
      if (!res.headersSent) res.writeHead(502, { "content-type": "text/plain" });
      res.end(lastBody);
    }
  });

  const url = await listen(server);
  return {
    url,
    requests,
    lastBody: () => lastBody,
    answerNextWith(answer) {
      nextAnswer = answer;
    },
    stop: () => closeServer(server),
  };
}

/** Start another address, which no request may ever reach. */
export async function startOtherAddress() {
  const requests = [];
  const server = http.createServer((req, res) => {
    requests.push({ method: req.method, url: req.url });
    res.writeHead(200, { "content-type": "text/plain" });
    res.end("the other address");
  });
  const url = await listen(server);
  return { url, requests, stop: () => closeServer(server) };
}

/**
 * Start the Worker with `wrangler dev`, as a real process. `--var`
 * replaces the fixed upstream of `wrangler.jsonc` with a local one. No
 * request does this: only the one who starts the Worker can.
 */
export async function startWorker(upstreamOrigin) {
  const port = await freePort();
  const inspectorPort = await freePort();
  const proc = startProcess(
    "npx",
    [
      "wrangler",
      "dev",
      "--ip",
      "127.0.0.1",
      "--port",
      String(port),
      "--inspector-port",
      String(inspectorPort),
      "--show-interactive-dev-session=false",
      "--var",
      `UPSTREAM_ORIGIN:${upstreamOrigin}`,
    ],
    { cwd: WORKER_DIR, env: unitEnv({ WRANGLER_SEND_METRICS: "false", CI: "1" }) },
  );
  const url = `http://127.0.0.1:${port}`;
  // The readiness request uses a path that the Worker refuses, so it
  // makes no upstream request.
  await waitUntil(proc, "the Worker", async () => {
    try {
      const answer = await fetch(`${url}/ready`);
      await answer.arrayBuffer();
      return true;
    } catch {
      return false;
    }
  });
  return { url, stop: proc.stop };
}

/**
 * Send one GET request and read the answer as it arrives. Each event of a
 * stream of server-sent events gets the milliseconds from the start of the
 * request to the arrival of its data line.
 *
 * The request asks for no compression and reads the bytes of the socket
 * as they come, so the arrival times are the times at the client.
 */
export async function readStream(url, headers = {}) {
  const startedAt = performance.now();
  const req = http.get(url, { headers, agent: false });
  const [res] = await once(req, "response");
  /** @type {{ name: string, data: any, atMs: number }[]} */
  const events = [];
  const chunks = [];
  // A character of more than one byte can sit in two chunks.
  const decoder = new TextDecoder();
  let pending = "";
  /** @type {string | null} */
  let eventName = null;
  res.on("data", (chunk) => {
    const atMs = performance.now() - startedAt;
    chunks.push(chunk);
    pending += decoder.decode(chunk, { stream: true });
    const lines = pending.split("\n");
    pending = lines.pop() ?? "";
    for (const line of lines) {
      const text = line.replace(/\r$/, "");
      if (text.startsWith("event:")) {
        eventName = text.slice("event:".length).trim();
      } else if (text.startsWith("data:") && eventName !== null) {
        events.push({ name: eventName, data: JSON.parse(text.slice("data:".length)), atMs });
        eventName = null;
      }
    }
  });
  await once(res, "end");
  return {
    status: res.statusCode,
    headers: res.headers,
    body: Buffer.concat(chunks),
    events,
    names: () => events.map((event) => event.name),
    named: (name) => events.filter((event) => event.name === name),
  };
}
