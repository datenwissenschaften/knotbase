<h1 align="center">Knotbase</h1>

<p align="center">
  <strong>An open-source chatbot for your website, running on your own server.</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow?style=flat-square" alt="License: MIT" /></a>
  <a href="https://github.com/datenwissenschaften/knotbase/releases"><img src="https://img.shields.io/github/v/release/datenwissenschaften/knotbase?style=flat-square&logo=github" alt="Release" /></a>
  <img src="https://img.shields.io/badge/Python-3.14%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.14+" />
  <img src="https://img.shields.io/badge/Node-22-339933?style=flat-square&logo=node.js&logoColor=white" alt="Node 22" />
</p>

Knotbase is a self-hosted RAG chatbot platform. Point it at a website, and Crawl4AI turns the pages into
Markdown on your own disk. Visitors ask questions in an embeddable widget (two lines of HTML) or over
WhatsApp, and the answers are grounded in that Markdown with any OpenAI-compatible model: OpenRouter,
OpenAI, Groq, Ollama, vLLM or LM Studio. Chats are grouped by visitor and exportable.

Everything runs from this repository: one Docker image for the FastAPI backend and the React dashboard,
plus PostgreSQL. There is no hosted service, account or licence key behind it.

## Features

- **Website crawling** with Crawl4AI deep crawls, SSRF protection and read-only crawled Markdown, plus
  custom Markdown written in the dashboard. Websites are recrawled automatically, daily by default.
- **Grounded answers** from file-level BM25 retrieval over the current Markdown; no vector database.
- **Embeddable widget**, floating or inline, styled from the crawled site, with streamed replies.
- **WhatsApp Cloud API** channel with signed webhooks and encrypted, write-only credentials.
- **Any OpenAI-compatible provider** per assistant, with API keys encrypted at rest (AES-256-GCM).
- **Insights**: channel funnel, message intents, latency, and CSV/JSON chat export.
- **Developer API** for sending messages to an assistant with a per-assistant key.
- **Multi-user** with passwordless email sign-in, or a single-owner mode without login.

## Quickstart with Docker Compose

You need Docker and an [OpenRouter](https://openrouter.ai/keys) API key.

```bash
git clone https://github.com/datenwissenschaften/knotbase.git
cd knotbase
cp .env.example .env
```

Fill in the required values in `.env`:

```bash
JWT_SECRET=<output of: openssl rand -hex 32>
POSTGRES_PASSWORD=<output of: openssl rand -hex 16>
OPENROUTER_API_KEY=sk-or-v1-...
ADMIN_EMAIL=you@retrospeedlab.com
```

Start it:

```bash
docker compose up --build
```

Open <http://localhost:8000>, choose **Log in** and enter your `ADMIN_EMAIL`. Without SMTP settings the
sign-in link is printed to the log (`docker compose logs app`); open it in the browser. Crawled
knowledge, avatars and the database live in the `knotbase-data` and `postgres-data` volumes.

## Example: a RetroSpeedLab assistant

RetroSpeedLab wants a bot that answers questions about its website and its documentation.

1. **Create the assistant.** In the dashboard choose **New assistant** and enter
   `https://www.retrospeedlab.com`. Knotbase names the assistant from the site title, crawls it and
   shows the status until the knowledge is `indexed`.
2. **Add the documentation.** The dashboard crawls one website per assistant, so add
   `https://docs.retrospeedlab.com` as a second source through the API. Take the access token from the
   browser's `localStorage` key `knotbase_token` while signed in:

   ```bash
   curl -X POST http://localhost:8000/api/knowledge/sources/BOT_ID \
     -H "Authorization: Bearer $KNOTBASE_TOKEN" -F url=https://docs.retrospeedlab.com
   ```

   Each crawl lands under `data/crawls/<assistant>/<source>/` as Markdown you can read in the
   **Knowledge** tab. Add custom Markdown there for anything the sites do not say.
3. **Try it.** The **Test** tab chats with the assistant, for example *"Which games does the AI
   speedrun on stream?"*. Answers come from the crawled pages, and the assistant says so when they hold no answer.
4. **Embed it.** Copy the snippet from the assistant's **Install** tab into the pages of
   www.retrospeedlab.com, before `</body>`. With Knotbase served at `https://knotbase.retrospeedlab.com`
   it looks like this:

   ```html
   <script>
     window.BotConfig = {
       chatUrl: "https://knotbase.retrospeedlab.com/api/public/chat/BOT_ID"
     };
   </script>
   <script src="https://knotbase.retrospeedlab.com/chatbot-widget.js" async></script>
   ```

   For an inline ask box inside docs.retrospeedlab.com instead of the floating bubble:

   ```html
   <div id="knotbase-chat"></div>
   <script>
     window.BotConfig = {
       chatUrl: "https://knotbase.retrospeedlab.com/api/public/chat/BOT_ID",
       mode: "inline",
       container: "#knotbase-chat"
     };
   </script>
   <script src="https://knotbase.retrospeedlab.com/chatbot-widget.js" async></script>
   ```

5. **Update** happens on its own: every website source is recrawled once its last crawl is older
   than `RECRAWL_INTERVAL_HOURS` (24 by default). Use **Update from website** in the Knowledge tab to
   recrawl the main website right away. Either way only that website's Markdown is replaced and
   custom Markdown is kept.

The widget needs a public `https://` address; `localhost` only works for testing on your own machine.

## Deploy on Dokku

The root `Dockerfile` builds the frontend and backend into one image that listens on `PORT`. Create the
app, link PostgreSQL (Dokku then sets `DATABASE_URL`) and mount persistent storage at `/app/data`:

```bash
dokku apps:create knotbase
dokku postgres:create knotbase-db
dokku postgres:link knotbase-db knotbase
dokku storage:ensure-directory knotbase
dokku storage:mount knotbase /var/lib/dokku/data/storage/knotbase:/app/data
dokku config:set knotbase JWT_SECRET=... OPENROUTER_API_KEY=... ADMIN_EMAIL=... \
  FRONTEND_URL=https://knotbase.retrospeedlab.com SMTP_HOST=... SMTP_USER=... SMTP_PASSWORD=... SMTP_FROM=...
git remote add dokku dokku@<your-dokku-host>:knotbase
git push dokku main
```

The container prepares `/app/data` and runs the app as an unprivileged user. Database migrations run
at startup, and the app recrawls websites on its own schedule, so no cron job is needed.

## Configuration

All settings are environment variables; `.env.example` lists every one with a comment.

| Variable | Purpose | Default |
|---|---|---|
| `JWT_SECRET` | Signs sessions and encrypts stored provider keys; required in the Docker image | — |
| `POSTGRES_PASSWORD` | Password of the PostgreSQL service in `docker-compose.yml` | — |
| `OPENROUTER_API_KEY` | Key for the default model of new assistants | — |
| `ADMIN_EMAIL` | Account that administers users and may sign in while registrations are closed | none |
| `ENABLE_REGISTRATIONS` | Let anyone create an account | `false` |
| `DISABLE_AUTH` | Single-owner mode without login | `false` |
| `FRONTEND_URL` | Public dashboard address used in sign-in links | `http://localhost:5173` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_USE_TLS` | Mail server for sign-in links; without `SMTP_HOST` links are logged | — |
| `SMTP_FROM` | Sender address, required with `SMTP_HOST` | — |
| `DATABASE_URL` | PostgreSQL (or `sqlite://` for local development) | `postgresql+psycopg://postgres:postgres@localhost:5432/knotbase` |
| `ENCRYPTION_KEY` | Separate key for stored provider keys instead of `JWT_SECRET` | `JWT_SECRET` |
| `OPENROUTER_BASE_URL` | OpenRouter API base URL | `https://openrouter.ai/api/v1` |
| `DEFAULT_CHAT_MODEL` | Default model of new assistants | `nvidia/nemotron-3-ultra-550b-a55b:free` |
| `DATA_DIR` | Where avatars, widget icons and crawled pages are kept | `./data` |
| `FALLBACK_CHAT_MODEL` | A second OpenRouter model tried when the default fails; empty means none | empty |
| `DAILY_MESSAGE_LIMIT_PER_BOT` | Public messages per assistant per day, an abuse guard; `0` disables | `300` |
| `MAX_CRAWL_PAGES`, `MAX_CRAWL_DEPTH`, `MAX_URL_PATH_SEGMENTS` | Crawl limits per website | `10`, `2`, `1` |
| `RECRAWL_INTERVAL_HOURS` | Recrawl a website once its last crawl is this many hours old; `0` turns scheduled recrawls off | `24` |
| `WHATSAPP_GRAPH_API_VERSION` | Meta Graph API version for WhatsApp replies | `v26.0` |
| `PORT` | Port the container listens on | `8000` |

## Local development

Requirements: Python 3.14 with [uv](https://docs.astral.sh/uv/), a C compiler (some retrieval
dependencies build from source on Python 3.14), and Node.js 22.

```bash
cp .env.example .env          # set JWT_SECRET; DATABASE_URL defaults to SQLite under data/
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
.venv/bin/python -m playwright install --with-deps chromium
(cd frontend && npm ci)
./dev.sh                      # backend on :8000, dashboard on http://localhost:5173
```

Set `FRONTEND_URL=http://localhost:5173` for sign-in links during development.

Checks:

```bash
(cd frontend && npm run lint && npm test && npm run build)
.venv/bin/python -m unittest discover -s backend -p 'test_*.py'
```

`AGENTS.md` describes the code layout and conventions, `docs/ARCHITECTURE.md` the design.

## Retrieval Backend

The Markdown files under `data/crawls/<chatbotId>/<sourceId>/` are the single source of truth. [Crawl4AI](https://docs.crawl4ai.com/) deep-crawls websites and writes filtered Markdown with exact links preserved. Custom Markdown is created and edited separately in the dashboard. At chat time `backend/rag.py` splits the current files into temporary LlamaIndex nodes and scores them with `BM25Retriever`, but ranks and selects whole **files**: each file is scored from its three best chunk scores, and every file scoring at least `RELEVANCE_RATIO` of the best match receives a share of `PROMPT_CHAR_BUDGET` proportional to its score. A file is sent whole when it fits its share and as its matching sections when it does not, so the number of files behind an answer follows the question rather than a fixed constant. Crawled files also carry a `<!-- source: URL -->` header, which becomes the page URL shown to the model instead of prompt noise.

Retrieval also measures how much of the question the corpus covers, weighting each query term by inverse document frequency and taking the share carried by terms that appear anywhere in the corpus. When a question's defining word is absent — "do you sell pizza?" — fanning out would only add pages matching its filler words, so the closest page is sent alone under `THIN_CHAR_BUDGET`. It narrows rather than refuses, since BM25 cannot match synonyms. On the bundled sample corpus this leaves answerable questions unchanged and cuts unanswerable ones by roughly 89%.

The index is kept in memory per assistant and rebuilt when a fingerprint of the corpus (each file's path, size and modification time) changes. Nothing is reindexed by hand or copied into PostgreSQL, so a dashboard edit still applies to the next request.


## API Reference

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/chatbots` | Create bot |
| `GET` | `/api/chatbots` | List bots |
| `PATCH` | `/api/chatbots/:id` | Optional avatar/icon + provider, prompt additions, and write-only WhatsApp credentials |
| `GET` | `/api/chatbots/:id/appearance` | Get appearance (`backend/db.py`) |
| `GET` | `/api/chatbots/:id/prompt-extras` | Get the owner's prompt additions and their length limits |
| `GET` | `/api/chatbots/:id/whatsapp` | Get WhatsApp configuration state without returning secrets |
| `GET` | `/api/chatbots/:id/messages?limit=200` | Grouped messages |
| `GET` | `/api/chatbots/:id/stats` | `total/users` |
| `GET` | `/api/chatbots/:id/messages/export?format=csv\|json` | Export |
| `GET` | `/api/knowledge/sources?chatbotId=ID` | List sources |
| `POST` | `/api/knowledge/sources/:chatbotId` | Add a website (form field `url`) → `queued` |
| `DELETE` | `/api/knowledge/sources/:sourceId?chatbotId=ID` | Delete source + Markdown |
| `GET` | `/api/knowledge/files?chatbotId=ID` | List authoritative Markdown files |
| `POST` | `/api/knowledge/files` | Create a Markdown file |
| `PATCH` | `/api/knowledge/files/:fileId` | Rename or edit a Markdown file |
| `DELETE` | `/api/knowledge/files/:fileId?chatbotId=ID` | Delete a Markdown file |
| `POST` | `/api/public/chat/:chatbotId` | SSE chat `{message, visitorId}` → `data: {token\|error}` + `data: [DONE]` |
| `GET, POST` | `/api/whatsapp/webhook/:chatbotId` | Meta verification and signed inbound WhatsApp events |
| `GET` | `/api/public/avatar/:chatbotId` | Avatar file or redirect |
| `POST` | `/api/providers/models` | List models for `provider/baseUrl/apiKey` |
| `GET` | `/api/stats` | Global `totalMessages/activeSessions` |

Streaming: `frontend/src/public/chatbot-widget.js` reads SSE via `getReader()`, falls back to `text()` + SW bypass for `locked` streams. Visitor grouping via `X-Visitor-Id` (`VISITOR_ID` in `localStorage`).

## License

Distributed under the [MIT License](LICENSE).
