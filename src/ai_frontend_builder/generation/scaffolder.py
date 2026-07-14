"""Deterministic Next.js scaffolding under generated-app/ (protected files)."""

from __future__ import annotations

import json
from typing import Any

from ai_frontend_builder.contracts.models import (
    BrandingSpec,
    DesignTokenSpec,
    GeneratedAppFile,
    GenerationPlan,
    RequirementsSpec,
)
from ai_frontend_builder.generation.dependencies import TEMPLATE_VERSION
from ai_frontend_builder.generation.playwright_templates import (
    accessibility_spec_ts,
    playwright_config_ts,
    routes_ts,
    runtime_spec_ts,
    seo_spec_ts,
    visual_spec_ts,
)
from ai_frontend_builder.generation.writer import GeneratedAppWriter, WrittenFileMeta


def _deps_map(plan: GenerationPlan, *, dev: bool) -> dict[str, str]:
    return {
        dep.name: dep.version
        for dep in plan.required_dependencies
        if dep.dev is dev
    }


def _token_map(tokens: list[DesignTokenSpec], branding: BrandingSpec) -> dict[str, str]:
    by_name = {t.name: t.value for t in tokens}
    primary = by_name.get("color-primary", branding.primary_color)
    radius = by_name.get("radius-md", "0.5rem")
    space = by_name.get("space-md", "1rem")
    neutrals = branding.neutral_scale or [
        "#0B1220",
        "#1E293B",
        "#64748B",
        "#E2E8F0",
        "#F8FAFC",
    ]
    return {
        "primary": primary,
        "secondary": branding.secondary_color,
        "accent": branding.accent_color,
        "radius": radius,
        "space": space,
        "fg": neutrals[0],
        "muted": neutrals[2],
        "border": neutrals[3],
        "bg": neutrals[4],
        "card": "#FFFFFF",
        "dark-bg": neutrals[0],
        "dark-fg": neutrals[4],
        "dark-card": neutrals[1],
        "dark-border": neutrals[2],
        # Slate-400: sufficient AA contrast on dark-bg / dark-card (axe color-contrast).
        "dark-muted": "#94A3B8",
    }


class NextProjectScaffolder:
    """Create protected framework files and base UI primitives."""

    def __init__(self, writer: GeneratedAppWriter) -> None:
        self.writer = writer
        self._written: list[WrittenFileMeta] = []

    def scaffold(
        self,
        plan: GenerationPlan,
        *,
        requirements: RequirementsSpec,
        branding: BrandingSpec,
        tokens: list[DesignTokenSpec],
    ) -> list[GeneratedAppFile]:
        self._written.clear()
        values = _token_map(tokens, branding)
        self._write("package.json", self._package_json(plan, branding), allow_protected=True)
        self._write("tsconfig.json", self._tsconfig(), allow_protected=True)
        self._write("next.config.ts", self._next_config(), allow_protected=True)
        self._write("postcss.config.mjs", self._postcss(), allow_protected=True)
        self._write("eslint.config.mjs", self._eslint(), allow_protected=True)
        self._write("components.json", self._components_json(), allow_protected=True)
        self._write("playwright.config.ts", self._playwright_config(), allow_protected=True)
        self._write("e2e/routes.ts", self._e2e_routes(), allow_protected=True)
        self._write("e2e/visual.spec.ts", self._e2e_visual(), allow_protected=True)
        self._write(
            "e2e/accessibility.spec.ts", self._e2e_accessibility(), allow_protected=True
        )
        self._write("e2e/seo.spec.ts", self._e2e_seo(), allow_protected=True)
        self._write("e2e/runtime.spec.ts", self._e2e_runtime(), allow_protected=True)
        self._write("README.md", self._readme(branding), allow_protected=False)
        self._write(
            "src/app/globals.css",
            self._globals_css(values, branding),
            allow_protected=True,
        )
        self._write(
            "src/app/layout.tsx",
            self._layout(requirements, branding),
            allow_protected=True,
        )
        self._write("src/lib/utils.ts", self._utils(), allow_protected=True)
        self._write(
            "src/components/theme-provider.tsx",
            self._theme_provider(),
            allow_protected=True,
        )
        self._write(
            "src/components/ui/direction.tsx",
            self._direction(),
            allow_protected=True,
        )
        # Base UI + shell primitives (agent may extend, but base set is scaffolded)
        for rel, content in self._base_ui_files().items():
            self._write(rel, content, allow_protected=False)
        self._write(
            "src/components/theme-toggle.tsx",
            self._theme_toggle(),
            allow_protected=False,
        )
        self._write("src/lib/navigation.ts", self._navigation(plan), allow_protected=False)
        self._write("src/lib/fixtures.ts", self._fixtures(branding), allow_protected=False)
        self._write("src/types/index.ts", self._types(), allow_protected=False)
        self._write(
            "src/app/not-found.tsx",
            self._not_found(),
            allow_protected=False,
        )

        return [
            GeneratedAppFile(
                relative_path=meta.relative_path,
                category="scaffold" if meta.protected else "base",
                generated_by="scaffolder",
                protected=meta.protected,
                content_sha256=meta.content_sha256,
                size_bytes=meta.size_bytes,
            )
            for meta in self._written
        ]

    def _write(self, relative: str, content: str, *, allow_protected: bool) -> None:
        meta = self.writer.write_text(
            relative,
            content if content.endswith("\n") else content + "\n",
            allow_protected=allow_protected,
            generated_by="scaffolder",
        )
        self._written.append(meta)

    def _package_json(self, plan: GenerationPlan, branding: BrandingSpec) -> str:
        payload: dict[str, Any] = {
            "name": branding.brand_name.lower().replace(" ", "-")[:64] or "generated-app",
            "version": "0.1.0",
            "private": True,
            "packageManager": "pnpm@9.15.0",
            "aifb": {
                "templateVersion": plan.template_version or TEMPLATE_VERSION,
            },
            "scripts": {
                "dev": "next dev",
                "build": "next build",
                "start": "next start",
                "lint": "next lint",
                "typecheck": "tsc --noEmit",
            },
            "dependencies": _deps_map(plan, dev=False),
            "devDependencies": _deps_map(plan, dev=True),
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)

    def _tsconfig(self) -> str:
        return json.dumps(
            {
                "compilerOptions": {
                    "target": "ES2017",
                    "lib": ["dom", "dom.iterable", "esnext"],
                    "allowJs": False,
                    "skipLibCheck": True,
                    "strict": True,
                    "noEmit": True,
                    "esModuleInterop": True,
                    "module": "esnext",
                    "moduleResolution": "bundler",
                    "resolveJsonModule": True,
                    "isolatedModules": True,
                    "jsx": "preserve",
                    "incremental": True,
                    "plugins": [{"name": "next"}],
                    "paths": {"@/*": ["./src/*"]},
                },
                "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts"],
                "exclude": ["node_modules", "e2e", "playwright.config.ts"],
            },
            indent=2,
        )

    def _playwright_config(self) -> str:
        return playwright_config_ts()

    def _e2e_routes(self) -> str:
        return routes_ts()

    def _e2e_visual(self) -> str:
        return visual_spec_ts()

    def _e2e_accessibility(self) -> str:
        return accessibility_spec_ts()

    def _e2e_seo(self) -> str:
        return seo_spec_ts()

    def _e2e_runtime(self) -> str:
        return runtime_spec_ts()

    def _next_config(self) -> str:
        return """import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
};

export default nextConfig;
"""

    def _postcss(self) -> str:
        return """const config = {
  plugins: {
    "@tailwindcss/postcss": {},
  },
};

export default config;
"""

    def _eslint(self) -> str:
        return """/** @type {import("eslint").Linter.Config[]} */
const eslintConfig = [
  {
    ignores: [".next/**", "node_modules/**"],
  },
  {
    rules: {
      "no-unused-vars": "warn",
    },
  },
];

export default eslintConfig;
"""

    def _components_json(self) -> str:
        return json.dumps(
            {
                "$schema": "https://ui.shadcn.com/schema.json",
                "style": "new-york",
                "rsc": True,
                "tsx": True,
                "tailwind": {
                    "config": "",
                    "css": "src/app/globals.css",
                    "baseColor": "slate",
                    "cssVariables": True,
                },
                "aliases": {
                    "components": "@/components",
                    "utils": "@/lib/utils",
                    "ui": "@/components/ui",
                    "lib": "@/lib",
                },
            },
            indent=2,
        )

    def _readme(self, branding: BrandingSpec) -> str:
        return f"""# {branding.brand_name}

اپلیکیشن Next.js تولیدشده توسط AI Frontend Builder (فاز ۳).

> نصب وابستگی‌ها و build در فاز ۴ انجام می‌شود — این مخزن صرفاً سورس تولیدشده است.

```bash
pnpm install
pnpm dev
```
"""

    def _globals_css(self, values: dict[str, str], branding: BrandingSpec) -> str:
        fallbacks = ", ".join(branding.font_fallback) if branding.font_fallback else "Tahoma, sans-serif"
        return f"""@import "tailwindcss";
@import "@fontsource-variable/vazirmatn/wght.css";

:root {{
  --background: {values["bg"]};
  --foreground: {values["fg"]};
  --card: {values["card"]};
  --card-foreground: {values["fg"]};
  --primary: {values["primary"]};
  --primary-foreground: #ffffff;
  --secondary: {values["secondary"]};
  --secondary-foreground: #ffffff;
  --muted: {values["border"]};
  --muted-foreground: {values["muted"]};
  --accent: {values["accent"]};
  --accent-foreground: {values["fg"]};
  --destructive: #dc2626;
  --border: {values["border"]};
  --input: {values["border"]};
  --ring: {values["primary"]};
  --radius: {values["radius"]};
  --space-md: {values["space"]};
  --font-sans: "Vazirmatn Variable", {fallbacks};
}}

.dark {{
  --background: {values["dark-bg"]};
  --foreground: {values["dark-fg"]};
  --card: {values["dark-card"]};
  --card-foreground: {values["dark-fg"]};
  --primary: {values["primary"]};
  --primary-foreground: #ffffff;
  --secondary: {values["secondary"]};
  --secondary-foreground: #ffffff;
  --muted: {values["dark-border"]};
  --muted-foreground: {values["dark-muted"]};
  --accent: {values["accent"]};
  --accent-foreground: {values["dark-fg"]};
  --destructive: #f87171;
  --border: {values["dark-border"]};
  --input: {values["dark-border"]};
  --ring: {values["primary"]};
}}

@theme inline {{
  --color-background: var(--background);
  --color-foreground: var(--foreground);
  --color-card: var(--card);
  --color-card-foreground: var(--card-foreground);
  --color-primary: var(--primary);
  --color-primary-foreground: var(--primary-foreground);
  --color-secondary: var(--secondary);
  --color-secondary-foreground: var(--secondary-foreground);
  --color-muted: var(--muted);
  --color-muted-foreground: var(--muted-foreground);
  --color-accent: var(--accent);
  --color-accent-foreground: var(--accent-foreground);
  --color-destructive: var(--destructive);
  --color-border: var(--border);
  --color-input: var(--input);
  --color-ring: var(--ring);
  --radius-md: var(--radius);
  --font-sans: var(--font-sans);
}}

@layer base {{
  * {{
    @apply border-border;
  }}
  html {{
    scroll-behavior: smooth;
  }}
  @media (prefers-reduced-motion: reduce) {{
    html {{
      scroll-behavior: auto;
    }}
    *,
    *::before,
    *::after {{
      animation-duration: 0.01ms !important;
      animation-iteration-count: 1 !important;
      transition-duration: 0.01ms !important;
    }}
  }}
  body {{
    @apply bg-background text-foreground font-sans antialiased;
  }}
  :focus-visible {{
    outline: 2px solid var(--ring);
    outline-offset: 2px;
  }}
}}

@layer utilities {{
  .animate-fade-in {{
    animation: fade-in 400ms ease-out both;
  }}
  @keyframes fade-in {{
    from {{
      opacity: 0;
      transform: translateY(0.5rem);
    }}
    to {{
      opacity: 1;
      transform: translateY(0);
    }}
  }}
}}
"""

    def _layout(self, requirements: RequirementsSpec, branding: BrandingSpec) -> str:
        return f"""import type {{ Metadata }} from "next";
import {{ DirectionProvider }} from "@/components/ui/direction";
import {{ ThemeProvider }} from "@/components/theme-provider";
import {{ AppShell }} from "@/components/app-shell/app-shell";
import "./globals.css";

export const metadata: Metadata = {{
  title: "{branding.brand_name}",
  description: "{branding.tagline_fa}",
}};

export default function RootLayout({{
  children,
}}: Readonly<{{
  children: React.ReactNode;
}}>) {{
  return (
    <html lang="{requirements.language}" dir="{requirements.direction}" suppressHydrationWarning>
      <body>
        <ThemeProvider attribute="class" defaultTheme="system" enableSystem>
          <DirectionProvider direction="{requirements.direction}">
            <AppShell>{{children}}</AppShell>
          </DirectionProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}}
"""

    def _utils(self) -> str:
        return """import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
"""

    def _theme_provider(self) -> str:
        return """"use client";

import * as React from "react";
import { ThemeProvider as NextThemesProvider } from "next-themes";

export function ThemeProvider({
  children,
  ...props
}: React.ComponentProps<typeof NextThemesProvider>) {
  return <NextThemesProvider {...props}>{children}</NextThemesProvider>;
}
"""

    def _direction(self) -> str:
        return """"use client";

import * as React from "react";

type Direction = "rtl" | "ltr";

const DirectionContext = React.createContext<Direction>("rtl");

export function DirectionProvider({
  direction = "rtl",
  children,
}: {
  direction?: Direction;
  children: React.ReactNode;
}) {
  return (
    <DirectionContext.Provider value={direction}>
      <div dir={direction} className="min-h-screen">
        {children}
      </div>
    </DirectionContext.Provider>
  );
}

export function useDirection() {
  return React.useContext(DirectionContext);
}
"""

    def _theme_toggle(self) -> str:
        return """"use client";

import * as React from "react";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { Button } from "@/components/ui/button";

export function ThemeToggle() {
  const { theme, setTheme } = useTheme();
  const [mounted, setMounted] = React.useState(false);
  React.useEffect(() => setMounted(true), []);
  if (!mounted) {
    return (
      <Button variant="outline" size="icon" aria-label="تغییر حالت روشن و تاریک" disabled>
        <Sun className="size-4" />
      </Button>
    );
  }
  const isDark = theme === "dark";
  return (
    <Button
      variant="outline"
      size="icon"
      aria-label="تغییر حالت روشن و تاریک"
      onClick={() => setTheme(isDark ? "light" : "dark")}
    >
      {isDark ? <Sun className="size-4" /> : <Moon className="size-4" />}
    </Button>
  );
}
"""

    def _navigation(self, plan: GenerationPlan) -> str:
        items = [
            {"href": r.route, "label": r.title_fa, "id": r.page_id} for r in plan.routes
        ]
        return (
            "export type NavItem = { href: string; label: string; id: string };\n\n"
            f"export const navigation: NavItem[] = {json.dumps(items, ensure_ascii=False, indent=2)};\n"
        )

    def _fixtures(self, branding: BrandingSpec) -> str:
        return f"""export const siteCopy = {{
  brand: {json.dumps(branding.brand_name, ensure_ascii=False)},
  tagline: {json.dumps(branding.tagline_fa, ensure_ascii=False)},
  cta: "شروع کنید",
  contactCta: "تماس با ما",
  emptyDefault: "محتوایی برای نمایش وجود ندارد.",
  loadingDefault: "در حال بارگذاری…",
  errorDefault: "خطایی رخ داد. لطفاً دوباره تلاش کنید.",
}};
"""

    def _types(self) -> str:
        return """export type PageState = "normal" | "loading" | "empty" | "error";
"""

    def _not_found(self) -> str:
        return """import Link from "next/link";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <section className="mx-auto flex min-h-[50vh] max-w-3xl flex-col items-center justify-center gap-4 px-4 text-center">
      <h1 className="text-3xl font-bold">صفحه پیدا نشد</h1>
      <p className="text-muted-foreground">مسیر درخواست‌شده وجود ندارد.</p>
      <Button asChild>
        <Link href="/">بازگشت به خانه</Link>
      </Button>
    </section>
  );
}
"""

    def _base_ui_files(self) -> dict[str, str]:
        return {
            "src/components/ui/button.tsx": """import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground hover:opacity-90",
        outline: "border border-border bg-background hover:bg-muted",
        secondary: "bg-secondary text-secondary-foreground hover:opacity-90",
        ghost: "hover:bg-muted",
      },
      size: {
        default: "h-10 px-4 py-2",
        sm: "h-8 rounded-md px-3 text-xs",
        lg: "h-11 rounded-md px-8",
        icon: "size-10",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp className={cn(buttonVariants({ variant, size, className }))} ref={ref} {...props} />
    );
  },
);
Button.displayName = "Button";
""",
            "src/components/ui/card.tsx": """import * as React from "react";
import { cn } from "@/lib/utils";

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("rounded-lg border border-border bg-card text-card-foreground shadow-sm", className)}
      {...props}
    />
  );
}

export function CardHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex flex-col gap-1.5 p-6", className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("text-lg font-semibold leading-none", className)} {...props} />;
}

export function CardContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-6 pt-0", className)} {...props} />;
}
""",
            "src/components/ui/badge.tsx": """import { cn } from "@/lib/utils";

export function Badge({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "inline-flex items-center rounded-full border border-border px-2.5 py-0.5 text-xs font-semibold",
        className,
      )}
      {...props}
    />
  );
}
""",
            "src/components/ui/separator.tsx": """"use client";

import * as SeparatorPrimitive from "@radix-ui/react-separator";
import { cn } from "@/lib/utils";

export function Separator({
  className,
  orientation = "horizontal",
  ...props
}: React.ComponentProps<typeof SeparatorPrimitive.Root>) {
  return (
    <SeparatorPrimitive.Root
      orientation={orientation}
      className={cn(
        "shrink-0 bg-border",
        orientation === "horizontal" ? "h-px w-full" : "h-full w-px",
        className,
      )}
      {...props}
    />
  );
}
""",
            "src/components/ui/skeleton.tsx": """import { cn } from "@/lib/utils";

export function Skeleton({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("animate-pulse rounded-md bg-muted", className)} {...props} />;
}
""",
            "src/components/ui/alert.tsx": """import { cn } from "@/lib/utils";

export function Alert({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      role="alert"
      className={cn("rounded-lg border border-border bg-card p-4 text-card-foreground", className)}
      {...props}
    />
  );
}
""",
            "src/components/shared/page-states.tsx": """import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";

export function LoadingState({ message = "در حال بارگذاری…" }: { message?: string }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-live="polite">
      <p className="text-sm text-muted-foreground">{message}</p>
      <Skeleton className="h-8 w-1/2" />
      <Skeleton className="h-24 w-full" />
    </div>
  );
}

export function EmptyState({ message = "محتوایی برای نمایش وجود ندارد." }: { message?: string }) {
  return (
    <Alert>
      <p>{message}</p>
    </Alert>
  );
}

export function ErrorState({ message = "خطایی رخ داد. لطفاً دوباره تلاش کنید." }: { message?: string }) {
  return (
    <Alert className="border-destructive text-destructive">
      <p>{message}</p>
    </Alert>
  );
}
""",
            "src/components/app-shell/app-shell.tsx": """import Link from "next/link";
import { navigation } from "@/lib/navigation";
import { siteCopy } from "@/lib/fixtures";
import { ThemeToggle } from "@/components/theme-toggle";
import { MobileNav } from "@/components/app-shell/mobile-nav";

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-border bg-card/80 backdrop-blur">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between gap-4 px-4">
          <div className="flex items-center gap-6">
            <Link href="/" className="text-lg font-bold text-foreground">
              {siteCopy.brand}
            </Link>
            <nav aria-label="ناوبری اصلی" className="hidden items-center gap-4 md:flex">
              {navigation.map((item) => (
                <Link
                  key={item.id}
                  href={item.href}
                  className="text-sm text-muted-foreground transition-colors hover:text-foreground"
                >
                  {item.label}
                </Link>
              ))}
            </nav>
          </div>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <MobileNav />
          </div>
        </div>
      </header>
      <main className="flex-1">{children}</main>
      <footer className="border-t border-border py-8 text-center text-sm text-muted-foreground">
        {siteCopy.brand} — {siteCopy.tagline}
      </footer>
    </div>
  );
}
""",
            "src/components/app-shell/mobile-nav.tsx": """"use client";

import * as React from "react";
import Link from "next/link";
import { Menu } from "lucide-react";
import { navigation } from "@/lib/navigation";
import { Button } from "@/components/ui/button";

export function MobileNav() {
  const [open, setOpen] = React.useState(false);
  return (
    <div className="md:hidden">
      <Button
        variant="outline"
        size="icon"
        aria-label="باز کردن منو"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        <Menu className="size-4" />
      </Button>
      {open ? (
        <div className="absolute inset-x-0 top-16 z-40 border-b border-border bg-card p-4 shadow-sm animate-fade-in">
          <nav aria-label="ناوبری موبایل" className="flex flex-col gap-3">
            {navigation.map((item) => (
              <Link
                key={item.id}
                href={item.href}
                className="text-sm"
                onClick={() => setOpen(false)}
              >
                {item.label}
              </Link>
            ))}
          </nav>
        </div>
      ) : null}
    </div>
  );
}
""",
        }
