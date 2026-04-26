import os

LLM_OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
LLM_OPENROUTER_API_BASE_URL = "https://openrouter.ai/api/v1"

# Model used for the Python-side direct LLM calls (logic verification, reasoner)
# that hit OpenRouter via the openai SDK. Must be a model name OpenRouter accepts.
LLM_MODEL = "anthropic/claude-sonnet-4.6"

# Model used for the opencode CLI invocations (setup, spec extraction, bug
# validation). Must be a "provider/model" string opencode understands — e.g.
# "openrouter/anthropic/claude-sonnet-4.6" to go through OpenRouter, or
# "openai/gpt-5.5" to go through a ChatGPT subscription logged in via
# `opencode providers login`.
OPENCODE_MODEL = "openrouter/deepseek/deepseek-v4-pro"

MAX_SPC_ITER = 5
GRANULARITY = 40
MAX_WORKERS = 3
OPENCODE_MAX_RETRIES = 5
