"""Agent registry metadata tests."""

from __future__ import annotations

from ai_frontend_builder.agents.registry import (
    SPECIALIST_AGENTS,
    agent_names,
    all_agents,
    get_agent,
)

REQUIRED = {
    "coordinator",
    "product-analysis",
    "design-system",
    "color-branding",
    "ui-components",
    "animation",
    "frontend-developer",
    "code-review",
}


def test_registry_contains_eight_agents() -> None:
    names = set(agent_names())
    assert names == REQUIRED
    assert len(all_agents()) == 8
    assert len(SPECIALIST_AGENTS) == 7


def test_each_agent_has_io_contract() -> None:
    for agent in all_agents():
        assert agent.name
        assert agent.description
        assert agent.input_expectations
        assert agent.output_artifact
        assert agent.system_prompt_summary


def test_get_agent() -> None:
    assert get_agent("code-review").output_artifact.endswith("review-report.json")
