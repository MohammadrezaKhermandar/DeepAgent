"""Deterministic scripted chat model compatible with Deep Agents tool binding."""

from __future__ import annotations

from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from pydantic import Field, PrivateAttr


class ScriptedChatModel(BaseChatModel):
    """Scripted responses for Phase 2 tests — never calls a remote provider.

    Implements ``bind_tools`` (required by LangChain agent factory) by returning
    ``self``; tool schemas are not used for generation because responses are
    fully scripted.
    """

    responses: list[AIMessage] = Field(default_factory=list)
    model_name: str = "aifb-scripted"
    i: int = 0
    cycle: bool = False
    _bound_tools: list[Any] = PrivateAttr(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "aifb-scripted"

    def _get_ls_params(self, stop: list[str] | None = None, **kwargs: Any) -> dict[str, Any]:
        return {
            "ls_provider": "aifb",
            "ls_model_name": self.model_name,
            "ls_model_type": "chat",
        }

    def bind_tools(
        self,
        tools: Any,
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[Any, AIMessage]:
        self._bound_tools = list(tools) if tools is not None else []
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        if not self.responses:
            message = AIMessage(content="No scripted responses configured.")
        elif self.i >= len(self.responses):
            if self.cycle:
                self.i = 0
                message = self.responses[self.i]
                self.i += 1
            else:
                # Stay on final textual completion to avoid unbounded tool loops.
                message = self.responses[-1]
                if message.tool_calls:
                    message = AIMessage(content=message.content or "Scripted run complete.")
        else:
            message = self.responses[self.i]
            self.i += 1
        return ChatResult(generations=[ChatGeneration(message=message)])


def ai_tool_call(name: str, args: dict[str, Any], call_id: str) -> AIMessage:
    """Build an AIMessage with a single tool call using LangChain schemas."""
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}],
    )


def ai_tool_calls(calls: list[tuple[str, dict[str, Any], str]]) -> AIMessage:
    """Build an AIMessage with multiple tool calls (parallel delegation)."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": call_id, "type": "tool_call"}
            for name, args, call_id in calls
        ],
    )


def ai_text(content: str) -> AIMessage:
    return AIMessage(content=content)
