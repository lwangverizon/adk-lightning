"""Native ADK callback contract for shared answer ownership and recovery."""
import asyncio
import unittest

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.adk.tools.tool_context import ToolContext
from google.genai import types
from pydantic import Field

from adkl.capability_answers import AnswerDelivery, AnswerPublication


class Model(BaseLlm):
    model: str = "offline"
    calls: int = 0
    texts: list[str] = Field(default_factory=list)

    async def generate_content_async(self, llm_request, stream=False):
        self.calls += 1
        if self.calls > 1:
            raise AssertionError("Owned answer must not get a parent rewrite")
        yield LlmResponse(content=types.Content(role="model", parts=[
            types.Part(function_call=types.FunctionCall(name="answer", args={}))
        ]))


class TestNativeAnswers(unittest.IsolatedAsyncioTestCase):
    async def test_sink_and_failure_recovery_without_parent_generation(self):
        for mode in ("accepted", "failed", "cancelled"):
            with self.subTest(mode=mode):
                delivery, publication = AnswerDelivery(), AnswerPublication()
                model = Model()
                sink_calls = []

                async def answer(tool_context: ToolContext) -> dict:
                    """Supply an already composed synthetic answer."""
                    delivery.stage(tool_context, {"type": "fixture"}, "Full answer", owner="fixture")
                    publication.record(tool_context, "answer")
                    return {"published": True, "answer_owner": "answer"}

                def complete(tool, args, tool_context, tool_response):
                    publication.complete(tool_context, tool.name, tool_response)

                async def flush(callback_context):
                    # Model the host's existing outer emitter, never a second one.
                    sink_calls.append(mode)
                    if mode == "cancelled":
                        raise asyncio.CancelledError
                    callback_context.state[delivery.emitted] = mode == "accepted"
                    fallback = delivery.finish(callback_context)
                    if fallback is not None:
                        return types.Content(role="model", parts=[types.Part(text=fallback)])
                    return None

                agent = LlmAgent(name="fixture", model=model, tools=[answer],
                                 after_tool_callback=complete, after_agent_callback=flush)
                runner = InMemoryRunner(agent=agent, app_name="fixture")
                session = await runner.session_service.create_session(app_name="fixture", user_id="user")
                events = []
                try:
                    async def consume():
                        async for event in runner.run_async(user_id="user", session_id=session.id,
                                new_message=types.Content(role="user", parts=[types.Part(text="help")])):
                            events.append(event)
                    if mode == "cancelled":
                        # Public ADK may consume cancellation at its runner boundary;
                        # neither outcome may create a delivery success receipt.
                        try:
                            await consume()
                        except asyncio.CancelledError:
                            pass
                        retained = await runner.session_service.get_session(
                            app_name="fixture", user_id="user", session_id=session.id)
                        self.assertNotIn(delivery.receipt, retained.state)
                    else:
                        await consume()
                        text = [part.text for event in events if event.content
                                for part in event.content.parts or [] if part.text]
                        self.assertEqual(text, ["Full answer"] if mode == "failed" else [])
                    self.assertEqual(model.calls, 1)
                    self.assertEqual(sink_calls, [mode])
                finally:
                    await runner.close()
