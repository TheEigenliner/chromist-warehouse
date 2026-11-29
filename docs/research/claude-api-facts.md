# Claude API facts: price, caching, limits and retention

All sources read on 2026-11-20. Primary sources only: platform.claude.com docs, privacy.claude.com, support.claude.com, anthropic.com/legal.

## Summary

- **Haiku 5.5 price is confirmed:** US$0.10 input and US$0.50 output per million tokens, but only for prompts up to 100,000 tokens. Above that it is US$0.50 / US$2.50. Cache write (5 min) US$0.125, cache read US$0.01.
- **Sonnet 5.5:** US$2 input, US$10 output, cache write (5 min) US$2.50, cache read US$0.10. Sonnet 5.5 is 20x Haiku 5.5 on input and output.
- **Minimum cacheable prefix:** 512 tokens on both models. Default cache lifetime is 5 minutes, refreshed on each hit. A 1-hour lifetime costs 2x base input to write.
- **Haiku 5.5 thinks by default** (adaptive, effort `medium`). Thinking tokens are billed as output and stay in later context as input. It can be turned off at effort `high` or below.
- **Plan credit exists:** some paid plans include monthly API credit: Max US$100, Ultra US$200 and Team up to US$500 pooled. It is claimed on claude.ai (Settings > Billing), not in the Console. It expires each billing cycle with no rollover. With no credits left, API requests stop; nothing is charged to the plan.
- **Workspace spend limits exist** and are monthly. Hitting one returns HTTP 400 `invalid_request_error`. Hitting zero credit returns "Your credit balance is too low..." (the HTTP status is not documented).
- **Rate limits:** a plan-linked organisation is at least Start tier: 4,000 RPM, 2,000,000 ITPM, 400,000 OTPM for Haiku 5.5. Ramp limits also apply.
- **Retention:** the privacy centre says API inputs and outputs are deleted within 30 days by default. The platform docs say they are "not retained by default". Flagged content may be kept up to 2 years. Commercial API data is not used for training by default. ZDR needs a sales agreement.
- **Usage Policy:** a consumer-facing chatbot must tell users they are talking to an AI, at least at the start of each chat session or in the product interface.
- **Recomputed cost:** one 20-message visit costs about 1.1 to 2.2 US cents on Haiku 5.5 with prompt caching. Without caching it costs about 5.2 to 9.7 cents. 1,000 such visits cost about US$11 to US$22 cached. That is not US$2.45.

## 1. Prices

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Haiku 5.5 base input, prompts up to 100,000 tokens | US$0.10 / MTok | https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| Haiku 5.5 output, prompts up to 100,000 tokens | US$0.50 / MTok | https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| Haiku 5.5 5-minute cache write / 1-hour cache write / cache read (up to 100k) | US$0.125 / US$0.20 / US$0.01 per MTok | https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| Haiku 5.5 prompts over 100,000 tokens: input / output / 5m write / 1h write / read | US$0.50 / US$2.50 / US$0.625 / US$1 / US$0.05 per MTok | https://platform.claude.com/docs/en/about-claude/pricing#long-context-pricing | 2026-11-20 |
| Haiku 5.5 threshold rule | Prompt length counts all input tokens, including cache reads and writes; each request is priced on its own | https://platform.claude.com/docs/en/about-claude/pricing#long-context-pricing | 2026-11-20 |
| Sonnet 5.5 input / output | US$2 / US$10 per MTok (full 1M context at standard price) | https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| Sonnet 5.5 5m write / 1h write / cache read | US$2.50 / US$4 / US$0.10 per MTok (read is 0.05x base) | https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| Cache multipliers | 5m write 1.25x base input; 1h write 2x; read 0.1x on most models (0.05x on Sonnet 5.5) | https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| Batch API | 50% off input and output (Haiku 5.5: US$0.05 / US$0.25) | https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| US-only inference (`inference_geo: "us"`) | 1.1x on every token category; global routing (the default) is standard price | https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| Tool-use system prompt added when `tools` is present | 286 tokens on Haiku 5.5 and Sonnet 5.5 (`auto`/`none`); 406 on Haiku 5.5 for `any`/`tool` | https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| Tool definitions, `tool_use` and `tool_result` blocks | Billed as ordinary input/output tokens | https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| Thinking tokens | Billed as output, even when the thinking text is omitted; count toward `max_tokens` | https://platform.claude.com/docs/en/build-with-claude/thinking | 2026-11-20 |
| Prior-turn thinking on Haiku 5.5 | Kept in context and billed as input ("keep all prior turns" model) | https://platform.claude.com/docs/en/build-with-claude/thinking | 2026-11-20 |
| Haiku 5.5 defaults | Adaptive thinking on by default; default effort `medium`; `thinking: {type: "disabled"}` allowed at effort `high` or below | https://platform.claude.com/docs/en/models/haiku-5-5/overview ; https://platform.claude.com/docs/en/build-with-claude/thinking | 2026-11-20 |
| Haiku 5.5 tokenizer | About 30% more tokens than Haiku 4.5 for the same text | https://platform.claude.com/docs/en/models/haiku-5-5/overview | 2026-11-20 |
| Model ids | `claude-haiku-5-5` and `claude-sonnet-5-5` are valid Claude API ids | https://platform.claude.com/docs/en/about-claude/models/overview | 2026-11-20 |

Note: the pricing doc points to https://claude.com/pricing as "most current". That page's API price table did not render for a read-only fetch, so the figures above come from the docs pricing page and the Haiku 5.5 model page, which agree.

## 2. Prompt caching

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Minimum cacheable prompt length | 512 tokens for Haiku 5.5 and Sonnet 5.5 (Claude API) | https://platform.claude.com/docs/en/build-with-claude/prompt-caching#cache-limitations | 2026-11-20 |
| Below the minimum | Processed without caching, no error; both cache usage fields read 0 | https://platform.claude.com/docs/en/build-with-claude/prompt-caching#cache-limitations | 2026-11-20 |
| Default lifetime | 5 minutes, refreshed at no extra cost on each hit; measured from the start of the request | https://platform.claude.com/docs/en/build-with-claude/prompt-caching | 2026-11-20 |
| Optional lifetime | 1 hour, at 2x base input to write | https://platform.claude.com/docs/en/build-with-claude/prompt-caching#1-hour-cache-duration | 2026-11-20 |
| What is cached | The prefix in the order `tools`, `system`, `messages`, up to the block marked `cache_control` | https://platform.claude.com/docs/en/build-with-claude/prompt-caching | 2026-11-20 |
| Ways to enable | Automatic caching (one top-level `cache_control`) or explicit breakpoints; max 4 breakpoints | https://platform.claude.com/docs/en/build-with-claude/prompt-caching ; https://platform.claude.com/docs/en/about-claude/pricing | 2026-11-20 |
| Fixed system prompt plus tools | Tools sit first in the prefix; changing any tool definition invalidates tools, system and messages caches; changing `tool_choice` invalidates only the messages cache | https://platform.claude.com/docs/en/build-with-claude/prompt-caching | 2026-11-20 |
| Lookback window | 20 blocks per breakpoint; a growing chat that adds under 20 blocks per turn keeps hitting | https://platform.claude.com/docs/en/build-with-claude/prompt-caching | 2026-11-20 |
| Isolation | Caches are per organisation and, on the Claude API, per workspace | https://platform.claude.com/docs/en/build-with-claude/prompt-caching | 2026-11-20 |
| Caching and rate limits | Cache reads do not count toward ITPM or ramp limits; cache writes do | https://platform.claude.com/docs/en/api/rate-limits#cache-aware-itpm | 2026-11-20 |

## 3. Streaming with tool use

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Event flow | `message_start`; per block `content_block_start`, `content_block_delta`..., `content_block_stop`; one or more `message_delta`; `message_stop` | https://platform.claude.com/docs/en/build-with-claude/streaming#event-types | 2026-11-20 |
| Other events | Any number of `ping` events; `error` events mid-stream (for example `overloaded_error`); unknown event types must be handled gracefully | https://platform.claude.com/docs/en/build-with-claude/streaming#event-types | 2026-11-20 |
| Delta types | `text_delta`; `input_json_delta` (partial JSON for `tool_use.input`); `thinking_delta` and `signature_delta` | https://platform.claude.com/docs/en/build-with-claude/streaming#content-block-delta-types | 2026-11-20 |
| Tool input arrival | Buffered per key/value by default; parse after `content_block_stop`; `eager_input_streaming` streams unvalidated input | https://platform.claude.com/docs/en/build-with-claude/streaming ; https://platform.claude.com/docs/en/agents-and-tools/tool-use/fine-grained-tool-streaming | 2026-11-20 |
| Usage in stream | `message_delta` usage counts are cumulative | https://platform.claude.com/docs/en/build-with-claude/streaming#event-types | 2026-11-20 |
| Thinking display | Default `omitted` on current models: thinking block streams with empty text, still billed | https://platform.claude.com/docs/en/build-with-claude/thinking | 2026-11-20 |
| Stop reasons the loop must handle | `end_turn`, `tool_use`, `max_tokens`, `stop_sequence`, `pause_turn` (server tools only), `refusal`, `model_context_window_exceeded` | https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons | 2026-11-20 |
| `max_tokens` mid tool call | A truncated response may hold an incomplete `tool_use` block; retry with a higher `max_tokens` | https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons#max-tokens | 2026-11-20 |
| `tool_result` placement | Must immediately follow the matching `tool_use`; `tool_result` blocks first in the user message; all parallel results in one user message | https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls | 2026-11-20 |
| Tool errors | Return `tool_result` with `is_error: true`; Claude may retry, so cap retries in the loop | https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls | 2026-11-20 |
| Forced tool use | Sonnet 5.5 returns 400 for `tool_choice` `any`/`tool`; Haiku 5.5 accepts it, but a forced call skips thinking | https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools | 2026-11-20 |
| Interrupted stream recovery (Claude 4.6+) | Re-ask with a user message holding the partial text; tool use and thinking blocks cannot be partially recovered | https://platform.claude.com/docs/en/build-with-claude/streaming#error-recovery | 2026-11-20 |
| Sampling parameters | Non-default `temperature`/`top_p`/`top_k` return 400 on Haiku 5.5 and Sonnet 5.5 | https://platform.claude.com/docs/en/build-with-claude/thinking | 2026-11-20 |

## 4. Rate limits

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Tier names | Start, Build, Scale, Custom; new organisations may begin in an Evaluation tier below the published limits (values not published) | https://platform.claude.com/docs/en/api/rate-limits#about-rate-limits | 2026-11-20 |
| Tier of a plan-linked organisation | Moves up to at least Start tier (at least Build if monthly credits exceed US$200) | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers | 2026-11-20 |
| Haiku 5.5, Start tier | 4,000 RPM; 2,000,000 ITPM; 400,000 OTPM | https://platform.claude.com/docs/en/api/rate-limits | 2026-11-20 |
| Sonnet 5.5, Start tier | 4,000 RPM; 2,000,000 ITPM; 400,000 OTPM (separate bucket) | https://platform.claude.com/docs/en/api/rate-limits | 2026-11-20 |
| Start tier monthly spend cap | US$500 | https://platform.claude.com/docs/en/api/rate-limits#spend-limits | 2026-11-20 |
| Ramp limits | 429 `rate_limit_error` with `error_code: ramp_limit_exceeded` after a sharp rise, even under the rate limit | https://platform.claude.com/docs/en/api/rate-limits#ramp-limits | 2026-11-20 |
| Enforcement | Token bucket; 60 RPM may be enforced as 1 per second | https://platform.claude.com/docs/en/api/rate-limits#about-rate-limits | 2026-11-20 |
| Workspace rate limits | Can be set per workspace below the organisation limit | https://platform.claude.com/docs/en/api/rate-limits#setting-lower-limits-for-workspaces | 2026-11-20 |

## 5. Workspaces and spend limits

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Workspace spend limit | Yes: a monthly spend limit per workspace, set under Console > Spend limits > Workspace limits | https://platform.claude.com/docs/en/manage-claude/workspaces#setting-workspace-limits | 2026-11-20 |
| Default Workspace caveat | Its limit may not count or stop Console playground, Managed Agents or Claude Code usage; use a separate workspace | https://platform.claude.com/docs/en/manage-claude/workspaces#setting-workspace-limits | 2026-11-20 |
| Response at a workspace or organisation spend limit you set | HTTP 400 `invalid_request_error`; message starts "You have reached your specified workspace API usage limits" and states when access resumes | https://platform.claude.com/docs/en/api/rate-limits#setting-your-own-spend-limit ; https://platform.claude.com/docs/en/api/errors | 2026-11-20 |
| Response at the tier spend cap | HTTP 429 `rate_limit_error`, `error_code: enforced_spend_limit_reached`, no `retry-after` | https://platform.claude.com/docs/en/api/rate-limits#reaching-your-spend-cap | 2026-11-20 |
| Response at zero credit (no purchased credit, auto-reload off) | Requests stop; message "Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing to upgrade or purchase credits." HTTP status: **not confirmed** (no primary page states it) | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers#when-credits-run-out | 2026-11-20 |
| Possibly related status | 402 `billing_error` exists for "an issue with your billing or payment information"; no page ties it to zero credit | https://platform.claude.com/docs/en/api/errors | 2026-11-20 |
| Email alerts | Optional workspace spend notification emails | https://platform.claude.com/docs/en/manage-claude/workspaces#setting-workspace-limits | 2026-11-20 |

## 6. Plan credit

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Exists | Yes: Max includes US$100 a month of Claude API credit (Ultra US$200; Team up to US$500 pooled) | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers ; https://claude.com/pricing | 2026-11-20 |
| Where it is claimed | On claude.ai: Settings > Billing > API credits > link a Console organisation. Credits then show in Console Billing > Promotional credits | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers#claim-your-credits ; https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans | 2026-11-20 |
| Eligibility | Active plan in good standing; after 7 days on the plan; subscriber plus Admin or Billing role in the Console organisation | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers#eligibility | 2026-11-20 |
| Payment method | Not required on Claude Platform | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers | 2026-11-20 |
| Covers | Claude API, Managed Agents, Agent SDK, Console playground. Not Claude Code, not cloud platforms | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers#what-the-credits-cover | 2026-11-20 |
| Expiry | End of each billing cycle, no rollover | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers | 2026-11-20 |
| Link | One Console organisation per plan; cannot be changed without support | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers | 2026-11-20 |
| Sharing | Every key and workspace in the linked organisation draws on the same balance; a workspace spend limit caps one project | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers#how-credits-are-applied | 2026-11-20 |
| Cycle mismatch | Spend caps reset on the 1st of each calendar month; credits refresh on the billing cycle | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers#spend-limits-and-rate-limits | 2026-11-20 |
| When credits run out | Requests stop until next month's credit; usage is never charged to the Claude plan | https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers#when-credits-run-out | 2026-11-20 |
| Terms | Accepted when linking; links to https://www.anthropic.com/legal/credit-terms (general Credit Terms: non-transferable, account holder only). Plan-specific supplemental terms text: **not confirmed** (that page showed only general terms) | https://www.anthropic.com/legal/credit-terms | 2026-11-20 |

## 7. Data retention

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Default retention, privacy centre (updated 2026-07-01) | API inputs and outputs deleted automatically "within 30 days of receipt or generation", unless a longer-retention service, other agreement (such as ZDR), Usage Policy enforcement or law applies | https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data | 2026-11-20 |
| Default retention, platform docs | "Conversation content ... is not retained by default"; Covered Models (Fable and Mythos lines) require 30-day retention | https://platform.claude.com/docs/en/manage-claude/api-and-data-retention#how-anthropic-approaches-data-retention | 2026-11-20 |
| Conflict | The two primary sources disagree. The worded-safe position is "kept for up to 30 days". Which applies to a new organisation: **not confirmed** (the Console data-retention page needs sign-in) | both URLs above | 2026-11-20 |
| Haiku 5.5 and Sonnet 5.5 | Not Covered Models; the June 2026 Covered Models policy leaves them "under the current terms" | https://support.claude.com/en/articles/15425996-data-retention-practices-for-covered-models | 2026-11-20 |
| Flagged content | Inputs and outputs up to 2 years; trust and safety classification scores up to 7 years | https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data ; https://platform.claude.com/docs/en/manage-claude/api-and-data-retention#retention-regardless-of-arrangement | 2026-11-20 |
| Feedback | 5 years (not applicable unless feedback is submitted) | https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data | 2026-11-20 |
| Zero data retention | Exists; requested through Anthropic sales, enabled per organisation; not self-serve | https://platform.claude.com/docs/en/manage-claude/api-and-data-retention#zero-data-retention-zdr | 2026-11-20 |
| Prompt cache | KV cache held in memory only, not at rest; deleted promptly after its 5-minute or 1-hour lifetime | https://platform.claude.com/docs/en/build-with-claude/prompt-caching#data-retention | 2026-11-20 |
| Training | Commercial inputs and outputs not used for training by default; exceptions are feedback or opt-in | https://privacy.claude.com/en/articles/7996868-is-my-data-used-for-model-training | 2026-11-20 |
| Training, contract | Commercial Terms: "Anthropic may not train models on Customer Content from Services." | https://www.anthropic.com/legal/commercial-terms | 2026-11-20 |

**What the privacy notice may truthfully say about the model provider.**
A sentence like this is true under both sources:
"Your messages are sent to Anthropic, our AI model provider. Anthropic does not use them to train its models. It may keep them for up to 30 days, or up to 2 years if its safety systems flag them."
The notice must not say the whole visit is gone in 24 hours. The 24-hour deletion is true only of the project's own storage.

## 8. Usage policy

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Policy version | Effective 2026-11-12 | https://www.anthropic.com/legal/aup | 2026-11-20 |
| Public, unauthenticated demo | Not addressed; nothing forbids it. The operator answers for its deployment ("Users are responsible for ensuring that agents they build or deploy" comply) | https://www.anthropic.com/legal/aup | 2026-11-20 |
| AI disclosure | Consumer-facing chatbots "must disclose to users that they are interacting with AI rather than a human", at least at the start of each chat session or in the product interface; need not name Anthropic, Claude or the model | https://www.anthropic.com/legal/aup | 2026-11-20 |
| No posing as human | Prohibits bots that claim to be human; fiction is allowed when clearly disclosed | https://www.anthropic.com/legal/aup | 2026-11-20 |
| High-risk use (health, including treatment or dose recommendations) | Needs qualified human review and disclosure that AI produced it; general health education is excluded | https://www.anthropic.com/legal/aup | 2026-11-20 |
| Minors | Products serving under-18s must follow extra guidelines | https://www.anthropic.com/legal/aup | 2026-11-20 |
| Commercial Terms D.3 | Customer must tell its users that factual assertions in Outputs should not be relied on (without checking) | https://www.anthropic.com/legal/commercial-terms | 2026-11-20 |

## Recomputed cost estimate

Prices (Haiku 5.5, prompts under 100,000 tokens): input US$0.10, output US$0.50, 5-minute cache write US$0.125, cache read US$0.01, all per million tokens. Source: https://platform.claude.com/docs/en/about-claude/pricing (read 2026-11-20). Every prompt in both scenarios stays under 100,000 tokens (largest 40,400), so the lower tier applies.

### Assumptions (none measured yet; M5 must measure them with `count_tokens` and `usage`)

| Item | Typical | At the caps | Why |
|---|---|---|---|
| Fixed prefix S: system prompt + tool definitions + 286-token tool system prompt | 3,300 | 3,300 | Guess for a persona prompt plus about 8 tool schemas |
| Customer message u | 120 | 200 | 500 characters is about 200 tokens (docs: 1M tokens is about 2.5M characters) |
| Thinking per request h (default adaptive, effort `medium`) | 100 | 300 | Guess; billed as output and kept in later context |
| Tool call output (`tool_use` block) | 60 | 80 | Guess |
| Tool result r (catalogue or review passages) | 400 | 800 | Guess |
| Visible answer a ("short answer") | 100 | 200 | Guess |
| Requests per customer message | 2 | 2 | One tool round, then the answer |
| Customer messages per visit | 20 | 20 | Plan's cap |
| Gate classifier | Separate; see below | | |
| No `inference_geo: "us"`, no Batch API, global routing | | | |
| With caching: automatic caching, 5-minute TTL, every request within 5 minutes of the last | | | A slower customer forces a re-write |

### Arithmetic

Per customer message k, request 1 input = S + H(k-1) + u, output = h + tool call.
Request 2 input = request 1 input + h + tool call + r, output = h + a.
History grows by H(k) = H(k-1) + u + 2h + tool call + r + a.
Over 20 messages that is 40 requests.

Typical, totals: 482,400 input tokens and 7,200 output tokens.
- No caching: 482,400 x 0.10/1e6 = US$0.04824; 7,200 x 0.50/1e6 = US$0.00360. Visit = **US$0.0518 (5.2 cents)**.
- With caching: each request reads the previous request's input from cache (461,700 tokens) and writes only the new part (20,700 tokens). 461,700 x 0.01/1e6 = US$0.00462; 20,700 x 0.125/1e6 = US$0.00259; output US$0.00360. Visit = **US$0.0108 (1.1 cents)**.

At the caps, totals: 878,000 input tokens and 17,600 output tokens.
- No caching: 878,000 x 0.10/1e6 = US$0.08780; 17,600 x 0.50/1e6 = US$0.00880. Visit = **US$0.0966 (9.7 cents)**.
- With caching: read 837,600 x 0.01/1e6 = US$0.00838; write 40,400 x 0.125/1e6 = US$0.00505; output US$0.00880. Visit = **US$0.0222 (2.2 cents)**.

Gate (Haiku 5.5, thinking off, 800-token fixed prompt, 200-token message, 10-token label, 20 calls per visit):
- No caching: 20 x (1,000 x 0.10 + 10 x 0.50)/1e6 = US$0.0021 per visit.
- Cached prefix: (800 x 0.125 + 19 x 800 x 0.01 + 20 x 200 x 0.10 + 20 x 10 x 0.50)/1e6 = US$0.00075 per visit.

### Results

| Scenario | One 20-message visit | 2 visits (one customer) | 1,000 visits | Gate, extra per 1,000 visits |
|---|---|---|---|---|
| Haiku 5.5, typical, cached | US$0.0108 | US$0.0216 | US$10.80 | US$0.75 |
| Haiku 5.5, at caps, cached | US$0.0222 | US$0.0445 | US$22.23 | US$0.75 |
| Haiku 5.5, typical, no caching | US$0.0518 | US$0.1037 | US$51.84 | US$2.10 |
| Haiku 5.5, at caps, no caching | US$0.0966 | US$0.1932 | US$96.60 | US$2.10 |
| Sonnet 5.5, typical, cached (comparison) | US$0.1699 | US$0.3398 | US$169.92 | |
| Sonnet 5.5, at caps, cached (comparison) | US$0.3608 | US$0.7215 | US$360.76 | |

As a scale, each US$10 of credit with cached Haiku 5.5 covers about 450 full visits at the caps or 920 typical ones, before gate and CI eval runs.
Without caching it covers only about 1,000 to 1,900.
Resending the conversation history dominates the cost, so caching is the main lever, not the per-token price.
Turning thinking off (allowed at effort `high` or below) would cut output and history, but M5 must check quality.

## Contradictions with plan.md

This section compares the note with plan.md as it stood on 2026-11-20. The plan has changed since.

Section 7:
1. **Haiku price lacks its tier.** US$0.10 / US$0.50 holds only for prompts up to 100,000 tokens; above that it is US$0.50 / US$2.50 ([pricing](https://platform.claude.com/docs/en/about-claude/pricing#long-context-pricing)).
2. **"About 1.5 US cents" per full visit** holds only with prompt caching, which the plan never mentions. Uncached it is about 5 to 10 cents ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)).
3. **"1,000 demo conversations cost about US$2.45"** is wrong. It also contradicts the plan's own 1.5 cents per visit (1,000 x 1.5 cents = US$15). Recomputed: US$11 to US$22 cached, US$52 to US$97 uncached.
4. **Thinking is not costed.** Haiku 5.5 thinks by default, thinking is billed as output and kept as input ([thinking](https://platform.claude.com/docs/en/build-with-claude/thinking)). "Output tokens are capped" also caps thinking, since it counts toward `max_tokens`. A tight cap can cut a tool call mid-block ([stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons#max-tokens)).
5. **"Claimed in the Console" is wrong.** Credit is claimed on claude.ai, Settings > Billing, by linking a Console organisation. It then appears in the Console ([credits](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers#claim-your-credits)). The credit also expires each billing cycle, needs 7 days on the plan, and the link cannot be changed without support.
6. **Spend limits are monthly, not daily.** A workspace limit cannot give the "global daily spend counter"; that counter must live in the project's own code ([workspaces](https://platform.claude.com/docs/en/manage-claude/workspaces#setting-workspace-limits)). The limit also resets on the calendar month, while credits refresh on the billing cycle.
7. **Replay-mode triggers must cover three different errors:** a workspace limit returns 400 `invalid_request_error`, the tier cap returns 429 `enforced_spend_limit_reached`, and zero credit returns "Your credit balance is too low..." ([rate limits](https://platform.claude.com/docs/en/api/rate-limits#setting-your-own-spend-limit), [credits](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers#when-credits-run-out)).
8. **The privacy notice is not true word for word.** "Each visit, including your body record and chat, is deleted within 24 hours" is true only of the project's storage. Anthropic may keep API inputs and outputs up to 30 days, and flagged ones up to 2 years ([privacy centre](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data)).
9. **The notice does not state the AI disclosure the Usage Policy requires.** "An AI model provider processes your messages" does not tell the customer they are talking to an AI rather than a human. The disclosure is due at least at the start of each chat session or in the product interface ([AUP](https://www.anthropic.com/legal/aup)). Telmi's fiction must never claim to be human.
10. **No notice that answers may be wrong.** Commercial Terms D.3 requires telling users that factual assertions in outputs should not be relied on ([commercial terms](https://www.anthropic.com/legal/commercial-terms)).
11. **The Sonnet fallback is not a drop-in swap.** Sonnet 5.5 returns 400 for forced `tool_choice` (`any`/`tool`), which Haiku 5.5 accepts ([define tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)). It also rejects `thinking: disabled` and costs 20x per token ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)).
12. **Health-related answers.** The real-world gate points to real help, which is fine. Any Telmi output that recommends treatment or doses would be a high-risk use needing qualified human review ([AUP](https://www.anthropic.com/legal/aup)).

Section 10:
13. No contradiction found. "Claude has no embedding model" is confirmed: "Anthropic does not offer its own embedding model" ([embeddings](https://platform.claude.com/docs/en/build-with-claude/embeddings)). The streaming spike should expect `ping` and mid-stream `error` events to pass through the Worker ([streaming](https://platform.claude.com/docs/en/build-with-claude/streaming#event-types)).

## Not confirmed

- The HTTP status code for the zero-credit error. Only the message text is documented.
- Which default retention applies to a new organisation: the privacy centre says 30 days, the platform docs say not retained. The Console data-retention page needs sign-in.
- Evaluation-tier limits for brand-new organisations are not published. A plan-linked organisation is at least Start tier, so the Start figures should apply.
- Any plan-specific supplemental credit terms beyond the general Credit Terms page.
- The API price table on https://claude.com/pricing did not render for a read-only fetch. The docs pricing page was used instead.
- Every token count in the cost estimate is an assumption until M5 measures it.
