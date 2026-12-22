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


class ExpertClient:
    """SimpleAgent adapter retaining the completion's usage before returning text."""

    def __init__(self, llm, role, meter):
        self.llm, self.role, self.meter = llm, role, meter

    def invoke(self, messages, **kwargs):
        for attempt in range(2):
            try:
                with self.meter.call(self.role) as capture:
                    response = self.llm._client.with_options(
                        max_retries=0
                    ).chat.completions.create(
                        model=self.llm.model,
                        messages=messages,
                        temperature=self.llm.temperature,
                        **kwargs,
                    )
                    capture(response.usage)
                    return response.choices[0].message.content
            except Exception as exc:
                if attempt or getattr(exc, "status_code", None) not in (
                    None,
                    408,
                    429,
                    500,
                    502,
                    503,
                    504,
                ):
                    raise


def reset_llm():
    get_llm.cache_clear()
