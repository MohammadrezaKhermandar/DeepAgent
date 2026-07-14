"""Build GenerationPlan from validated Phase 2 specifications."""

from __future__ import annotations

import re

from ai_frontend_builder.contracts.enums import Direction, LanguageCode
from ai_frontend_builder.contracts.models import (
    BrandingSpec,
    ComponentManifest,
    GenerationPlan,
    PageSpec,
    RequirementsSpec,
    RouteGenerationPlan,
)
from ai_frontend_builder.errors import InvalidArtifactError
from ai_frontend_builder.generation.dependencies import (
    TEMPLATE_DEPENDENCIES,
    TEMPLATE_DEV_DEPENDENCIES,
    TEMPLATE_VERSION,
)
from ai_frontend_builder.generation.writer import PROTECTED_FILES

_SAFE_SEGMENT = re.compile(r"^[a-z0-9]([a-z0-9\-]*[a-z0-9])?$")


def validate_route(route: str) -> str:
    if not route.startswith("/"):
        raise InvalidArtifactError(f"Route must start with '/': {route}")
    if "//" in route:
        raise InvalidArtifactError(f"Unsafe route (double slash): {route}")
    if ".." in route or "\\" in route:
        raise InvalidArtifactError(f"Unsafe route traversal: {route}")
    if route != "/" and route.endswith("/"):
        raise InvalidArtifactError(f"Trailing slash not allowed (except root): {route}")
    if route == "/":
        return route
    for segment in route.strip("/").split("/"):
        # Allow Next.js dynamic segments like [id]
        if segment.startswith("[") and segment.endswith("]"):
            inner = segment[1:-1]
            if not inner or not _SAFE_SEGMENT.fullmatch(inner.replace("_", "-")):
                raise InvalidArtifactError(f"Unsafe dynamic segment: {segment}")
            continue
        if not _SAFE_SEGMENT.fullmatch(segment):
            raise InvalidArtifactError(f"Unsafe route segment: {segment}")
    return route


def route_to_app_path(route: str) -> str:
    validate_route(route)
    if route == "/":
        return "src/app/page.tsx"
    parts = route.strip("/").split("/")
    return "src/app/" + "/".join(parts) + "/page.tsx"


def choose_shell_layout(product_type: str) -> str:
    lowered = product_type.lower()
    if "dashboard" in lowered or "admin" in lowered:
        return "sidebar"
    if "content" in lowered or "blog" in lowered:
        return "simple-header"
    return "top-nav"


def build_generation_plan(
    *,
    project_id: str,
    requirements: RequirementsSpec,
    pages: list[PageSpec],
    branding: BrandingSpec,
    components: ComponentManifest,
) -> GenerationPlan:
    if not pages:
        raise InvalidArtifactError("Generation requires at least one page in pages.json.")
    if requirements.direction not in {Direction.RTL, Direction.LTR}:
        raise InvalidArtifactError(f"Unsupported direction: {requirements.direction}")
    if requirements.language not in {LanguageCode.FA, LanguageCode.EN}:
        raise InvalidArtifactError(f"Unsupported language: {requirements.language}")

    seen_routes: set[str] = set()
    routes: list[RouteGenerationPlan] = []
    for page in pages:
        route = validate_route(page.route)
        if route in seen_routes:
            raise InvalidArtifactError(f"Duplicate route rejected: {route}")
        seen_routes.add(route)
        source = route_to_app_path(route)
        parent = source.rsplit("/", 1)[0]
        routes.append(
            RouteGenerationPlan(
                route=route,
                page_id=page.id,
                title_fa=page.title_fa,
                source_file=source,
                sections=list(page.sections),
                components=list(page.components),
                loading_file=f"{parent}/loading.tsx",
                error_file=f"{parent}/error.tsx",
            )
        )

    shared = [c.name for c in components.components]
    shell = choose_shell_layout(requirements.product_type)
    order = [
        "scaffold",
        "tokens",
        "shell",
        *[r.source_file for r in routes],
        "manifest",
        "static-validation",
    ]
    return GenerationPlan(
        project_id=project_id,
        language=requirements.language,
        direction=requirements.direction,
        shell_layout=shell,
        product_type=requirements.product_type,
        template_version=TEMPLATE_VERSION,
        routes=routes,
        shared_components=shared,
        page_components=sorted({name for page in pages for name in page.components}),
        required_dependencies=[*TEMPLATE_DEPENDENCIES, *TEMPLATE_DEV_DEPENDENCIES],
        protected_files=sorted(PROTECTED_FILES),
        generation_order=order,
    )
