"""Stream planning text internally. Only counters and safe errors reach clients."""

from .usage import Meter
import os
import re
from time import monotonic
from openai import OpenAI, APIConnectionError, APIStatusError, APITimeoutError
from httpx import TransportError


class PlanningFailure(RuntimeError):
    """Only fixed, user-facing messages may be used here."""


class StreamingPlanner:
    def __init__(self, instruction, meter=None, role="plan"):
        self.meter = meter or Meter()
        self.role = role
        self.include_usage = True
        self.instruction = instruction

    def run(self, prompt, progress):
        messages = [
            {"role": "system", "content": self.instruction},
            {"role": "user", "content": prompt},
        ]
        for attempt in range(2):
            try:
                return self.read(messages, progress)
            except APIStatusError as exc:
                code = exc.status_code
                if code in (401, 403):
                    raise PlanningFailure(
                        "行程模型鉴权失败，请检查模型权限和 LLM_API_KEY"
                    ) from None
                if code == 429:
                    raise PlanningFailure(
                        "行程模型调用受限，请检查额度或稍后重试"
                    ) from None
                if code < 500:
                    raise PlanningFailure(
                        f"模型服务拒绝了行程请求（HTTP {code}），请检查模型及输入"
                    ) from None
                reason = f"模型服务异常（HTTP {code}）"
            except (APITimeoutError, TimeoutError):
                reason = "模型响应超时"
            except (APIConnectionError, TransportError, ConnectionError):
                reason = "模型连接中断"
            if attempt:
                raise PlanningFailure(reason + "，已重试一次，请稍后再试") from None
            progress("plan", reason + "，正在重试整合，保留专家结果", "partial")

    def read(self, messages, progress):
        try:
            return self._stream(messages, progress)
        except APIStatusError as exc:
            if not (
                self.include_usage
                and exc.status_code in (400, 422)
                and any(
                    x in str(exc).lower() for x in ("stream_options", "include_usage")
                )
            ):
                raise
            self.include_usage = False
            return self._stream(messages, progress)

    def _stream(self, messages, progress):
        with self.meter.call(self.role) as capture:
            return self._consume(messages, progress, capture)

    def _consume(self, messages, progress, capture):
        parts = []
        last = monotonic()
        with OpenAI(
            api_key=os.environ["LLM_API_KEY"],
            base_url=os.environ["LLM_BASE_URL"],
            timeout=100,
            max_retries=0,
        ) as client:
            with client.chat.completions.create(
                model=os.environ["LLM_MODEL_ID"],
                messages=messages,
                temperature=0.25,
                stream=True,
                **(
                    {"stream_options": {"include_usage": True}}
                    if self.include_usage
                    else {}
                ),
            ) as stream:
                for chunk in stream:
                    capture(getattr(chunk, "usage", None))
                    if not chunk.choices:
                        continue
                    choice = chunk.choices[0]
                    if choice.finish_reason == "content_filter":
                        raise PlanningFailure("模型未能返回行程，请调整特殊要求后重试")
                    text = choice.delta.content or ""
                    if text:
                        parts.append(text)
                    if monotonic() - last >= 10:
                        day = len(
                            re.findall(
                                r'"date"\s*:\s*"\d{4}-\d{2}-\d{2}"', "".join(parts)
                            )
                        )
                        progress(
                            "plan",
                            f"正在编排第 {day} 天" if day else "模型正在准备行程",
                            "running",
                        )
                        last = monotonic()
                    if choice.finish_reason == "length":
                        raise PlanningFailure(
                            "模型输出长度达到上限，请减少出行天数或更换支持更长输出的模型"
                        )
        if not parts:
            raise ConnectionError()
        return "".join(parts)
