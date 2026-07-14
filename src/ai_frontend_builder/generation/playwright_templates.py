"""Protected Playwright scaffold templates for Phase 5 browser audit."""

from __future__ import annotations


def _ensure_newline(content: str) -> str:
    return content if content.endswith("\n") else content + "\n"


def playwright_config_ts() -> str:
    return _ensure_newline(
        """import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.PLAYWRIGHT_BASE_URL;
if (!baseURL) {
  throw new Error("PLAYWRIGHT_BASE_URL is required");
}

const browserReportDir = process.env.AIFB_BROWSER_REPORT_DIR ?? "../reports/browser";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  retries: 0,
  workers: 1,
  timeout: 120_000,
  reporter: [
    ["list"],
    [
      "json",
      {
        outputFile: process.env.AIFB_BROWSER_REPORT_DIR
          ? `${process.env.AIFB_BROWSER_REPORT_DIR}/playwright-results.json`
          : "../reports/browser/playwright-results.json",
      },
    ],
  ],
  use: {
    baseURL,
    screenshot: "off",
    trace: process.env.AIFB_KEEP_TRACES === "1" ? "on" : "retain-on-failure",
    headless: process.env.AIFB_HEADED !== "1",
  },
  outputDir: `${browserReportDir}/test-results`,
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
"""
    )


def routes_ts() -> str:
    return _ensure_newline(
        """import fs from "node:fs";
import path from "node:path";

import type { Page } from "@playwright/test";

export const VIEWPORTS = {
  mobile: { width: 390, height: 844, label: "mobile" },
  tablet: { width: 768, height: 1024, label: "tablet" },
  desktop: { width: 1440, height: 900, label: "desktop" },
} as const;

export type ViewportKey = keyof typeof VIEWPORTS;

export const THEMES = ["light", "dark"] as const;
export type Theme = (typeof THEMES)[number];

const DEFAULT_ROUTES = ["/", "/about"];

export function loadRoutes(): string[] {
  const raw = process.env.AIFB_AUDIT_ROUTES;
  if (!raw) {
    return [...DEFAULT_ROUTES];
  }
  try {
    const parsed: unknown = JSON.parse(raw);
    if (Array.isArray(parsed) && parsed.every((item) => typeof item === "string")) {
      return parsed;
    }
  } catch {
    // fall through to defaults
  }
  return [...DEFAULT_ROUTES];
}

export function routeSlug(route: string): string {
  if (route === "/") {
    return "home";
  }
  return route.replace(/^\\//, "").replace(/\\//g, "_");
}

export function screenshotName(route: string, viewport: string, theme: string): string {
  const filename = `${routeSlug(route)}__${viewport}__${theme}.png`;
  if (filename.includes("..") || path.isAbsolute(filename)) {
    throw new Error(`Unsafe screenshot filename: ${filename}`);
  }
  return filename;
}

export function reportDir(): string {
  return process.env.AIFB_BROWSER_REPORT_DIR ?? "../reports/browser";
}

export function runId(): string {
  return process.env.AIFB_RUN_ID ?? "latest";
}

export function ensureDir(dirPath: string): void {
  fs.mkdirSync(dirPath, { recursive: true });
}

export function safeJoinReportDir(...segments: string[]): string {
  for (const segment of segments) {
    if (segment.includes("..")) {
      throw new Error(`Path segment escapes reports/browser: ${segment}`);
    }
  }
  const base = path.resolve(reportDir());
  const target = path.resolve(base, ...segments);
  const relative = path.relative(base, target);
  if (relative.startsWith("..") || path.isAbsolute(relative)) {
    throw new Error(`Resolved path escapes reports/browser: ${segments.join("/")}`);
  }
  return target;
}

export function readJsonArray<T>(filePath: string): T[] {
  if (!fs.existsSync(filePath)) {
    return [];
  }
  try {
    const parsed: unknown = JSON.parse(fs.readFileSync(filePath, "utf-8"));
    return Array.isArray(parsed) ? (parsed as T[]) : [];
  } catch {
    return [];
  }
}

export function appendJsonArray<T>(filePath: string, entry: T): void {
  ensureDir(path.dirname(filePath));
  const items = readJsonArray<T>(filePath);
  items.push(entry);
  fs.writeFileSync(filePath, `${JSON.stringify(items, null, 2)}\\n`, "utf-8");
}

export function writeJson(filePath: string, data: unknown): void {
  ensureDir(path.dirname(filePath));
  fs.writeFileSync(filePath, `${JSON.stringify(data, null, 2)}\\n`, "utf-8");
}

export function readPngDimensions(filePath: string): { width: number; height: number } {
  try {
    const buffer = fs.readFileSync(filePath);
    if (buffer.length < 24 || buffer.toString("ascii", 1, 4) !== "PNG") {
      return { width: 0, height: 0 };
    }
    return {
      width: buffer.readUInt32BE(16),
      height: buffer.readUInt32BE(20),
    };
  } catch {
    return { width: 0, height: 0 };
  }
}

export async function applyTheme(page: Page, theme: Theme): Promise<void> {
  await page.emulateMedia({ colorScheme: theme });
  await page.evaluate((nextTheme) => {
    localStorage.setItem("theme", nextTheme);
    const root = document.documentElement;
    root.classList.remove("light", "dark");
    if (nextTheme === "dark") {
      root.classList.add("dark");
    }
  }, theme);

  const toggle = page.getByRole("button", { name: /تغییر حالت روشن و تاریک/i });
  if ((await toggle.count()) > 0) {
    const isDark = await page.evaluate(() =>
      document.documentElement.classList.contains("dark"),
    );
    const wantsDark = theme === "dark";
    if (isDark !== wantsDark) {
      await toggle.click();
      await page.waitForTimeout(250);
    }
  }
}

export async function settlePage(page: Page): Promise<void> {
  await page.addStyleTag({
    content: `
      *, *::before, *::after {
        animation-duration: 0.01ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.01ms !important;
        scroll-behavior: auto !important;
      }
    `,
  });
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(300);
}
"""
    )


def visual_spec_ts() -> str:
    return _ensure_newline(
        """import fs from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

import {
  VIEWPORTS,
  THEMES,
  appendJsonArray,
  applyTheme,
  loadRoutes,
  readPngDimensions,
  reportDir,
  routeSlug,
  runId,
  safeJoinReportDir,
  screenshotName,
  settlePage,
} from "./routes";

const routes = loadRoutes();
const screenshotRunId = runId();

for (const route of routes) {
  for (const viewportKey of Object.keys(VIEWPORTS) as Array<keyof typeof VIEWPORTS>) {
    const viewport = VIEWPORTS[viewportKey];
    for (const theme of THEMES) {
      test(`visual ${route} @ ${viewport.label} / ${theme}`, async ({ page }) => {
        await page.setViewportSize({ width: viewport.width, height: viewport.height });
        await page.goto(route, { waitUntil: "domcontentloaded" });
        await applyTheme(page, theme);
        await settlePage(page);

        const filename = screenshotName(route, viewport.label, theme);
        const screenshotDir = safeJoinReportDir("screenshots", screenshotRunId);
        const screenshotPath = path.join(screenshotDir, filename);
        const relativePath = path
          .join("screenshots", screenshotRunId, filename)
          .replace(/\\\\/g, "/");

        await page.screenshot({ path: screenshotPath, fullPage: true });

        const stat = fs.statSync(screenshotPath);
        const dimensions = readPngDimensions(screenshotPath);

        const manifestPath = safeJoinReportDir("screenshots-raw.json");
        appendJsonArray(manifestPath, {
          route,
          route_slug: routeSlug(route),
          viewport: viewport.label,
          theme,
          relative_path: relativePath,
          width: dimensions.width,
          height: dimensions.height,
          byte_size: stat.size,
          run_id: screenshotRunId,
          captured_at: new Date().toISOString(),
        });

        expect(stat.size, `screenshot must not be empty: ${relativePath}`).toBeGreaterThan(0);
        expect(path.resolve(screenshotPath).startsWith(path.resolve(reportDir()))).toBeTruthy();
      });
    }
  }
}
"""
    )


def accessibility_spec_ts() -> str:
    return _ensure_newline(
        """import AxeBuilder from "@axe-core/playwright";
import { test } from "@playwright/test";

import {
  THEMES,
  VIEWPORTS,
  applyTheme,
  loadRoutes,
  readJsonArray,
  safeJoinReportDir,
  settlePage,
  writeJson,
} from "./routes";

const routes = loadRoutes();
const desktop = VIEWPORTS.desktop;
const results: Array<{
  route: string;
  theme: string;
  violations: Array<{
    id: string;
    impact: string | null | undefined;
    description: string;
    helpUrl: string;
    nodes: Array<{
      html: string;
      target: string[];
      failureSummary: string | undefined;
    }>;
  }>;
}> = [];

for (const route of routes) {
  for (const theme of THEMES) {
    test(`accessibility ${route} / ${theme}`, async ({ page }) => {
      await page.setViewportSize({ width: desktop.width, height: desktop.height });
      await page.goto(route, { waitUntil: "domcontentloaded" });
      await applyTheme(page, theme);
      await settlePage(page);

      const axeResults = await new AxeBuilder({ page }).analyze();
      const violations = axeResults.violations.map((violation) => ({
        id: violation.id,
        impact: violation.impact,
        description: violation.description,
        helpUrl: violation.helpUrl,
        nodes: violation.nodes.map((node) => ({
          html: node.html,
          target: node.target.map(String),
          failureSummary: node.failureSummary,
        })),
      }));

      results.push({ route, theme, violations });
    });
  }
}

test.afterAll(() => {
  const outputPath = safeJoinReportDir("accessibility-raw.json");
  const existing = readJsonArray<typeof results[number]>(outputPath);
  writeJson(outputPath, [...existing, ...results]);
});
"""
    )


def seo_spec_ts() -> str:
    return _ensure_newline(
        """import { test } from "@playwright/test";

import {
  VIEWPORTS,
  loadRoutes,
  readJsonArray,
  safeJoinReportDir,
  settlePage,
  writeJson,
} from "./routes";

const routes = loadRoutes();
const desktop = VIEWPORTS.desktop;
const results: Array<Record<string, unknown>> = [];

for (const route of routes) {
  test(`seo ${route}`, async ({ page }) => {
    await page.setViewportSize({ width: desktop.width, height: desktop.height });
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto(route, { waitUntil: "domcontentloaded" });
    await settlePage(page);

    const seo = await page.evaluate(() => {
      const metaContent = (name: string) =>
        document.querySelector(`meta[name="${name}"]`)?.getAttribute("content") ?? null;
      const metaProperty = (property: string) =>
        document.querySelector(`meta[property="${property}"]`)?.getAttribute("content") ?? null;
      const metaTwitter = (name: string) =>
        document.querySelector(`meta[name="${name}"]`)?.getAttribute("content") ?? null;

      const headings = Array.from(document.querySelectorAll("h1, h2, h3, h4, h5, h6")).map(
        (node) => node.tagName.toLowerCase(),
      );

      const landmarkTags = ["main", "nav", "header", "footer", "aside"] as const;
      const landmarks: Record<string, number> = {};
      for (const tag of landmarkTags) {
        landmarks[tag] = document.querySelectorAll(tag).length;
      }

      const origin = window.location.origin;
      const internalLinks = Array.from(document.querySelectorAll("a[href]"))
        .map((anchor) => {
          const href = anchor.getAttribute("href") ?? "";
          const text = (anchor.textContent ?? "").trim();
          return { href, text };
        })
        .filter((link) => {
          if (!link.href || link.href.startsWith("#")) {
            return false;
          }
          if (link.href.startsWith("/")) {
            return true;
          }
          try {
            const url = new URL(link.href, window.location.href);
            return url.origin === origin;
          } catch {
            return false;
          }
        });

      const openGraph: Record<string, string> = {};
      document.querySelectorAll('meta[property^="og:"]').forEach((node) => {
        const property = node.getAttribute("property");
        const content = node.getAttribute("content");
        if (property && content) {
          openGraph[property] = content;
        }
      });

      const twitter: Record<string, string> = {};
      document.querySelectorAll('meta[name^="twitter:"]').forEach((node) => {
        const name = node.getAttribute("name");
        const content = node.getAttribute("content");
        if (name && content) {
          twitter[name] = content;
        }
      });

      const robots = metaContent("robots");
      const canonicalNode = document.querySelector('link[rel="canonical"]');
      const canonical = canonicalNode?.getAttribute("href") ?? null;
      const hasNoindex = robots !== null && /noindex/i.test(robots);

      return {
        title: document.title,
        metaDescription: metaContent("description"),
        lang: document.documentElement.lang,
        dir: document.documentElement.dir,
        h1Count: document.querySelectorAll("h1").length,
        headingOrder: headings,
        landmarks,
        internalLinks,
        openGraph,
        twitter,
        robots,
        canonical,
        hasNoindex,
      };
    });

    results.push({
      route,
      theme: "light",
      viewport: desktop.label,
      ...seo,
      collected_at: new Date().toISOString(),
    });
  });
}

test.afterAll(() => {
  const outputPath = safeJoinReportDir("seo-raw.json");
  const existing = readJsonArray<Record<string, unknown>>(outputPath);
  writeJson(outputPath, [...existing, ...results]);
});
"""
    )


def runtime_spec_ts() -> str:
    return _ensure_newline(
        """import { expect, test } from "@playwright/test";

import {
  THEMES,
  VIEWPORTS,
  applyTheme,
  loadRoutes,
  readJsonArray,
  safeJoinReportDir,
  settlePage,
  writeJson,
} from "./routes";

const routes = loadRoutes();
const desktop = VIEWPORTS.desktop;

type RuntimeEntry = {
  route: string;
  theme: string;
  consoleErrors: Array<{ message: string; location?: string }>;
  pageErrors: Array<{ message: string }>;
  failedRequests: Array<{
    url: string;
    method: string;
    failureText?: string;
    status?: number;
    resourceType?: string;
  }>;
  reducedMotionLoaded: boolean;
};

type LayoutEntry = {
  route: string;
  theme: string;
  viewport: string;
  status: number;
  lang: string;
  dir: string;
  h1Count: number;
  horizontalOverflow: boolean;
  scrollWidth: number;
  innerWidth: number;
  themeTogglePresent: boolean;
  themeSwitchWorks: boolean;
  lightBackground: string;
  darkBackground: string;
};

const runtimeResults: RuntimeEntry[] = [];
const layoutResults: LayoutEntry[] = [];

for (const route of routes) {
  for (const theme of THEMES) {
    test(`runtime ${route} / ${theme}`, async ({ page }) => {
      const consoleErrors: RuntimeEntry["consoleErrors"] = [];
      const pageErrors: RuntimeEntry["pageErrors"] = [];
      const failedRequests: RuntimeEntry["failedRequests"] = [];

      page.on("console", (message) => {
        if (message.type() === "error") {
          consoleErrors.push({
            message: message.text(),
            location: message.location().url || undefined,
          });
        }
      });

      page.on("pageerror", (error) => {
        pageErrors.push({ message: error.message });
      });

      page.on("requestfailed", (request) => {
        failedRequests.push({
          url: request.url(),
          method: request.method(),
          failureText: request.failure()?.errorText,
          resourceType: request.resourceType(),
        });
      });

      page.on("response", (response) => {
        const url = response.url();
        if (response.status() >= 400) {
          failedRequests.push({
            url,
            method: response.request().method(),
            status: response.status(),
            resourceType: response.request().resourceType(),
          });
        }
      });

      await page.setViewportSize({ width: desktop.width, height: desktop.height });
      const response = await page.goto(route, { waitUntil: "domcontentloaded" });
      await applyTheme(page, theme);
      await settlePage(page);

      const layout = await page.evaluate(async () => {
        const readBackground = () =>
          getComputedStyle(document.body).backgroundColor ||
          getComputedStyle(document.documentElement).backgroundColor;

        const toggle = document.querySelector(
          'button[aria-label="تغییر حالت روشن و تاریک"]',
        );
        const themeTogglePresent = Boolean(toggle);

        const lightBackground = readBackground();
        const hadDarkClass = document.documentElement.classList.contains("dark");

        if (toggle instanceof HTMLButtonElement) {
          toggle.click();
          await new Promise((resolve) => setTimeout(resolve, 250));
        } else {
          document.documentElement.classList.toggle("dark", !hadDarkClass);
          localStorage.setItem("theme", hadDarkClass ? "light" : "dark");
          await new Promise((resolve) => setTimeout(resolve, 100));
        }

        const darkBackground = readBackground();
        const nowDark = document.documentElement.classList.contains("dark");
        const themeSwitchWorks =
          lightBackground !== darkBackground || nowDark !== hadDarkClass;

        return {
          lang: document.documentElement.lang,
          dir: document.documentElement.dir,
          h1Count: document.querySelectorAll("h1").length,
          scrollWidth: document.documentElement.scrollWidth,
          innerWidth: window.innerWidth,
          horizontalOverflow: document.documentElement.scrollWidth > window.innerWidth + 1,
          themeTogglePresent,
          themeSwitchWorks,
          lightBackground,
          darkBackground,
        };
      });

      layoutResults.push({
        route,
        theme,
        viewport: desktop.label,
        status: response?.status() ?? 0,
        ...layout,
      });

      expect(response, `navigation must succeed for ${route}`).not.toBeNull();
      expect(response?.ok(), `HTTP status must be OK for ${route}`).toBeTruthy();

      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.reload({ waitUntil: "domcontentloaded" });
      await settlePage(page);
      const reducedMotionLoaded = await page.evaluate(
        () => document.readyState === "complete" || document.body !== null,
      );

      runtimeResults.push({
        route,
        theme,
        consoleErrors,
        pageErrors,
        failedRequests,
        reducedMotionLoaded,
      });
    });
  }
}

test.afterAll(() => {
  const runtimePath = safeJoinReportDir("runtime-raw.json");
  const layoutPath = safeJoinReportDir("layout-raw.json");
  const existingRuntime = readJsonArray<RuntimeEntry>(runtimePath);
  const existingLayout = readJsonArray<LayoutEntry>(layoutPath);
  writeJson(runtimePath, [...existingRuntime, ...runtimeResults]);
  writeJson(layoutPath, [...existingLayout, ...layoutResults]);
});
"""
    )
