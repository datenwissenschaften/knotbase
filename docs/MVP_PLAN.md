# MVP Plan — Knotbase

Goal: a local business owner enters their website, clicks **Create Assistant**, and
gets a working, embeddable AI assistant — without ever seeing an LLM provider, API key, model name,
embedding, vector store, or prompt.

The MVP keeps provider configuration out of the default customer flow, uses platform-level
OpenRouter settings for new assistants, and supports authenticated multi-tenant operation.

## What we are *not* building

Per the product brief's non-goals: no automatic model routing, no vector DB migration,
no custom crawler rewrite, no agent frameworks, and no microservices split. These items remain tracked
in `docs/FUTURE.md`.

## Deferred work

Scheduled recrawling and per-request model routing remain tracked in `docs/FUTURE.md`.
Knowledge editing is implemented directly against the authoritative Markdown files.
