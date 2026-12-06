// @ts-check

// The pass-through Worker of path 1. M0-3 spike, throwaway code.
//
// It answers `GET /hello` with the answer of the Render service's
// `GET /hello`, and adds the header `x-upstream-ms`. It refuses every
// other request with HTTP 404 and makes no upstream request for it. It
// reads no key and no secret.

/**
 * @typedef {object} Env
 * @property {string} UPSTREAM_HELLO_URL The one upstream address. It is a
 *   fixed setting of the Worker (`wrangler.jsonc`), and no request reads
 *   or changes it.
 */

export default {
  /**
   * @param {Request} request
   * @param {Env} env
   * @returns {Promise<Response>}
   */
  async fetch(request, env) {
    // A query string is refused too: it is the one part of a `GET /hello`
    // request line that could name another address.
    const { pathname, search } = new URL(request.url);
    if (request.method !== "GET" || pathname !== "/hello" || search !== "") {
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
    const upstream = await fetch(env.UPSTREAM_HELLO_URL, { headers, redirect: "manual" });
    // The wait ends when the status and the headers of the upstream
    // answer arrive. The body then streams through.
    const waitedMs = Date.now() - askedAt;

    const answer = new Response(upstream.body, upstream);
    answer.headers.set("x-upstream-ms", String(waitedMs));
    return answer;
  },
};
