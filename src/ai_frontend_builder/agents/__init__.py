"""Agent registry, sub-agent configs, scripted models, and Phase 1 mock runner."""

from ai_frontend_builder.agents.fake_runner import FakeAgentRunner, MockModel
from ai_frontend_builder.agents.registry import (
    COORDINATOR_AGENT,
    SPECIALIST_AGENTS,
    AgentSpec,
    agent_names,
    all_agents,
    get_agent,
)
from ai_frontend_builder.agents.scripted_model import ScriptedChatModel
from ai_frontend_builder.agents.subagents import (
    build_deep_agent_subagents,
    specialist_configs,
)

__all__ = [
    "COORDINATOR_AGENT",
    "FakeAgentRunner",
    "MockModel",
    "SPECIALIST_AGENTS",
    "AgentSpec",
    "ScriptedChatModel",
    "agent_names",
    "all_agents",
    "build_deep_agent_subagents",
    "get_agent",
    "specialist_configs",
]
