# Front end technology

Milestone: M1
Status: open. The owner decides it from a decision brief at the start of M1, before the first code that depends on it.

## Question

Which technology builds the Shop front and Behind the Counter?

[plan.md](../../plan.md) section 5 calls them "static pages in the browser" and names no technology. The agents own the front end; the owner decides from a decision brief. The choice touches every milestone from M1 to M11.

What the pages must do: stream a chat answer and speak it sentence by sentence; show Telmi's pixel face with four states; draw implant sprites; show a clickable pixel map that also works by keyboard and screen reader; run Kokoro off the main thread; show traces and an eval scoreboard; work on a phone; be served as static files at zero spend.

Decide:

1. **The approach.** Plain HTML, CSS and JavaScript with no build step; a light library; a full framework with a build step; or a static site generator.
2. **The language.** JavaScript or TypeScript, for the pages and for the edge guard.
3. **Sharing.** Whether the Shop front and Behind the Counter are one application or two.

Depends on [Hosting free tiers and card requirements](../research/hosting-free-tiers.md) for what the static host supports.

## Facts from the research (2026-11-20)

From [research/hosting-free-tiers.md](../research/hosting-free-tiers.md):

- Cloudflare now says to start a new project on Workers static assets, not on Pages. Pages still works but gets no new features. plan.md section 10 names Pages, so this decision also covers which of the two serves the pages.
- Static asset requests are free and unlimited only when they skip the Worker.
