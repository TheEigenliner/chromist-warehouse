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
const START_TIMEOUT_MS = 90_000;
const STOP_TIMEOUT_MS = 10_000;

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
 * Start the hello service of path 1 as a real process.
 * The wait is a plain TCP connect, so it adds nothing to `request_count`.
 */
export async function startHelloService() {
  const port = await freePort();
  const proc = startProcess("uv", ["run", "--locked", "python", "main.py"], {
    cwd: HELLO_RENDER_DIR,
    env: { ...process.env, PORT: String(port), HELLO_BIND_HOST: "127.0.0.1" },
  });
  await waitUntil(proc, "the hello service", () => tcpConnects(port));
  return { url: `http://127.0.0.1:${port}`, stop: proc.stop };
}

/**
 * Start the upstream address of the Worker: a server that records every
 * request that it gets and then passes it to the hello service.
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
      lastBody = Buffer.from(await answer.arrayBuffer());
      res.writeHead(answer.status, {
        "content-type": answer.headers.get("content-type") ?? "application/octet-stream",
      });
      res.end(lastBody);
    } catch (error) {
      // The hello service gave no answer. The check then fails on this
      // status, and no request hangs.
      lastBody = Buffer.from(`the hello service gave no answer: ${error}`);
      res.writeHead(502, { "content-type": "text/plain" });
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
 * replaces the fixed upstream address of `wrangler.jsonc` with a local
 * one. No request does this: only the one who starts the Worker can.
 */
export async function startWorker(upstreamHelloUrl) {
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
      `UPSTREAM_HELLO_URL:${upstreamHelloUrl}`,
    ],
    { cwd: WORKER_DIR, env: { ...process.env, WRANGLER_SEND_METRICS: "false", CI: "1" } },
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
