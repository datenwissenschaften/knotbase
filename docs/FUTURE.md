# Future ideas (not implemented)

These items are out of scope for the MVP.

- **Scheduled recrawling.** `POST /api/chatbots/:id/recrawl` supports manual updates, but no
  scheduler exists yet.
- **Per-request model routing.** Assistants use the configurable `DEFAULT_CHAT_MODEL`, with
  `FALLBACK_CHAT_MODEL` as OpenRouter's fallback; choosing a model per request remains future work.
- **Several websites per assistant in the dashboard.** The API accepts more website sources, but
  the dashboard crawls and updates only the assistant's main website.
- **Voice, email agents, appointments, CRM integrations, mobile app,
  Kubernetes, microservices split, and custom LLM training.**
