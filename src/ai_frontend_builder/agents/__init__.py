"""Agent registry and mock runners. Real Deep Agents wiring is Phase 2."""

from ai_frontend_builder.agents.fake_runner import FakeAgentRunner, MockModel
from ai_frontend_builder.agents.registry import (
    COORDINATOR_AGENT,
    SPECIALIST_AGENTS,
    AgentSpec,
    agent_names,
    all_agents,
    get_agent,
)

__all__ = [
    "COORDINATOR_AGENT",
    "FakeAgentRunner",
    "MockModel",
    "SPECIALIST_AGENTS",
    "AgentSpec",
    "agent_names",
    "all_agents",
    "get_agent",
]
