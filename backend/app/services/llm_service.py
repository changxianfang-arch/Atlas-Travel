"""Shared model client. Conversation history belongs to each request's agents."""
import os
from functools import lru_cache

from hello_agents import HelloAgentsLLM


@lru_cache(maxsize=1)
def get_llm() -> HelloAgentsLLM:
    return HelloAgentsLLM(
        provider="custom",
        model=os.environ["LLM_MODEL_ID"],
        api_key=os.environ["LLM_API_KEY"],
        base_url=os.environ["LLM_BASE_URL"],
        temperature=0.25,
        timeout=90,
    )


def reset_llm():
    get_llm.cache_clear()
