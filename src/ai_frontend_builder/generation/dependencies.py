"""Pinned dependency versions for generated Next.js apps (Phase 3 scaffolder)."""

from __future__ import annotations

from ai_frontend_builder.contracts.models import DependencySpec

# Template version 5.0.0: Phase 5 adds protected Playwright + axe browser audit
# tooling on top of the 4.1.0 Next.js security baseline (next@15.5.18).
# 4.1.0 raised the floor from next@15.2.4 (GHSA-26hh-7cqf-hhc6 / CVE-2026-45109).
TEMPLATE_VERSION = "5.0.0"

# Minimum accepted Next.js version on the 15.x line (deterministic security policy).
MIN_NEXT_VERSION = "15.5.18"

# Exact Playwright / axe pins for Phase 5 browser audit (no latest/*).
PLAYWRIGHT_TEST_VERSION = "1.61.1"
AXE_PLAYWRIGHT_VERSION = "4.12.1"

# Compatibility set documented in README / architecture.
# Do not use "*" versions. Model must not invent alternate versions.
# Official next@15.5.18 peers: react/react-dom ^18.2.0 || ^19.0.0; engines Node >=18.18.
TEMPLATE_DEPENDENCIES: tuple[DependencySpec, ...] = (
    DependencySpec(name="next", version="15.5.18"),
    DependencySpec(name="react", version="19.0.0"),
    DependencySpec(name="react-dom", version="19.0.0"),
    DependencySpec(name="next-themes", version="0.4.6"),
    DependencySpec(name="class-variance-authority", version="0.7.1"),
    DependencySpec(name="clsx", version="2.1.1"),
    DependencySpec(name="tailwind-merge", version="3.0.2"),
    DependencySpec(name="lucide-react", version="0.484.0"),
    DependencySpec(name="@radix-ui/react-slot", version="1.1.2"),
    DependencySpec(name="@radix-ui/react-separator", version="1.1.2"),
    DependencySpec(name="@radix-ui/react-dropdown-menu", version="2.1.6"),
    DependencySpec(name="@radix-ui/react-dialog", version="1.1.6"),
    DependencySpec(name="@radix-ui/react-tooltip", version="1.1.8"),
    DependencySpec(name="@fontsource-variable/vazirmatn", version="5.2.5"),
)

TEMPLATE_DEV_DEPENDENCIES: tuple[DependencySpec, ...] = (
    DependencySpec(name="typescript", version="5.8.2", dev=True),
    DependencySpec(name="@types/node", version="22.13.10", dev=True),
    DependencySpec(name="@types/react", version="19.0.12", dev=True),
    DependencySpec(name="@types/react-dom", version="19.0.4", dev=True),
    DependencySpec(name="tailwindcss", version="4.0.14", dev=True),
    DependencySpec(name="@tailwindcss/postcss", version="4.0.14", dev=True),
    DependencySpec(name="eslint", version="9.22.0", dev=True),
    DependencySpec(name="eslint-config-next", version="15.5.18", dev=True),
    DependencySpec(name="@playwright/test", version=PLAYWRIGHT_TEST_VERSION, dev=True),
    DependencySpec(name="@axe-core/playwright", version=AXE_PLAYWRIGHT_VERSION, dev=True),
)
