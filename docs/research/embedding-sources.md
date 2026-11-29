# Embedding sources: facts for M4

All pages read 2026-11-20 unless marked. Primary sources only; anything that rests on a secondary source, or that the primary page does not state, is marked **not confirmed**.

## Summary

- Anthropic has no embedding model. Its docs point to Voyage AI, now sold through MongoDB Atlas.
- Cloudflare Workers AI gives 10,000 neurons a day on the Free plan. On Free, going over makes calls fail; it does not bill. Seven embedding models are priced. One ingestion of the corpus costs about 40 to 4,700 neurons depending on the model, and one query costs well under 1 neuron. The REST API works from any backend. Cloudflare's docs do not say in words that no card is needed (**not confirmed**).
- Three other sources have a primary page that shows a free tier with no card mentioned: Voyage AI (200M free tokens per model; rate limits and reset period for card-less orgs not stated), Google Gemini API (free tier; free-tier content is used to improve Google products; embedding rate limits not on the public docs) and Jina AI (free tokens; the amount is not on the current pages). Cohere's trial key bans production use. Hugging Face Inference Providers gives free users no credits.
- Local models: `BAAI/bge-small-en-v1.5` (MIT, 384 dims, 512 tokens) and `all-MiniLM-L6-v2` (Apache-2.0, 384 dims, **256 word-piece limit, which a 200-word passage can exceed**) have weights of about 91 MB. The RAM they need on a host is **not stated by any primary source**; it must be measured. Transformers.js runs them in the browser (int8 ONNX file 23 MB).
- Neon Free (no card, stated) supports pgvector 0.8.7 with HNSW and IVFFlat (index limit 2,000 dims for `vector`) and core Postgres full-text search. Postgres `ts_rank` is not BM25. Neon's BM25 extension `pg_search` is gone; its replacement's Free-plan status is not stated.
- Every source checked stays inside its free limit for this corpus. The limit that could bind is query volume on Workers AI with the larger BGE models, for example the 50,000-searches-overnight case in M10.

## 1. Anthropic

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Claude API has an embedding model | No. "Anthropic does not offer its own embedding model." | https://platform.claude.com/docs/en/build-with-claude/embeddings | 2026-11-20 |
| What Anthropic recommends | Voyage AI by MongoDB. The page also says to assess several vendors. | same | 2026-11-20 |
| Recommended general models | `voyage-4-large` (best quality), `voyage-4` (balanced), `voyage-4-lite` (lowest latency and cost); 1024 dims by default (256, 512, 2048 also); 32,000-token context | same | 2026-11-20 |
| Open-weight option named | `voyage-4-nano`, Apache 2.0, download from Hugging Face and run yourself; 2048 dims by default | same | 2026-11-20 |
| How to get a key | Create a model API key in MongoDB Atlas ("AI Model APIs"); endpoint `https://ai.mongodb.com/v1/embeddings` | same; https://www.mongodb.com/docs/voyageai/quickstart/ | 2026-11-20 |

Note: the old URL `docs.anthropic.com/en/docs/build-with-claude/embeddings` now redirects (301) to the platform.claude.com page above.

## 2. Cloudflare Workers AI

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Free daily allocation | 10,000 neurons a day, on Workers Free and Workers Paid | https://developers.cloudflare.com/workers-ai/platform/pricing/ (page modified 2026-11-18) | 2026-11-20 |
| Reset | Daily at 00:00 UTC | same | 2026-11-20 |
| What happens over the limit on Free | Further operations fail with an error; more than 10,000 a day needs Workers Paid | same | 2026-11-20 |
| Price above free (Paid plan only) | US$0.011 per 1,000 neurons | same | 2026-11-20 |
| Neurons per million input tokens | `@cf/baai/bge-small-en-v1.5` 1,841; `@cf/baai/bge-base-en-v1.5` 6,058; `@cf/baai/bge-large-en-v1.5` 18,582; `@cf/baai/bge-m3` 1,075; `@cf/pfnet/plamo-embedding-1b` 1,689; `@cf/qwen/qwen3-embedding-0.6b` 1,075; `@cf/google/embeddinggemma-2` 154 | same | 2026-11-20 |
| Embedding models in the catalogue | bge-small-en-v1.5, bge-base-en-v1.5, bge-large-en-v1.5, bge-m3, embeddinggemma-300m (Beta), plamo-embedding-1b (Japanese), qwen3-embedding-0.6b. The catalogue list does not show embeddinggemma-2, though it has its own model page | https://developers.cloudflare.com/workers-ai/models/?tasks=Text+Embeddings | 2026-11-20 |
| Dimensions | bge-small 384; bge-base 768; bge-large 1024; embeddinggemma-2 768 by default (128, 256, 512 also). bge-m3, qwen3-embedding-0.6b, plamo, embeddinggemma-300m: **not stated** on the Cloudflare pages | catalogue above; https://developers.cloudflare.com/workers-ai/models/bge-small-en-v1.5/ ; https://developers.cloudflare.com/workers-ai/models/bge-base-en-v1.5/ ; https://developers.cloudflare.com/workers-ai/models/embeddinggemma-2/ | 2026-11-20 |
| Max input | bge-small and bge-base 512 tokens; qwen3-embedding-0.6b 8,192; embeddinggemma-2 8,192; bge-m3 60,000 | model pages above; https://developers.cloudflare.com/workers-ai/models/qwen3-embedding-0.6b/ ; https://developers.cloudflare.com/workers-ai/models/bge-m3/ | 2026-11-20 |
| Deprecation | `@cf/google/embeddinggemma-300m` shows a planned deprecation on 2026-11-20 | https://developers.cloudflare.com/workers-ai/models/embeddinggemma-300m/ | 2026-11-20 |
| bge-base pooling | `mean` (default) or `cls`; the two are not compatible, so ingestion and queries must use the same one | https://developers.cloudflare.com/workers-ai/models/bge-base-en-v1.5/ | 2026-11-20 |
| Array input | `text` can be a string or an array of strings; no max array size stated. Batch API payload must be under 10 MB | bge-base page above; https://developers.cloudflare.com/workers-ai/features/batch-api/ | 2026-11-20 |
| Rate limits | Text embeddings 3,000 requests a minute; bge-large-en-v1.5 1,500 a minute. No separate Free-plan figures | https://developers.cloudflare.com/workers-ai/platform/limits/ (modified 2026-09-17) | 2026-11-20 |
| Call from a Python backend outside Cloudflare | Yes. `POST https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/run/{model}` with `Authorization: Bearer {API_TOKEN}` (token needs Workers AI Read and Edit) | https://developers.cloudflare.com/workers-ai/get-started/rest-api/ (modified 2026-09-15) | 2026-11-20 |
| Default plan | "By default, users have access to the Workers Free plan." Free: 100,000 requests a day, 10 ms CPU per invocation | https://developers.cloudflare.com/workers/platform/pricing/ (modified 2026-11-18) | 2026-11-20 |
| Card requirement | **Not confirmed.** No Cloudflare page I read says in words that no card is needed: not the Workers or Workers AI pricing pages, the REST API guide, https://www.cloudflare.com/plans/ , https://www.cloudflare.com/plans/free/ , https://www.cloudflare.com/products/workers/ or https://www.cloudflare.com/products/workers-ai/ . A web-search summary claimed "no credit card required", but I could not find it on a primary page. The M0 no-card spike settles it. | pages listed | 2026-11-20 |

## 3. Other free sources with no card

### 3a. Hosted APIs

| Source | Fact | Value | Source URL | Date read |
|---|---|---|---|---|
| Voyage AI (MongoDB Atlas) | Free allowance | 200M free tokens for each of `voyage-4-large`, `voyage-4`, `voyage-4-lite`, `voyage-context-4`, and others; older voyage-3.x models get no free tokens | https://www.mongodb.com/docs/voyageai/management/billing/ | 2026-11-20 |
| Voyage AI | One-time or monthly | **Not stated** ("Get started with 200 million free tokens") | same | 2026-11-20 |
| Voyage AI | Card | Signup is a free Atlas account. "Organizations without a payment method default to the Free Tier"; adding a payment method moves an org to Usage Tier 1. **Not stated:** whether calls are blocked or billed once free tokens run out without a card | same; https://www.mongodb.com/docs/voyageai/quickstart/ | 2026-11-20 |
| Voyage AI | Rate limits | Tier 1: `voyage-4` 8M TPM / 2,000 RPM; `voyage-4-lite` 16M TPM / 2,000 RPM. **Free Tier limits not listed** | https://www.mongodb.com/docs/voyageai/management/rate-limits/ | 2026-11-20 |
| Voyage AI | Price after free | `voyage-4-lite` US$0.02, `voyage-4` US$0.06, `voyage-4-large` US$0.12 per 1M tokens | billing page above | 2026-11-20 |
| Voyage AI | Licence | Hosted API under MongoDB terms (not reviewed); `voyage-4-nano` weights Apache 2.0 | https://platform.claude.com/docs/en/build-with-claude/embeddings | 2026-11-20 |
| Google Gemini API | Free tier | `gemini-embedding-001` and `gemini-embedding-2` are "free of charge" on the free tier; paid US$0.15 and US$0.20 (text) per 1M tokens | https://aistudio.google.com/docs/pricing | 2026-11-20 |
| Google Gemini API | Data use | Free tier: content is used to improve Google products. Paid tier: not used | same | 2026-11-20 |
| Google Gemini API | Models | `gemini-embedding-001`: 3072 dims by default (128 to 3072), 2,048 input tokens, text only. `gemini-embedding-2`: 3072 by default (128 to 3072), 8,192 tokens, multimodal | https://aistudio.google.com/docs/embeddings | 2026-11-20 |
| Google Gemini API | Rate limits | **Not confirmed.** The public doc points to the AI Studio rate-limit page (behind sign-in) for embedding figures | https://aistudio.google.com/docs/rate-limits | 2026-11-20 |
| Google Gemini API | Card | Moving to a paid tier "must first set up billing", which implies Free needs none; no page says so in words, so **partly confirmed**. Free-tier eligibility: "Active project or free trial; some projects need verification" | same | 2026-11-20 |
| Jina AI | Free allowance | "New users get an auto-generated API key with free tokens usable across any of our models." **Amount not confirmed**: the current pages give no number (a search snippet said 10M; older posts said 1M) | https://jina.ai/embeddings/ ; https://jina.ai/reader/ | 2026-11-20 |
| Jina AI | Rate limits (free key) | 100 RPM, 100,000 TPM (embeddings page). A search summary quoted different figures from api.jina.ai/docs, which I did not read, so treat these as **not settled** | https://jina.ai/embeddings/ | 2026-11-20 |
| Jina AI | Card | A card is mentioned only for buying more tokens (Stripe). Whether signup is needed for the key is not stated | same | 2026-11-20 |
| Jina AI | Licence | Hosted API under the service terms; self-hosting CC BY-NC 4.0 models needs a commercial licence; v5 licence not stated on the page | same | 2026-11-20 |
| Cohere | Trial key | Free and rate-limited: 1,000 API calls a month, Embed 2,000 inputs a minute. "Not permitted to be used for production or commercial purposes." Card not stated | https://docs.cohere.com/docs/rate-limits ; https://cohere.com/pricing | 2026-11-20 |
| Hugging Face Inference Providers | Free credits | Free users get none ("credits purchase required"); PRO US$2 a month | https://huggingface.co/docs/inference-providers/pricing | 2026-11-20 |
| Mistral | Free API embeddings | **Not confirmed.** The pricing page describes a Free plan (Vibe and Studio access) but gives no mistral-embed price, limit or card rule | https://mistral.ai/pricing ; https://docs.mistral.ai/getting-started/quickstart/ | 2026-11-20 |

### 3b. Small models run by the project

| Model or tool | Fact | Value | Source URL | Date read |
|---|---|---|---|---|
| `BAAI/bge-small-en-v1.5` | Licence, size | MIT, "can be used for commercial purposes free of charge"; about 33.4M parameters; 384 dims; 512 tokens; optional query prefix `Represent this sentence for searching relevant passages:` | https://huggingface.co/BAAI/bge-small-en-v1.5 | 2026-11-20 |
| `sentence-transformers/all-MiniLM-L6-v2` | Licence, size | Apache-2.0; 22.7M parameters; 384 dims; input truncated at 256 word pieces (trained at 128); weights 90.9 MB (`model.safetensors`) | https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2 ; https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/main | 2026-11-20 |
| FastEmbed (Qdrant) | Runtime | Apache-2.0; uses ONNX Runtime, not PyTorch; default model is bge-small-en-v1.5; no memory figures given | https://github.com/qdrant/fastembed | 2026-11-20 |
| Transformers.js | Browser | Apache-2.0; feature extraction supported; WASM by default (q8), WebGPU opt-in | https://huggingface.co/docs/transformers.js/index ; https://github.com/huggingface/transformers.js | 2026-11-20 |
| `Xenova/all-MiniLM-L6-v2` | Browser file sizes | `model_quantized.onnx` 23 MB, `model_fp16.onnx` 45.3 MB, `model.onnx` 90.4 MB | https://huggingface.co/Xenova/all-MiniLM-L6-v2/tree/main/onnx | 2026-11-20 |
| RAM needed on a host | Value | **Not confirmed.** No primary source states runtime RAM. Weights alone are about 91 MB (fp32) for MiniLM, and Python plus ONNX Runtime or PyTorch add more. Measure it in the M0 RAM spike | none | 2026-11-20 |
| Render free web service | Host limits | Sleeps after 15 minutes without traffic, about one minute to wake, 750 free instance hours a month. **RAM and CPU not stated** on the pages read for this note. The [hosting research](./hosting-free-tiers.md) found 512 MB RAM and 0.1 CPU on https://render.com/pricing | https://render.com/docs/free | 2026-11-20 |

A local model has no rate limit or quota. Its costs are RAM, cold-start time (loading the model) and CPU per query on the free host. In the browser, the MCP server cannot use it, because MCP queries arrive at the server.

## 4. Postgres on Neon

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Free plan card | "The Free plan is permanent (not a trial); no credit card required." | https://neon.com/pricing (updated 2026-11-04) | 2026-11-20 |
| Free plan limits | 1 GB storage per project (20 GB across projects); 100 CU-hours per project a month; up to 2 CU (8 GB RAM); scales to zero after 5 minutes idle, cannot disable | https://neon.com/pricing ; https://neon.com/docs/introduction/plans (updated 2026-11-12) | 2026-11-20 |
| Over the limit | Compute hours out: compute suspended until next period (SQLSTATE 53000). Storage full: writes fail. Blocks, not charges; "None of these limits delete your data." | https://neon.com/docs/introduction/plans | 2026-11-20 |
| pgvector on Free | "Available on every Neon plan with no add-on or paid tier required"; `CREATE EXTENSION IF NOT EXISTS vector;` per database | https://neon.com/docs/extensions/pgvector (updated 2026-11-13) | 2026-11-20 |
| pgvector version on Neon | 0.8.7 for Postgres 14 to 18 (and 19) | https://neon.com/docs/extensions/pg-extensions (updated 2026-11-18) | 2026-11-20 |
| Index types | HNSW and IVFFlat | https://github.com/pgvector/pgvector | 2026-11-20 |
| Dimension limits | Storage: `vector` and `halfvec` up to 16,000 dims; `sparsevec` 16,000 non-zero. Index (HNSW and IVFFlat): `vector` 2,000, `halfvec` 4,000, `bit` 64,000; HNSW `sparsevec` 1,000 non-zero | same; Neon pgvector page agrees | 2026-11-20 |
| Distance operators | `<->` L2, `<#>` negative inner product, `<=>` cosine, `<+>` L1; `<~>` Hamming and `<%>` Jaccard for bits | https://github.com/pgvector/pgvector | 2026-11-20 |
| Index build memory on Neon | `maintenance_work_mem` default depends on compute size; keep it under 50 to 60% of compute RAM | https://neon.com/docs/extensions/pgvector | 2026-11-20 |
| Full-text search | Core Postgres: `tsvector`, `tsquery`, `@@`, ranking | https://www.postgresql.org/docs/current/textsearch-intro.html | 2026-11-20 |
| FTS index | GIN (preferred) or GiST | https://www.postgresql.org/docs/current/textsearch-indexes.html | 2026-11-20 |
| FTS ranking | `ts_rank`, `ts_rank_cd`; "the ranking functions do not use any global information", so no IDF and not BM25 | https://www.postgresql.org/docs/current/textsearch-controls.html | 2026-11-20 |
| BM25 on Neon | `pg_search` unavailable ("For full text search, see Lakebase Search"). `lakebase_text` 0.1.3 on Postgres 16 or later. **Free-plan availability of `lakebase_text` not stated** | https://neon.com/docs/extensions/pg-extensions ; https://neon.com/docs/extensions/lakebase-text (updated 2026-07-31) | 2026-11-20 |

Fit check: 700 vectors of 768 float32 dims is about 2.2 MB of raw vector data (700 × 768 × 4 bytes), well under 1 GB. At 3072 dims (Gemini default) a `vector` column cannot take an HNSW or IVFFlat index (limit 2,000). It would need a shorter output dimension or `halfvec` (limit 4,000), or no index; at 700 rows an exact scan is also an option.

## 5. Budget check

**Assumptions** (mine, not from a source):
- Corpus 135,740 words (plan.md 6.3 on 2026-11-20; the plan now totals 138,240, about 2% more), about 700 passages.
- 1.33 tokens a word, so about 180,000 tokens. I add 40% for overlap, headings and tokenizer differences, to about **250,000 tokens per full ingestion**. Real counts depend on each tokenizer.
- One ingestion embeds every passage once (content hashes skip unchanged passages later).
- A query embedding is about **30 tokens** (a short question plus any instruction prefix). Exactly one query embedding per document search, from Telmi or from the MCP server.
- Workers AI neurons are charged per token at the listed rates. Whether there is a per-request minimum is **not confirmed**.

**Workers AI (10,000 neurons a day)**

| Model | Neurons per ingestion (0.25M tokens) | Neurons per query (30 tokens) | Queries a day on the remaining budget if ingestion runs the same day |
|---|---|---|---|
| bge-small-en-v1.5 | 460 | 0.055 | about 173,000 |
| bge-base-en-v1.5 | 1,515 | 0.18 | about 46,700 |
| bge-large-en-v1.5 | 4,646 | 0.56 | about 9,600 |
| bge-m3 | 269 | 0.032 | about 302,000 |
| qwen3-embedding-0.6b | 269 | 0.032 | about 302,000 |
| embeddinggemma-2 | 39 | 0.0046 | about 2,100,000 |

The per-minute limit (3,000; 1,500 for bge-large) caps bursts earlier than the daily budget for the cheap models. M10's 50,000 searches overnight fit with bge-small, bge-m3, qwen3 or embeddinggemma-2. Ingestion plus 50,000 queries comes to about 10,500 neurons with bge-base, just over 10,000, and goes well over with bge-large. On Free, going over makes calls fail rather than bill, so the plan's keyword fallback is what keeps search working. Any other Workers AI use on the same account shares the same 10,000 neurons.

**Others**

| Source | Ingestion | Queries | Inside free limit? |
|---|---|---|---|
| Voyage AI | 0.25M of 200M free tokens | 30 tokens each, about 6.6M queries | Yes in tokens. Card-less rate limits and whether tokens reset are **not confirmed** |
| Gemini API | Free of charge | Free of charge | Price yes. Rate limits **not confirmed** |
| Jina AI | 0.25M tokens | 30 tokens each | **Not confirmed** (free amount unknown); 100,000 TPM means ingestion takes at least 2.5 minutes |
| Cohere trial | 1,000 calls a month across all endpoints | Each search is a call | Only for owner testing; production use banned |
| Local model (server) | CPU time only | CPU time only | No quota; RAM fit **not confirmed** |
| Neon | Storage about 2 to 10 MB with text | CU-hours spent while awake | Yes; 100 CU-hours a month is about 400 hours at 0.25 CU |

## Comparison of sources

| Source | Zero spend, no card | Free limit | Fits this corpus | Dims | Max input | Reachable from Python backend and MCP server | Main caveat |
|---|---|---|---|---|---|---|---|
| Anthropic | n/a | n/a | n/a | n/a | n/a | n/a | No embedding model |
| Workers AI | Free plan errors instead of billing; card rule **not confirmed** | 10,000 neurons a day | Yes, up to the query volumes above | 384 to 1024 (BGE); 768 (embeddinggemma-2) | 512 tokens (BGE en); 8,192 (qwen3, gemma-2) | Yes (REST) | embeddinggemma-300m deprecation dated 2026-11-20; catalogue and pricing disagree on gemma models |
| Voyage AI (Atlas) | Free Tier without a payment method (stated) | 200M tokens a model; reset not stated | Yes | 1024 by default (256 to 2048) | 32,000 | Yes (HTTP, Python SDK) | Card-less rate limits and behaviour after free tokens not stated |
| Gemini API | Free tier; no card implied, not stated | Price free; rate limits behind sign-in | Likely; **not confirmed** | 3072 by default (128 to 3072) | 2,048 / 8,192 | Yes | Free-tier content used to improve Google products |
| Jina AI | Free key; card only to buy more | Amount **not confirmed** | Likely; **not confirmed** | 768 or 1024 (v5 omni) | 8K to 32K | Yes | Free amount and limits differ between Jina pages |
| Cohere trial | Free; card not stated | 1,000 calls a month | Ingestion yes, public queries no | not checked | not checked | Yes | No production or commercial use |
| HF Inference Providers | No (free users must buy credits) | None | No | n/a | n/a | n/a | Fails zero spend |
| Local bge-small / MiniLM (server) | Yes (MIT / Apache-2.0) | None | Yes | 384 | 512 / 256 word pieces | Yes, same process | RAM and cold-start cost on a free host not confirmed |
| Transformers.js (browser) | Yes (Apache-2.0) | None | Ingestion would still run on the server | 384 | as model | No: MCP queries arrive at the server | 23 MB download per customer |
| Postgres full-text on Neon | Yes, no card (stated) | Neon Free limits | Yes | n/a | n/a | Yes | `ts_rank` has no IDF (not BM25) |

## Contradictions with plan.md

This section compares the note with plan.md as it stood on 2026-11-20. The plan has changed since.

Section 10:
1. "Claude has no embedding model": **confirmed**. The plan leaves out that Anthropic's docs recommend Voyage AI, which has a free tier. That is a gap, not a contradiction.
2. "Options are Workers AI ... or keyword search first": incomplete rather than wrong. Voyage AI, the Gemini API, Jina AI and a local model in the backend also have a zero-spend path. Each has an unconfirmed point (see the comparison).
3. "Workers AI 10,000 neurons a day, including embedding ... models": **confirmed**. "Workers free plan 100,000 requests a day and 10 ms CPU": **confirmed**. "Neon free Postgres supports pgvector": **confirmed** (pgvector 0.8.7, all plans).
4. "Render free web service sleeps after 15 minutes idle and takes about a minute to wake": **confirmed** (https://render.com/docs/free). The pages read for this note do not state the free RAM. The [hosting research](./hosting-free-tiers.md) found 512 MB on Render's pricing page, so spike check 4 starts from that figure.
5. Not in section 10, which only mentions the backend sleeping: the Neon Free compute also scales to zero after 5 minutes idle and cannot be kept awake (https://neon.com/docs/introduction/plans). So a document search after idle time can wake the database as well as the backend. The cold-start spike should measure both.

Elsewhere in plan.md:
6. Section 7 privacy notice: "An AI model provider processes your messages." If query text goes to a hosted embedding API, a second provider processes it. On the Gemini free tier, that content is used to improve Google products (https://aistudio.google.com/docs/pricing). The notice would need to change for any hosted source; a local model avoids this.
7. Section 6.3 passage size: about 200 words is roughly 260 tokens at my assumed ratio. That is over `all-MiniLM-L6-v2`'s 256 word-piece limit, so the end of a passage could be cut off (https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). The 512-token BGE models are not affected.
8. M4 "Keyword search (Postgres full-text) as the baseline": works on Neon Free. Postgres ranking is not BM25 (https://www.postgresql.org/docs/current/textsearch-controls.html), and Neon's BM25 extension `pg_search` is unavailable. If the owner expects BM25 as the baseline, the replacement `lakebase_text` has no stated Free-plan status.

## Not confirmed (summary)

- Cloudflare: that signup and Workers AI need no card; whether there is a per-request neuron minimum; dims for bge-m3, qwen3 and plamo on Cloudflare's pages; why the catalogue and pricing pages list different gemma models.
- Voyage AI: whether the 200M tokens reset; rate limits for the card-less Free Tier; what happens when free tokens run out without a card.
- Gemini API: free-tier embedding rate limits; a written "no card" statement.
- Jina AI: free-token amount and which rate limits apply.
- Mistral: whether a free embedding API exists.
- RAM a local embedding model needs on a free Python host; Render free RAM (not on the pages read for this note; the hosting research gives 512 MB).
- Neon: whether `lakebase_text` (BM25) is on the Free plan.
