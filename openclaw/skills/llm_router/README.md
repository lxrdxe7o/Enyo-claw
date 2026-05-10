# llm_router OpenClaw skill

Wraps `app.llm.router.LLMRouter` so OpenClaw agents can invoke it through their tool surface.
The skill is loaded by OpenClaw at gateway startup; agents call it via:

```
tools.llm_router.complete(prompt, task="security")
```

The chain is task-aware:
- `security` / `breaking`: Gemini Flash → OpenRouter Qwen3 → Ollama.
- `triage`: Gemini Flash → OpenRouter Llama4-maverick → Ollama.
- `regression`: Ollama only (log parsing stays local).

Each provider is retried 3× with 5 s exponential backoff before falling through.
