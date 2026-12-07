// @ts-check

// The pass-through Worker of path 1. Spike of M0-3 and M0-4, throwaway code.
//
// It answers three requests with the answer of the Render service to the
// same request: `GET /hello`, `GET /stream/timed` and `GET /stream/claude`.
// It adds the header `x-upstream-ms`. It hands the body on as a stream, and
// it reads no event and changes none. It refuses every other request with
// HTTP 404 and makes no upstream request for it.
//
// It reads no key and no secret, and it never calls the Claude API. Its
// one upstream request goes to the Render service.

/**
 * @typedef {object} Env
 * @property {string} UPSTREAM_ORIGIN The one upstream: the scheme and the
 *   host of the Render service. It is a fixed setting of the Worker
 *   (`wrangler.jsonc`), and no request reads or changes it.
 */

// The three routes. The Worker forwards each to the same path of the
// upstream. The upstream path is always one of these three texts.
const ROUTES = new Set(["/hello", "/stream/timed", "/stream/claude"]);

export default {
  /**
   * @param {Request} request
   * @param {Env} env
   * @returns {Promise<Response>}
   */
  async fetch(request, env) {
    // A query string is refused too: it is the one part of the request
    // line of a route that could name another address, or another prompt,
    // model or cap for the call to the Claude API.
    const { pathname, search } = new URL(request.url);
    if (request.method !== "GET" || !ROUTES.has(pathname) || search !== "") {
      return new Response("Not Found", { status: 404 });
    }

    // The upstream request is new. It takes the Accept header of the
    // request and no other part of it: Render can answer a browser with a
    // loading page while the service starts, so the caller's Accept
    // header must reach Render as it is.
    const headers = new Headers();
    const accept = request.headers.get("accept");
    if (accept !== null) {
      headers.set("accept", accept);
    }

    // One upstream request: no retry, no wake request and no timeout. A
    // redirect comes back as it is, because a followed redirect is a
    // second request, to an address that the upstream chooses.
    const askedAt = Date.now();
    const upstream = await fetch(new URL(pathname, env.UPSTREAM_ORIGIN), {
      headers,
      redirect: "manual",
    });
    // The wait ends when the status and the headers of the upstream
    // answer arrive. The body then streams through, and the Worker never
    // reads it.
    const waitedMs = Date.now() - askedAt;

    const answer = new Response(upstream.body, upstream);
    answer.headers.set("x-upstream-ms", String(waitedMs));
    return answer;
  },
};
