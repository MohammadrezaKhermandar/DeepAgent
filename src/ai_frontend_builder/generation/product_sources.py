"""Persian product page/section source templates for frontend-developer generation."""

from __future__ import annotations

from ai_frontend_builder.contracts.models import PageSpec


def component_file_for(name: str) -> str:
    slug = "".join(ch if ch.isalnum() else "-" for ch in name).strip("-").lower()
    return f"src/components/sections/{slug}.tsx"


COMPONENT_SOURCES: dict[str, str] = {
    "SiteHeader": """import Link from "next/link";
import { navigation } from "@/lib/navigation";
import { siteCopy } from "@/lib/fixtures";

export function SiteHeader() {
  return (
    <div className="flex items-center justify-between gap-4">
      <Link href="/" className="font-bold">
        {siteCopy.brand}
      </Link>
      <nav aria-label="هدر سایت" className="hidden gap-3 md:flex">
        {navigation.map((item) => (
          <Link key={item.id} href={item.href} className="text-sm text-muted-foreground hover:text-foreground">
            {item.label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
""",
    "HeroSection": """import Link from "next/link";
import { Button } from "@/components/ui/button";
import { siteCopy } from "@/lib/fixtures";

export function HeroSection({
  title,
  subtitle,
  ctaLabel = siteCopy.cta,
}: {
  title: string;
  subtitle: string;
  ctaLabel?: string;
}) {
  return (
    <section className="animate-fade-in relative isolate overflow-hidden border-b border-border">
      <div className="absolute inset-0 -z-10 bg-gradient-to-b from-primary/15 via-background to-background" />
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-20 md:py-28">
        <p className="text-sm font-medium text-primary">{siteCopy.brand}</p>
        <h1 className="max-w-3xl text-4xl font-bold tracking-tight md:text-5xl">{title}</h1>
        <p className="max-w-2xl text-lg text-muted-foreground">{subtitle}</p>
        <div className="flex flex-wrap gap-3">
          <Button asChild>
            <Link href="/about">{ctaLabel}</Link>
          </Button>
        </div>
      </div>
    </section>
  );
}
""",
    "FeatureGrid": """import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const FEATURES = [
  { title: "فارسی و راست‌به‌چپ", body: "تجربهٔ کاربری بومی برای مخاطب فارسی‌زبان." },
  { title: "طراحی واکنش‌گرا", body: "از موبایل تا دسکتاپ، یکپارچه و خوانا." },
  { title: "تم روشن و تاریک", body: "انتخاب تم مطابق ترجیح کاربر و سیستم." },
];

export function FeatureGrid() {
  return (
    <section className="mx-auto max-w-6xl px-4 py-16" aria-labelledby="features-heading">
      <h2 id="features-heading" className="mb-8 text-2xl font-bold">
        ارزش‌های کلیدی
      </h2>
      <div className="grid gap-4 md:grid-cols-3">
        {FEATURES.map((feature) => (
          <Card key={feature.title} className="animate-fade-in">
            <CardHeader>
              <CardTitle>{feature.title}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-muted-foreground">{feature.body}</p>
            </CardContent>
          </Card>
        ))}
      </div>
    </section>
  );
}
""",
    "PrimaryButton": """import Link from "next/link";
import { Button } from "@/components/ui/button";

export function PrimaryButton({
  href,
  children,
}: {
  href: string;
  children: React.ReactNode;
}) {
  return (
    <Button asChild>
      <Link href={href}>{children}</Link>
    </Button>
  );
}
""",
    "MissionBlock": """export function MissionBlock() {
  return (
    <section className="mx-auto max-w-3xl px-4 py-16 animate-fade-in">
      <h2 className="mb-4 text-2xl font-bold">مأموریت ما</h2>
      <p className="text-muted-foreground leading-8">
        ما به تیم‌های فارسی‌زبان کمک می‌کنیم محصولاتی بسازند که هم زیبا باشند و هم قابل اعتماد؛
        با احترام به زبان، جهت نوشتار، و دسترسی‌پذیری.
      </p>
    </section>
  );
}
""",
    "ValueList": """const VALUES = ["شفافیت", "کیفیت تجربه", "احترام به کاربر فارسی‌زبان"];

export function ValueList() {
  return (
    <section className="mx-auto max-w-3xl px-4 pb-16" aria-labelledby="values-heading">
      <h2 id="values-heading" className="mb-4 text-2xl font-bold">
        ارزش‌ها
      </h2>
      <ul className="list-disc space-y-2 ps-5 text-muted-foreground">
        {VALUES.map((value) => (
          <li key={value}>{value}</li>
        ))}
      </ul>
    </section>
  );
}
""",
}


def page_source(page: PageSpec) -> str:
    imports: list[str] = []
    usage: list[str] = []
    for name in page.components:
        if name == "SiteHeader":
            continue  # provided by app shell
        path = component_file_for(name).replace("src/", "@/").replace(".tsx", "")
        imports.append(f'import {{ {name} }} from "{path}";')
        if name == "HeroSection":
            usage.append(
                f'      <HeroSection title="{page.title_fa}" subtitle="{page.purpose}" />'
            )
        elif name == "PrimaryButton":
            usage.append(
                '      <div className="mx-auto max-w-6xl px-4 pb-16">'
                '\n        <PrimaryButton href="/about">بیشتر بدانید</PrimaryButton>'
                "\n      </div>"
            )
        else:
            usage.append(f"      <{name} />")

    import_block = "\n".join(imports)
    body = "\n".join(usage) if usage else "      <p>محتوای صفحه</p>"
    has_hero = "HeroSection" in page.components
    heading = (
        ""
        if has_hero
        else f'      <h1 className="mx-auto max-w-6xl px-4 pt-10 text-3xl font-bold">{page.title_fa}</h1>\n'
    )
    return f"""{import_block}
import {{ EmptyState }} from "@/components/shared/page-states";

export default function Page() {{
  const hasContent = true;
  if (!hasContent) {{
    return (
      <div className="mx-auto max-w-6xl px-4 py-16">
        <EmptyState message="{page.empty_state}" />
      </div>
    );
  }}
  return (
    <div>
{heading}{body}
    </div>
  );
}}
"""


def loading_source(page: PageSpec) -> str:
    return f"""import {{ LoadingState }} from "@/components/shared/page-states";

export default function Loading() {{
  return (
    <div className="mx-auto max-w-6xl px-4 py-16">
      <LoadingState message="{page.loading_state}" />
    </div>
  );
}}
"""


def error_source(page: PageSpec) -> str:
    msg = page.error_state.replace('"', '\\"')
    return f""""use client";

import {{ ErrorState }} from "@/components/shared/page-states";

export default function Error() {{
  return (
    <div className="mx-auto max-w-6xl px-4 py-16">
      <ErrorState message="{msg}" />
    </div>
  );
}}
"""
