# AGENTS.md — working in Knotbase

Knotbase is a self-hosted RAG chatbot builder. The repository contains a React/Vite dashboard,
an embeddable widget, and a Python/FastAPI backend. Keep changes small, verify them quickly, and
make this file agree with the code when the project structure changes.

## Working principles

- Prefer small, reversible changes. Read files back after mechanical edits before trusting them.
- For a bug, write a focused regression test first when practical. For a feature, add a meaningful
  test close to the implementation. Do not add tests that merely mirror trivial implementation
  details.
- Run the checks relevant to the files changed. A type check or syntax check alone is not enough
  for behavior that can be exercised through the app.
- Refactor code that is already in the change only when the refactor makes the requested work
  clearer. Avoid speculative abstractions, provider frameworks, and configuration switches.
- Keep module exports and public APIs small. Cross-tenant access, provider-key handling, URL
  fetching, and other security-sensitive behavior require regression coverage.
- Do not commit secrets, local `.env` files, database files, crawl output, avatars, or generated
  frontend output unless the task explicitly requires it.

## Repository layout

The backend and frontend run as separate local processes. In production, the root `Dockerfile`
builds the Vite app and the FastAPI app into one image; FastAPI serves the built frontend and the
`/api/*` routes.

```
backend/
  main.py                         FastAPI app, middleware, routers, health check, static SPA fallback
  config.py                       environment variables, database URL normalization, provider registry
  db.py                           SQLAlchemy models, sessions, ownership-scoped data helpers
  auth.py                         JWT authentication, password hashing, request ownership helpers
  analytics.py                    channel funnel event persistence and aggregation
  ingestion.py                    Crawl4AI URL/PDF ingestion and background task helpers
  knowledge.py                    filesystem Markdown knowledge store
  rag.py                          file-level BM25 retrieval, cached index, and grounded prompts
  recrawl.py                      scheduled website recrawls started from the app lifespan
  routers/
    admin.py                      user administration and support impersonation for ADMIN_EMAIL
    auth.py                       registration and login
    chatbots.py                   assistant CRUD, recrawl, stats, chat exports, appearance
    knowledge.py                  Markdown file editor and queued URL/file sources
    providers.py                  provider registry and model discovery
    public.py                     unauthenticated widget endpoints and streamed chat
    whatsapp.py                   signed Meta webhooks and WhatsApp Cloud API replies
  migrations/                     Alembic revisions; the schema's only source of truth
  lib/
    avatars.py, encryption.py     stored images and encrypted credentials
    assistant_summary.py          API-facing assistant summaries and status
    intents.py                    private fallback and LLM-assisted analytics intent labels
    link_tracking.py              channel-specific UTM attribution for assistant CTA links
    site_layout.py                crawler layout extraction helpers
    system_prompt.py              assistant prompt construction and the owner's prompt additions
    validation.py                  shared input validation helpers
    website_title.py              website title discovery
  crawler/
    __main__.py                   `python -m backend.crawler` entry point
    downloader.py, fetcher.py     Crawl4AI deep-crawl orchestration and configuration
    config.py, layout.py          crawl limits and layout extraction
    ssrf.py                       standalone SSRF guard
  tests/                           backend unit tests (test_*.py)

frontend/
  src/main.tsx                    BrowserRouter, QueryClientProvider, theme provider, route table
  src/app/                        app shell and `/assistants` route parsing
  src/features/auth/              auth API, session hook, login/register UI
  src/features/admin/             restricted user administration and support login UI
  src/features/landing/           unauthenticated self-hosting landing page and footer
  src/features/assistants/        assistant API, TanStack Query hooks, dashboard, knowledge, test chat
  src/components/ui/              shared Flowbite React wrappers
  src/components/MarkdownContent.tsx  safe assistant Markdown renderer
  src/hooks/                      cross-feature hooks such as theme handling
  src/lib/                        auth headers, query client, and shared utilities
  src/types/                      shared TypeScript types
  src/public/chatbot-widget.js    plain JavaScript embeddable widget, copied to the build root
  src/public/sw.js                service worker used by the widget
  tests/                           Vitest tests for routes and Markdown rendering
  vite.config.ts                  Vite plugins, `@` alias, public directory, backend proxy
  vitest.config.ts                Vitest environment and test file selection
```

## Runtime and commands

Python is pinned to `>=3.14` in `pyproject.toml`; the repository’s configured PyCharm environment
is `.venv`. The container uses Python 3.14 and Node 22. Frontend dependencies are installed with
npm from `frontend/package-lock.json`.

Install and run locally:

```bash
cp .env.example .env
cd frontend && npm ci
cd ..
uv pip install -r backend/requirements.txt
playwright install chromium
./dev.sh
```

`./dev.sh` starts `uvicorn backend.main:app --reload` on port 8000 and `npm run dev` on port
5173. Vite proxies relative `/api` requests to `BACKEND_URL`, defaulting to
`http://localhost:8000`. They can also be run separately with those commands.

Frontend scripts are defined in `frontend/package.json`:

```bash
cd frontend
npm run lint    # TypeScript compiler, --noEmit; this is not an ESLint command
npm test        # Vitest run
npm run build   # Vite production build in dist/
```

Backend tests use the standard library `unittest` and do not have a pytest configuration. The
default PostgreSQL URL requires the `psycopg` dependency and a reachable database. SQLite can be
used for isolated local tests by setting an explicit `sqlite://` URL.

The schema is managed by Alembic. `init_db()` runs `alembic upgrade head` at startup, and stamps
revision `0001` first when it finds tables but no `alembic_version` — the state a database created
by the earlier `Base.metadata.create_all` is in. There is no separate deploy step. Adding or
changing a column therefore means adding a revision under `backend/migrations/versions/`. Verify it
with `alembic check`, which reports any model the revisions do not describe — but point it at a
clean database, because a long-lived development database still carries tables and columns from
earlier versions of the app (`chunks`, `knowledge`, `knowledge_files`, `group_*`, and the
`greeting`/`default_message`/`fallback_message` columns), and `check` reports every one of those as
drift:

```bash
DATABASE_URL=sqlite:///./data/alembic-check.db .venv/bin/python -m alembic upgrade head
DATABASE_URL=sqlite:///./data/alembic-check.db .venv/bin/python -m alembic check
```

Keep revisions additive: a Dokku deploy briefly runs the previous container against the new schema,
which is safe only while old code can ignore what was added. Those stale tables are harmless and
deliberately left in place; dropping them would need a revision that tolerates their absence on
databases that never had them.

```bash
.venv/bin/python -m unittest discover -s backend -p 'test_*.py' -v
.venv/bin/python -m unittest backend.tests.test_ssrf -v
```

Use the Python executable selected by the project environment when it differs from `.venv/bin/python`.
For a crawl or API behavior change, exercise the relevant request or crawler path as well as the
focused unit tests. A live crawl requires Chromium and should use a public test URL.

## Frontend conventions

The dashboard is a React 19 + TypeScript app built with Vite, Tailwind CSS 4, Flowbite React,
Radix primitives, Lucide icons, and `motion`. `@/` resolves to `frontend/src`. Keep feature code
in its feature directory; put genuinely shared code in `components`, `hooks`, `lib`, or `types`.

Use the existing wrappers in `src/components/ui/` before introducing a new component-level stack
of classes. They preserve the Flowbite visual language while exposing the application’s shared
variants. `src/index.css` owns the Tailwind imports, dark-mode variant, and shared `--brutal-*`
theme tokens. Keep light and dark token values usable together. The project has a shadcn
`components.json`, but the current wrappers are Flowbite-based; do not describe or introduce them
as a separate BrutxUI installation.

Use TanStack Query for server state. Feature `api.ts` files contain React-free fetch functions and
feature `hooks.ts` files wrap them in `useQuery`/`useMutation`. Invalidate or update query data
after mutations, and use `refetchInterval` for status polling. `useSession` is intentionally a
plain client-state hook because it persists the JWT and user in `localStorage` under
`knotbase_token` and `knotbase_user`.

Use `react-hook-form` with `zod` for forms. When login and signup need different schemas, keep the
forms isolated or remount the form for the active mode instead of sharing a mutable resolver.
Authenticated requests should use `authHeaders()` from `src/lib/api`; downloads opened through a
link use `withToken()` because they cannot set an Authorization header.

Routes are declared in `src/main.tsx` and interpreted by `src/app/routes.ts`. Assistant pages use
`/assistants/:assistantId/:tab`, with `test` as the default tab. Preserve BrowserRouter’s SPA
fallback when changing route handling or deployment rewrites.

The widget in `src/public/chatbot-widget.js` is plain JavaScript and has no React dependency or
separate source build. It reads `window.BotConfig`, calls `/api/public/*`, renders streamed SSE
responses, and stores visitor identity/history in `localStorage`. Keep untrusted values escaped;
the widget’s Markdown renderer and the React `MarkdownContent` component are security-sensitive.

## Backend conventions

The backend is one FastAPI application. Register routers in `backend/main.py`; keep route-specific
logic in `backend/routers/` and shared behavior in the existing backend modules. Use SQLAlchemy
helpers in `backend/db.py` for persistence and scope authenticated queries through the ownership
helpers in `backend/auth.py`.

The default database is PostgreSQL through `DATABASE_URL`, using the `psycopg` driver. The config
normalizes Dokku-style `postgres://` and `postgresql://` URLs. SQLAlchemy still supports an
explicit `sqlite://` URL for local tests or isolated development. Persistent files belong under
`data/`. PostgreSQL stores users, assistants, source status, messages, and channel funnel events. Markdown under
`data/crawls/<chatbotId>/<sourceId>/` is the authoritative knowledge corpus; avatars, crawler
layout metadata, and widget icons also remain on the filesystem.

Authentication is JWT-based and is enabled by default. `DISABLE_AUTH=true` provides a
single-tenant local mode. Authenticated routes must use `find_chatbot_for_request()` or the
equivalent ownership-scoped helper. `/api/public/*` is intentionally unauthenticated because the
embed widget uses it; expose only public chatbot data there. `ADMIN_EMAIL` names the one account
that may administer users; it reaches the dashboard as `isAdmin` on the session user and may request
a sign-in link while registrations are closed. Knotbase is self-hosted open source: keep operator
details (emails, domains, hosts, analytics) in environment variables, never in code or docs.

Assistant owners can add two free texts per assistant, stored on `chatbots` and assembled in
`backend/lib/system_prompt.py`: one placed in the system prompt before the non-disclosure
paragraph and the knowledge block, one appended behind a labelled fence to the current outgoing
message only. That fence is always sent: it opens with `STANDARD_USER_PROMPT`, the
conversational-style instruction every assistant shares, and the owner's text follows it. Keep the
knowledge block last and keep a guardrail after the owner's text; never rewrite replayed history
or the persisted message, and never expose either field through
`get_chatbot_appearance()`, which also answers the public widget endpoint.

Provider configuration supports the platform OpenRouter defaults from `OPENROUTER_API_KEY`,
`OPENROUTER_BASE_URL`, `DEFAULT_CHAT_MODEL` and its paid `FALLBACK_CHAT_MODEL`, plus optional per-assistant provider/model/base
URL/API-key settings. API keys are encrypted before storage and must never appear in assistant
summaries, embed configuration, logs, or frontend query data. `DAILY_MESSAGE_LIMIT_PER_BOT` is the
environment-configured public-chat abuse guard.

Knowledge ingestion is queued through FastAPI background tasks. URL ingestion validates the initial
URL and browser requests with the standalone SSRF guard, then uses Crawl4AI's built-in BFS deep
crawl, domain/content-type filters, pruning content filter, Markdown generator, and LXML scraper.
Website-learned Markdown is read-only in the dashboard. Owners add separate custom Markdown through
the in-app editor; file uploads are rejected. A website recrawl replaces only its URL source
directory and must preserve custom Markdown sources. `backend/recrawl.py` recrawls URL sources older
than `RECRAWL_INTERVAL_HOURS` from a loop in the app lifespan; every recrawl, manual or scheduled, of
an existing source goes through `claim_source_crawl()` so one assistant never crawls twice at once.
At chat time the current
Markdown files are split in memory with LlamaIndex `SentenceSplitter` and scored with BM25, but
retrieval selects whole files: chunk scores are aggregated per file, and each sufficiently relevant
file receives a portion of the prompt budget proportional to its score — whole when it fits, its
matching sections when it does not. The current message is the primary query and the recent
conversation a secondary one, so a new topic outranks the previous one while follow-ups still reach
the pages they refer to. Retrieval errs towards sending more pages rather than fewer. The index is
held in memory per assistant and rebuilt when the corpus fingerprint changes; there is no
persisted chunk index or vector database.

The crawler modules support both package imports (`backend.crawler.downloader`) and direct utility
execution. Preserve the existing `try` sibling import / `except ImportError` package import form
in crawler modules when changing imports, because `backend.crawler` can be run as a module or
through the direct crawler scripts.

## Security and verification

Security-sensitive changes must include a test that fails without the protection. In particular:

- keep SSRF checks for the initial URL, redirects, and browser page requests;
- keep JWT ownership checks on every private assistant, source, message, and settings operation;
- validate provider base URLs and never return decrypted keys to public or summary endpoints;
- render assistant/user content as text or safely constrained Markdown and reject unsafe links;
- keep crawled website knowledge out of the editable custom-Markdown API and preserve image validation/storage behavior.

Before handing off a change, run the relevant focused tests and, for normal application changes,
the full frontend and backend checks:

```bash
cd frontend && npm run lint && npm test && npm run build
cd .. && .venv/bin/python -m unittest discover -s backend -p 'test_*.py' -v
```

The root `Dockerfile` is the production packaging path. It runs `npm ci` and `npm run build`,
installs `backend/requirements.txt`, installs Chromium for crawl4ai, copies the built frontend
and `alembic.ini` into the runtime image, and starts `uvicorn backend.main:app` on `${PORT:-8000}`.
Anything outside `backend/` that the running app reads must be copied explicitly; `init_db()` also
tolerates a missing `alembic.ini`, since that file only carries logging and CLI settings. Dokku
deployments need PostgreSQL linked to the app and persistent storage mounted at `/app/data`.
`docker-compose.yml` runs the same image with a PostgreSQL service for self-hosting; `.env.example`
documents every setting with no real values.

Keep commits scoped to one logical change and describe why the change exists. Product scope lives
in `docs/MVP_PLAN.md`; future ideas belong in `docs/FUTURE.md`; architecture facts belong in
`docs/ARCHITECTURE.md`.
