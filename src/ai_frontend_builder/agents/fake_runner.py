"""Deterministic mock runner that emits valid Persian multi-page demo artifacts."""

from __future__ import annotations

from ai_frontend_builder.context.summary import ContextSummaryService
from ai_frontend_builder.contracts.enums import Direction, LanguageCode, TodoStatus, WorkflowPhase
from ai_frontend_builder.contracts.models import (
    BrandingSpec,
    ComponentManifest,
    ComponentSpec,
    DesignTokenSpec,
    MotionSpec,
    PageSpec,
    RequirementsSpec,
    to_json_dict,
)
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.memory.todo_plan import TodoPlanService
from ai_frontend_builder.tools.event_logger import EventLogger


def demo_pages() -> list[PageSpec]:
    return [
        PageSpec(
            id="home",
            route="/",
            title_fa="خانه",
            purpose="معرفی محصول و فراخوان به اقدام",
            sections=["hero", "features", "cta"],
            components=["SiteHeader", "HeroSection", "FeatureGrid", "PrimaryButton"],
            responsive_behavior="موبایل‌اول؛ منوی همبرگری زیر breakpoint md",
            empty_state="محتوایی برای نمایش وجود ندارد.",
            loading_state="در حال بارگذاری صفحه اصلی…",
            error_state="بارگذاری صفحه اصلی با خطا مواجه شد.",
        ),
        PageSpec(
            id="about",
            route="/about",
            title_fa="درباره ما",
            purpose="بیان مأموریت برند و اعتمادسازی",
            sections=["mission", "values", "contact-cta"],
            components=["SiteHeader", "MissionBlock", "ValueList"],
            responsive_behavior="متن تک‌ستونه در موبایل؛ دو ستونه از lg",
            empty_state="اطلاعات درباره ما هنوز ثبت نشده است.",
            loading_state="در حال بارگذاری درباره ما…",
            error_state="دریافت اطلاعات درباره ما ناموفق بود.",
        ),
    ]


def demo_requirements(product_name: str = "نوآویژن") -> RequirementsSpec:
    pages = demo_pages()
    return RequirementsSpec(
        product_name=product_name,
        product_type="marketing-website",
        language=LanguageCode.FA,
        direction=Direction.RTL,
        target_users=["کارآفرینان فارسی‌زبان", "تیم‌های محصول"],
        goals=["معرفی محصول", "هدایت کاربر به تماس", "نمایش ارزش پیشنهادی"],
        pages=pages,
        functional_requirements=[
            "حداقل دو مسیر: خانه و درباره ما",
            "تغییر تم روشن/تاریک",
            "ناوبری واکنش‌گرا",
        ],
        non_functional_requirements=[
            "RTL کامل",
            "دسترسی‌پذیری پایه",
            "کنتراست کافی",
        ],
        assumptions=["فونت از طریق پکیج محلی تأمین می‌شود"],
        open_questions=["آیا فرم تماس در فاز اول لازم است؟"],
    )


def demo_design_tokens() -> list[DesignTokenSpec]:
    return [
        DesignTokenSpec(
            name="color-primary",
            category="color",
            value="#0F766E",
            description="Primary brand teal",
            css_variable="--color-primary",
        ),
        DesignTokenSpec(
            name="space-md",
            category="spacing",
            value="1rem",
            description="Medium spacing",
            css_variable="--space-md",
        ),
        DesignTokenSpec(
            name="radius-md",
            category="radius",
            value="0.5rem",
            description="Default radius",
            css_variable="--radius-md",
        ),
    ]


def demo_branding(product_name: str = "نوآویژن") -> BrandingSpec:
    return BrandingSpec(
        brand_name=product_name,
        tagline_fa="ساخت فرانت‌اند هوشمند، سریع و فارسی",
        voice="حرفه‌ای، روشن، قابل اعتماد",
        primary_color="#0F766E",
        secondary_color="#134E4A",
        accent_color="#F59E0B",
        neutral_scale=["#0B1220", "#1E293B", "#64748B", "#E2E8F0", "#F8FAFC"],
        font_family_fa="Vazirmatn",
        font_fallback=["Tahoma", "Arial", "sans-serif"],
        logo_concept="حرف ن مینیمال داخل مربع نرم",
        imagery_guidance="فضای کاری روشن با تاکید روی رابط کاربری",
    )


def demo_components() -> ComponentManifest:
    return ComponentManifest(
        components=[
            ComponentSpec(
                id="site-header",
                name="SiteHeader",
                description="هدر مشترک با ناوبری RTL",
                props=["links", "themeToggle"],
                variants=["default", "transparent"],
                used_on_pages=["home", "about"],
                client_required=True,
                a11y_notes="منوی موبایل با فوکوس قابل مشاهده و Escape برای بستن",
            ),
            ComponentSpec(
                id="hero-section",
                name="HeroSection",
                description="هیرو صفحه اصلی",
                props=["title", "subtitle", "ctaLabel"],
                variants=["default"],
                used_on_pages=["home"],
                client_required=False,
                a11y_notes="تیتر h1 یکتا در صفحه",
            ),
            ComponentSpec(
                id="feature-grid",
                name="FeatureGrid",
                description="شبکه ویژگی‌های محصول",
                props=[],
                variants=["default"],
                used_on_pages=["home"],
                client_required=False,
                a11y_notes="عنوان بخش با heading مشخص",
            ),
            ComponentSpec(
                id="primary-button",
                name="PrimaryButton",
                description="دکمه اصلی",
                props=["href", "children"],
                variants=["solid", "outline"],
                used_on_pages=["home", "about"],
                client_required=False,
                a11y_notes="حالت فوکوس واضح",
            ),
            ComponentSpec(
                id="mission-block",
                name="MissionBlock",
                description="بلوک مأموریت برند",
                props=[],
                variants=["default"],
                used_on_pages=["about"],
                client_required=False,
                a11y_notes="عنوان بخش معنادار",
            ),
            ComponentSpec(
                id="value-list",
                name="ValueList",
                description="فهرست ارزش‌های برند",
                props=[],
                variants=["default"],
                used_on_pages=["about"],
                client_required=False,
                a11y_notes="لیست معنایی",
            ),
        ],
        shared_layouts=["RootLayout", "SiteShell"],
        notes="حداقل use client؛ فقط برای تم و منوی موبایل",
    )


def demo_motion() -> list[MotionSpec]:
    return [
        MotionSpec(
            id="hero-fade",
            name="HeroFadeIn",
            trigger="on-mount",
            duration_ms=400,
            easing="ease-out",
            reduced_motion_fallback="نمایش آنی بدون انیمیشن",
            applies_to=["HeroSection"],
        ),
        MotionSpec(
            id="nav-slide",
            name="MobileNavSlide",
            trigger="menu-open",
            duration_ms=250,
            easing="ease-in-out",
            reduced_motion_fallback="باز/بسته شدن بدون حرکت",
            applies_to=["SiteHeader"],
        ),
    ]


class FakeAgentRunner:
    """Mock orchestration for Phase 1 — no network, no OpenAI key."""

    def __init__(self, workspace: WorkspaceManager) -> None:
        self.workspace = workspace
        self.plans = TodoPlanService(workspace)
        self.memory_store = ProjectMemoryStore(workspace)
        self.context = ContextSummaryService(workspace)

    def run_mock_project(
        self,
        *,
        brief: str,
        project_name: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, str]:
        pid = self.workspace.create_project(project_id=project_id, project_name=project_name)
        logger = EventLogger(self.workspace, pid)
        logger.append("project_created", project_name=project_name or pid)

        self.workspace.write_text(pid, "input/brief.md", brief.strip() + "\n")
        logger.append("brief_saved", path="input/brief.md")

        plan = self.plans.initialize(pid)
        self.plans.transition(
            plan,
            "receive-brief",
            TodoStatus.DONE,
            artifact_path="input/brief.md",
            phase=WorkflowPhase.INIT,
        )
        self.plans.transition(
            plan,
            "create-workspace",
            TodoStatus.DONE,
            artifact_path=str(self.workspace.project_root(pid)),
        )
        self.plans.transition(
            plan,
            "create-plan",
            TodoStatus.DONE,
            artifact_path="plan/plan.json",
        )

        memory = self.memory_store.initialize(pid)
        product_name = project_name or "نوآویژن"
        requirements = demo_requirements(product_name=product_name)
        pages = requirements.pages

        self.plans.transition(
            plan,
            "product-analysis",
            TodoStatus.IN_PROGRESS,
            phase=WorkflowPhase.PRODUCT_ANALYSIS,
        )
        self.workspace.write_json(pid, "specs/requirements.json", to_json_dict(requirements))
        self.workspace.write_json(
            pid,
            "specs/pages.json",
            [to_json_dict(page) for page in pages],
        )
        self.plans.transition(
            plan,
            "product-analysis",
            TodoStatus.DONE,
            artifact_path="specs/requirements.json",
        )

        tokens = demo_design_tokens()
        branding = demo_branding(product_name=product_name)
        self.plans.transition(
            plan,
            "design-system",
            TodoStatus.IN_PROGRESS,
            phase=WorkflowPhase.DESIGN_SYSTEM,
        )
        self.workspace.write_json(
            pid,
            "specs/design-tokens.json",
            [to_json_dict(token) for token in tokens],
        )
        self.plans.transition(
            plan,
            "design-system",
            TodoStatus.DONE,
            artifact_path="specs/design-tokens.json",
        )

        self.plans.transition(
            plan,
            "color-branding",
            TodoStatus.IN_PROGRESS,
            phase=WorkflowPhase.COLOR_BRANDING,
        )
        self.workspace.write_json(pid, "specs/branding.json", to_json_dict(branding))
        self.plans.transition(
            plan,
            "color-branding",
            TodoStatus.DONE,
            artifact_path="specs/branding.json",
        )

        components = demo_components()
        motion = demo_motion()
        self.plans.transition(
            plan,
            "ui-components",
            TodoStatus.IN_PROGRESS,
            phase=WorkflowPhase.UI_COMPONENTS,
        )
        self.workspace.write_json(pid, "specs/components.json", to_json_dict(components))
        self.plans.transition(
            plan,
            "ui-components",
            TodoStatus.DONE,
            artifact_path="specs/components.json",
        )

        self.plans.transition(
            plan,
            "animation",
            TodoStatus.IN_PROGRESS,
            phase=WorkflowPhase.ANIMATION,
        )
        self.workspace.write_json(
            pid,
            "specs/motion.json",
            [to_json_dict(item) for item in motion],
        )
        self.plans.transition(
            plan,
            "animation",
            TodoStatus.DONE,
            artifact_path="specs/motion.json",
        )

        memory = self.memory_store.update_from_requirements(
            memory,
            product_name=product_name,
            pages=[page.id for page in pages],
            unresolved_questions=list(requirements.open_questions),
            decisions=[
                "language=fa",
                "direction=rtl",
                "theme=light+dark",
            ],
        )
        memory.design_token_names = [token.name for token in tokens]
        memory.branding_summary = f"{branding.brand_name} — {branding.tagline_fa}"
        memory.selected_components = [comp.id for comp in components.components]
        memory.artifact_refs.update(
            {
                "design_tokens": "specs/design-tokens.json",
                "branding": "specs/branding.json",
                "components": "specs/components.json",
                "motion": "specs/motion.json",
            }
        )
        self.memory_store.save(memory)

        plan = self.plans.load(pid)
        self.context.write(
            pid,
            product_name=product_name,
            plan=plan,
            memory=memory,
        )
        logger.append(
            "mock_artifacts_ready",
            phase=str(plan.current_phase),
            artifacts=self.workspace.list_artifact_status(pid),
        )

        return {
            "project_id": pid,
            "workspace": str(self.workspace.project_root(pid)),
            "plan": "plan/plan.json",
            "memory": "memory/project-memory.json",
            "product_name": product_name,
        }


# Alias for tests / docs naming
MockModel = FakeAgentRunner
