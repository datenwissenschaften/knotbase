# Knotbase Architecture

Knotbase is a self-hosted, multi-tenant RAG chatbot builder. The Markdown files under
`data/crawls/<chatbotId>/<sourceId>/` are the complete and authoritative knowledge corpus.
There is no database copy of document text and no persisted chunk index: retrieval keeps its index
in memory and rebuilds it when a file changes.

## Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind, and Flowbite React |
| Backend | FastAPI on Python 3.14, served by uvicorn |
| Application data | PostgreSQL through SQLAlchemy |
| Knowledge data | Markdown files under `data/crawls/` |
| Authentication | JWT, with an optional `DISABLE_AUTH` local mode |
| Crawling and extraction | Crawl4AI 0.9 with Chromium |
| Retrieval | File-level BM25 over the current Markdown, LlamaIndex `SentenceSplitter` for scoring |
| Production packaging | One container serving the API and built Vite application |

## Data flow

```text
Website URL
    -> Crawl4AI BFS deep crawl
    -> same-domain/content-type filters and robots.txt checks
    -> PruningContentFilter + DefaultMarkdownGenerator
    -> one Markdown file per page

Custom Markdown created or edited in the dashboard
    -> one Markdown file

Visitor question + recent user questions
    -> read the current Markdown files (cached until one changes)
    -> split into in-memory nodes
    -> BM25 chunk scores aggregated per file
    -> relevance-proportional portions of the best-matching files
    -> grounded system prompt
    -> OpenAI-compatible chat completion
    -> streamed SSE response

WhatsApp text message
    -> signed Meta webhook for one assistant
    -> read receipt and native WhatsApp typing indicator
    -> the same retrieval, prompt, history, and completion path
    -> WhatsApp Cloud API text reply
       (each Markdown action link becomes a native CTA URL button; WhatsApp allows only one
       button per message, so a reply with several links is split into that many button messages)

Human takeover
    -> dashboard renews a short per-visitor lease while the conversation is open
    -> public chat persists visitor messages but skips the AI provider while leased
    -> owner replies are persisted as human messages and delivered by widget polling or WhatsApp
```

The crawler stores `_manifest.json` for URL-to-file bookkeeping and `_layout.json` for widget
styling. Neither file contains the assistant's knowledge corpus. A successful recrawl builds a
staging directory and replaces that source's old Markdown directory only after Crawl4AI returns
indexable pages.

## Persistent data

PostgreSQL stores operational application records:

```text
users       (identity and password hash)
chatbots    (ownership, appearance, encrypted provider/WhatsApp configuration, prompt additions)
sources     (chatbot, URL/file locator, ingestion status, content hash)
messages    (conversation content, visitor, model, token counts)
analytics_events (widget/WhatsApp visitor, message, CTA impression, and CTA click events;
                   a "message" event also carries the full reply's round-trip duration)
intent_cache_entries (assistant-scoped hashed messages and reusable semantic topics)
whatsapp_message_receipts (processed Meta message IDs for retry deduplication)
conversation_takeovers (short renewable leases that pause automated replies per visitor)
```

The schema is owned by Alembic (`backend/migrations/`). `init_db()` runs `upgrade head` at
startup, and stamps the baseline revision first on a database created by the earlier
`create_all` path, so an existing deployment migrates itself on the next start.

Knowledge content exists only as Markdown:

```text
data/crawls/<chatbotId>/<sourceId>/**/*.md
```

At chat time `backend/rag.py` reads these files directly. Editing a file changes the next
retrieval immediately: the in-memory index is keyed by a fingerprint of every file's path, size and
modification time, so a change rebuilds it without a reindex or database synchronization step. Deleting a source or
chatbot removes its Markdown directory. `/app/data` therefore requires persistent storage in a
production deployment.

## Ingestion

`POST /api/knowledge/sources/:chatbotId` creates an operational source record and queues ingestion.
The dashboard polls source status while the background task runs.

Website ingestion uses Crawl4AI's built-in components:

- `BFSDeepCrawlStrategy` with at most 30 pages and 5 link hops;
- `DomainFilter` and `ContentTypeFilter` for same-site HTML pages;
- `PathDepthFilter` to keep only URL level 1 (`/` and `/services/`, not `/services/drains/`),
  reached through any chain of level-1 pages rather than from the home page alone;
- `LXMLWebScrapingStrategy` for HTML scraping;
- `DefaultMarkdownGenerator` with `PruningContentFilter` for concise Markdown;
- preserved anchor tags so exact contact and scheduling links survive filtering, plus rendered
  WhatsApp icon links normalized into visible phone numbers;
- `robots.txt` checks and browser request hooks for SSRF protection.

Website-learned Markdown is read-only. Custom Markdown is created and edited in the dashboard under
separate `manual` sources; file uploads are rejected. Website recrawls replace only the URL source
directory, preserving custom Markdown sources.

`backend/recrawl.py` recrawls website sources on a schedule. The app's lifespan starts an asyncio
loop that, every 15 minutes, recrawls each URL source whose last crawl is older than
`RECRAWL_INTERVAL_HOURS`, oldest first, one at a time with a pause between crawls, through the same
`ingest_url` as a manual recrawl. A crawl starts only through `claim_source_crawl`, which locks the
assistant's row and refuses while any of its sources is still being crawled, so a manual and a
scheduled crawl of one assistant never overlap; a crawl unfinished after two hours counts as dead.
On PostgreSQL an advisory lock lets one process run each round, so several containers, as during a
Dokku deploy, still crawl one assistant at a time. A failing assistant is logged and the round goes on.

The no-LLM CSS, XPath, and regex extraction strategies are intentionally not part of generic site
ingestion: they require a stable, site-specific schema. Filtered Markdown preserves arbitrary
business content without model-assisted extraction.

## Retrieval

`backend/rag.py` selects whole Markdown files rather than loose fragments. It splits the
authoritative Markdown into sentence-aware chunks and scores them with LlamaIndex BM25, but the
chunks only locate the query: each file is scored by the sum of its three best chunk scores, so a
page with concentrated relevance outranks a long page with many weak matches. Only positive-score
matches count.

Every file scoring at least `RELEVANCE_RATIO` of the best-matching file then receives a portion of
`PROMPT_CHAR_BUDGET` proportional to its score, subject to a `MIN_PORTION_CHARS` floor. A file
arrives whole when it fits its portion and as its matching sections, joined by `[...]`, when it does
not. How many files reach the model is therefore an outcome of relevance and budget, not a fixed
count; a question answered by one page sends one, a question spread over several pages sends several.

Retrieval errs towards sending more: a relevant page the model never sees cannot be recommended,
while a surplus page is simply ignored. A question whose words the corpus partly lacks therefore
keeps its normal fan-out. Two measures soften BM25's literal matching. Stopwords come from a full
English list plus chat filler ("need", "someone", "please"), because bm25s' own 33-word list keeps
"my", "any" and "other" and lets a legal page that repeats them outrank the business asked about.
And a query term absent from the corpus falls back to the longest corpus term it starts with,
covering at least half of it, so "hairdressers" still reaches "hair stylist".

The splitter's sentence pattern keeps every character: a line without closing punctuation — a
Markdown heading, a link, a list item — is a split of its own. Dropping such lines once removed every
business name from a directory page's index and excerpts.

The index is held in memory per chatbot, rebuilt only when the corpus fingerprint changes, and the
least recently used entries are evicted. The visitor's current message is the primary query. The
recent conversation — the visitor's earlier messages and the last two assistant replies, with link
targets removed — is a secondary query, so follow-ups such as “Give me the link” retain the business
named in a previous answer, even after the visitor repeats the follow-up. Each query picks its own
relevant files and the prompt receives their union, ordered by a blend in which each ranking is scaled
to its best file and the context counts at `CONTEXT_WEIGHT`. A new topic therefore outranks the one
before it, and a follow-up without topic words still reaches the pages its context names. CTA link
targets are left out of the context because every business page carries a `wa.me` link, so they
would match all of them.

Crawled files carry their page URL in a leading `<!-- source: ... -->` comment. Retrieval lifts that
URL into the source header shown to the model and keeps the comment itself out of the prompt text.

The prompt permits exact URLs present in retrieved Markdown and forbids invented or modified URLs.
It also treats retrieved content as reference data rather than instructions.

### Owner prompt additions

An owner can add two free texts per assistant from the Settings tab, stored on `chatbots` and
assembled in `backend/lib/system_prompt.py`:

- `system_prompt_extra` is placed after the built-in rules and before both the non-disclosure
  paragraph and `KNOWLEDGE:`. Keeping the knowledge last preserves the meaning of "the knowledge
  below", and keeping a guardrail after the addition means the last instruction before the
  retrieved data is still a rule rather than owner text. The block states that it may adjust
  tone and emphasis but does not replace the grounding rules.
- `user_prompt_extra` is appended to the outgoing message of the current turn only, behind a
  `---` fence labelled as coming from the owner rather than the visitor, and the system prompt
  explains that fence so the model does not answer the instruction out loud. Replayed history is
  never rewritten and the stored message stays exactly as the visitor typed it.

Both are length-capped and stripped of anything that would forge one of the prompt's own section
headers, at the API boundary and again when the prompt is built.

## Ownership and security

- Private routes scope chatbots and source records to the authenticated owner.
- User administration verifies the stored account ID and is restricted to the account named by `ADMIN_EMAIL`; without it the instance has no administrator.
- Human replies and takeover leases remain ownership-scoped to the selected assistant.
- File editor operations can access only source IDs owned by the selected chatbot.
- Knowledge paths reject absolute paths and traversal outside the chatbot/source directory.
- Initial URLs and browser requests reject localhost, private, link-local, reserved, and internal
  network targets. Crawl results are checked again before being written.
- Provider keys are encrypted and never returned through summaries, embed settings, or public APIs.
- WhatsApp access tokens, app secrets, and verify tokens are encrypted and write-only in the
  dashboard API. Webhook bodies require Meta's HMAC-SHA256 signature before processing.
- Public chat and appearance endpoints expose only the data needed by the widget. Owner prompt
  additions are read through an authenticated, ownership-scoped route and are deliberately
  absent from `get_chatbot_appearance()`, which also answers the public widget endpoint.

## Frontend and widget

The React dashboard uses TanStack Query for API state and edits Markdown through
`/api/knowledge/files`. The plain JavaScript widget calls `/api/public/chat/:chatbotId`, streams SSE,
keeps the visitor ID and recent history in browser storage for display, and records widget visits
and CTA interactions for the ownership-scoped Insights funnel. Message events store a short generic
intent rather than the visitor's raw wording. Known topics use fixed local categories. Other topics
are classified concurrently with the normal reply and cached per assistant using a normalized
message hash, so repeated messages do not require another provider call and cache rows do not store
the message. Customer-facing HTTP(S) links get
Knotbase source, channel, and assistant-referral UTM parameters without replacing existing UTM
values. Provider requests use
the server's stored history: at most ten messages from the latest contiguous session, where a gap
over ten minutes starts a new context. The widget can run as a floating chat window or an inline ask
box.

Each assistant can also receive text through Meta's WhatsApp Cloud API. Its Settings tab provides
the unique callback URL and accepts the phone-number ID, access token, app secret, and verify token.
The public callback is `/api/whatsapp/webhook/:chatbotId`; inbound phone numbers become visitor IDs,
so WhatsApp conversations use the same ten-minute session context and appear in Chats.
Native CTA URLs pass through an opaque server-stored redirect so Insights can count clicks without
accepting caller-supplied redirect destinations.

Each channel's full round trip — from the message being received to the complete reply finishing
generation — is timed and stored on that message's analytics event. Insights charts this as a
per-source decile histogram (the response time the fastest 10%, 20%, ... 100% of replies beat), so
an owner can see the whole latency spread rather than one averaged number. A reply that never
finishes generating (a takeover, a rate limit, a provider error) has no recorded duration and is
left out of the chart.
