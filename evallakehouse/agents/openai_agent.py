from __future__ import annotations
from openai import OpenAI
from evallakehouse.agents.base import BaseAgent
from evallakehouse.datasets.models import EvalCase
from evallakehouse.trace_capture.recorder import TraceRecorder
from evallakehouse.config.settings import get_settings


class OpenAIAgent(BaseAgent):
    def __init__(self):
        settings = get_settings()
        self._client = OpenAI(api_key=settings.agent.openai_api_key)
        self._model = settings.agent.model

    @property
    def version(self) -> str:
        return f"openai_{self._model}"

    def run(self, case: EvalCase, recorder: TraceRecorder) -> str:
        messages = []
        for turn in case.conversation:
            recorder.record(turn.role, role=turn.role, content=turn.content)
            messages.append({"role": turn.role, "content": turn.content})

        resp = self._client.chat.completions.create(model=self._model, messages=messages)
        content = resp.choices[0].message.content or ""
        recorder.record(
            "assistant", role="assistant", content=content,
            tokens_prompt=resp.usage.prompt_tokens,
            tokens_completion=resp.usage.completion_tokens,
        )
        return content
