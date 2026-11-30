# Model gateway

`rca.llm.client.ModelClient` is the only HTTP transport to the chat endpoint (OpenAI-compatible). `Gateway` runs one call at a time per
investigator process, counts every attempt against the per-investigation budget of 10 calls, checks the reply against a Pydantic model
the caller supplies, and logs only metadata (no prompts, no key) to the call log in `data/investigator.db`. `fit_prompt` trims optional
evidence before mandatory instructions so a prompt stays inside the 8,192-token window. Thinking mode is off.

Settings come from `Settings.from_env()`: `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` (default `Qwen/Qwen3-8B`) and optionally
`LLM_CA_CERT`. Without them the gateway raises `NotConfigured` and the investigator shows its evidence without a ranking.
`tests/doubles/fake_llm.py` is the offline stand-in the tests use.
