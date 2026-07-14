"""Static agent registry metadata (Deep Agents wiring lands in Phase 2)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentSpec:
    name: str
    description: str
    input_expectations: str
    output_artifact: str
    system_prompt_summary: str


COORDINATOR_NAME = "coordinator"

SPECIALIST_AGENTS: tuple[AgentSpec, ...] = (
    AgentSpec(
        name="product-analysis",
        description="Analyze product briefs into structured requirements and page specs.",
        input_expectations="Original brief (FA/EN) and project metadata.",
        output_artifact="specs/requirements.json and specs/pages.json",
        system_prompt_summary=(
            "You are a product analyst. Extract goals, users, pages, and requirements. "
            "Default language=fa and direction=rtl unless the brief says otherwise."
        ),
    ),
    AgentSpec(
        name="design-system",
        description="Define design tokens and layout foundations from approved requirements.",
        input_expectations="Validated RequirementsSpec and PageSpec list.",
        output_artifact="specs/design-tokens.json",
        system_prompt_summary=(
            "You are a design-system engineer. Produce CSS-variable-ready tokens for "
            "spacing, typography, radius, and elevation. Prefer logical CSS properties."
        ),
    ),
    AgentSpec(
        name="color-branding",
        description="Define brand voice, palette, and Persian typography choices.",
        input_expectations="RequirementsSpec plus design token skeleton.",
        output_artifact="specs/branding.json",
        system_prompt_summary=(
            "You are a brand designer. Create accessible light/dark palettes and a "
            "Persian-capable font stack without runtime font downloads."
        ),
    ),
    AgentSpec(
        name="ui-components",
        description="Specify reusable UI components and manifests for generation.",
        input_expectations="Approved requirements, tokens, and branding.",
        output_artifact="specs/components.json",
        system_prompt_summary=(
            "You are a UI component architect. Define reusable components with props, "
            "variants, page usage, and accessibility notes. Minimize client components."
        ),
    ),
    AgentSpec(
        name="animation",
        description="Define purposeful motion specs with reduced-motion fallbacks.",
        input_expectations="Component manifest and page structure.",
        output_artifact="specs/motion.json",
        system_prompt_summary=(
            "You are a motion designer. Specify subtle hierarchy-building animations "
            "with prefers-reduced-motion fallbacks."
        ),
    ),
    AgentSpec(
        name="frontend-developer",
        description=(
            "Verify frontend specification readiness (Phase 2); "
            "Next.js generation is deferred to Phase 3."
        ),
        input_expectations="All approved frontend specification artifacts.",
        output_artifact="reports/frontend-readiness.json",
        system_prompt_summary=(
            "You are a senior Next.js engineer. In Phase 2, only verify that required "
            "specs exist and are consistent, then write a readiness report. "
            "Do not generate Next.js files yet."
        ),
    ),
    AgentSpec(
        name="code-review",
        description=(
            "Review specification completeness and consistency (Phase 2); "
            "source-code review is deferred."
        ),
        input_expectations="Validated specs plus frontend readiness report.",
        output_artifact="reports/review-report.json",
        system_prompt_summary=(
            "You are a strict reviewer. In Phase 2, flag blocking gaps in specs "
            "(RTL, a11y notes, missing pages, inconsistent branding). "
            "Do not review application source code yet."
        ),
    ),
)

COORDINATOR_AGENT = AgentSpec(
    name=COORDINATOR_NAME,
    description="Orchestrate specialists, enforce workflow order, and own final reporting.",
    input_expectations="ProjectRequest and workspace paths.",
    output_artifact="reports/final-report.md",
    system_prompt_summary=(
        "You are the Coordinator. Delegate to named sub-agents only, fail clearly on "
        "missing artifacts, and allow at most two repair iterations."
    ),
)


def all_agents() -> list[AgentSpec]:
    return [COORDINATOR_AGENT, *SPECIALIST_AGENTS]


def agent_names() -> list[str]:
    return [agent.name for agent in all_agents()]


def get_agent(name: str) -> AgentSpec:
    for agent in all_agents():
        if agent.name == name:
            return agent
    raise KeyError(f"Unknown agent: {name}")
