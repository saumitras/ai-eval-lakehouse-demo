from __future__ import annotations
import asyncio
import os
from google.adk.agents import LlmAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai.types import Content, Part

from evallakehouse.agents.base import BaseAgent
from evallakehouse.datasets.models import EvalCase
from evallakehouse.trace_capture.recorder import TraceRecorder
from evallakehouse.config.settings import get_settings


class GeminiAgent(BaseAgent):
    def __init__(self):
        settings = get_settings()
        self._model = settings.agent.adk_model
        if settings.agent.google_api_key:
            os.environ["GOOGLE_API_KEY"] = settings.agent.google_api_key
        self._agent = LlmAgent(
            model=self._model,
            name="eval_agent",
            instruction="You are a helpful assistant. Answer the user's question accurately and concisely.",
        )
        self._session_service = InMemorySessionService()
        self._runner = Runner(
            agent=self._agent,
            app_name="evallakehouse",
            session_service=self._session_service,
        )

    @property
    def version(self) -> str:
        return f"gemini_{self._model}"

    async def _run_async(self, case: EvalCase, recorder: TraceRecorder) -> str:
        for turn in case.conversation:
            recorder.record(turn.role, role=turn.role, content=turn.content)

        user_turns = [t for t in case.conversation if t.role == "user"]
        last_user_content = user_turns[-1].content if user_turns else ""

        session = await self._session_service.create_session(
            app_name="evallakehouse",
            user_id=case.case_id,
        )

        response_text = ""
        tokens_prompt = 0
        tokens_completion = 0

        async for event in self._runner.run_async(
            user_id=case.case_id,
            session_id=session.id,
            new_message=Content(parts=[Part(text=last_user_content)], role="user"),
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        response_text = part.text
            if event.usage_metadata:
                tokens_prompt = event.usage_metadata.prompt_token_count or 0
                tokens_completion = event.usage_metadata.candidates_token_count or 0

        recorder.record(
            "assistant",
            role="assistant",
            content=response_text,
            tokens_prompt=tokens_prompt,
            tokens_completion=tokens_completion,
        )
        return response_text

    def run(self, case: EvalCase, recorder: TraceRecorder) -> str:
        return asyncio.run(self._run_async(case, recorder))
