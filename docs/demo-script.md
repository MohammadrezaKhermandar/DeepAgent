# Demo Script — Phase 5 (Recording Scenario)

**هدف:** ضبط دستی ۳–۵ دقیقه‌ای از جریان کامل تا گزارش تحویل.  
**نسخه قالب:** `TEMPLATE_VERSION=5.0.0` · **Next.js:** `15.5.18`  
این سند دستورات دقیق می‌دهد؛ ضبط خودکار انجام نمی‌شود.

## Prerequisites

```bash
uv sync --extra dev
node --version
pnpm --version   # or: corepack pnpm --version
```

---

## 1. Show repository structure

```bash
dir
dir src\ai_frontend_builder
dir skills
dir docs
```

نکته: `skills/accessibility` و `skills/seo` در ریشهٔ repo؛ خروجی runtime در `workspace/`.

---

## 2. Seven sub-agents + Coordinator

```bash
type AGENTS.md
```

توضیح دهید: `coordinator` + هفت متخصص (`product-analysis`, `design-system`, `color-branding`, `ui-components`, `animation`, `frontend-developer`, `code-review`).

---

## 3. Skills: accessibility and SEO

```bash
type skills\accessibility\SKILL.md
type skills\seo\SKILL.md
```

تأکید: Skills در زمان اجرا کشف می‌شوند — در هستهٔ Coordinator سخت‌کد نیستند.

---

## 4. Full build with Persian fixture

```bash
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md
```

تأیید `generated-app/package.json`:

- `"next": "15.5.18"`
- `"aifb": { "templateVersion": "5.0.0" }`

---

## 5. Todo progress + delegation events

```bash
type workspace\demo-fa\plan\plan.json
type workspace\demo-fa\logs\events.jsonl
```

روی رویدادهای `task_delegated` / `agent_completed` و پیشرفت Todo تمرکز کنید.

---

## 6. Generated specifications

```bash
dir workspace\demo-fa\specs
type workspace\demo-fa\specs\requirements.json
type workspace\demo-fa\specs\pages.json
```

---

## 7. Generated-app routes

```bash
dir workspace\demo-fa\generated-app\src\app
type workspace\demo-fa\generated-app\src\app\layout.tsx
type workspace\demo-fa\reports\generated-app-manifest.json
```

`lang="fa"` / `dir="rtl"` و مسیرهای home + about را نشان دهید.

---

## 8. Successful lint / typecheck / build

```bash
type workspace\demo-fa\reports\build-report.json
type workspace\demo-fa\reports\dependency-security-report.json
dir workspace\demo-fa\reports\build-logs
```

همهٔ مراحل `succeeded: true`؛ audit با `critical_count` / `high_count` برابر ۰.

---

## 9. Browser audit (Phase 5)

```bash
uv run aifb audit demo-fa
```

یا برای دمو بدون Chromium:

```bash
uv run aifb audit demo-fa --fake-playwright
```

تأیید `reports/browser-audit-report.json` با `succeeded: true`.

---

## 10. Screenshot gallery

```bash
start workspace\demo-fa\reports\browser\gallery.html
type workspace\demo-fa\reports\browser\screenshot-manifest.json
dir workspace\demo-fa\reports\browser\screenshots
```

ماتریس route × viewport × theme (light/dark).

---

## 11. Accessibility + SEO reports

```bash
type workspace\demo-fa\reports\browser\accessibility-report.json
type workspace\demo-fa\reports\browser\seo-report.json
```

**مهم برای روایت:** axe ≠ انطباق کامل WCAG؛ SEO فقط on-page — بدون ادعای رتبه‌بندی.

---

## 12. Status (read-only, no Node spawn)

```bash
uv run aifb status demo-fa
```

وضعیت build، browser audit، و مسیر گزارش‌ها — بدون اجرای مجدد audit.

---

## 13. Open generated application (local preview)

پس از `pnpm build` در `generated-app/`:

```bash
cd workspace\demo-fa\generated-app
pnpm start
```

مرورگر: `http://127.0.0.1:3000` (یا پورت چاپ‌شده). فقط loopback — **بدون URL عمومی**.

---

## 14. Switch dark / light theme

در UI، toggle تم را نشان دهید (`theme-toggle`).

---

## 15. Mobile responsive

پنجرهٔ مرورگر را باریک کنید یا DevTools device mode — ناوبری موبایل و RTL.

---

## 16. Final delivery report

```bash
uv run aifb finalize demo-fa --mock-model
type workspace\demo-fa\reports\final-delivery-report.md
type workspace\demo-fa\reports\final-quality-review.json
```

خلاصهٔ تحویل: مسیرها، وضعیت build/audit/a11y/SEO، و دستورالعمل اجرای محلی.

---

## Automated equivalent (CI / local verification)

```bash
uv run pytest -q
uv run pytest -m frontend_integration -vv
uv run pytest -m browser_integration -vv
uv run ruff check .
```

`browser_integration` نیازمند Chromium و شبکه برای نصب مرورگر است.

## What this demo does **not** show

- Figma یا Code Connect
- Deploy یا preview عمومی
- Pixel regression / visual diff
- ادعای WCAG کامل یا رتبهٔ SEO
