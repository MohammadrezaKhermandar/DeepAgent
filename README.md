# AI Frontend Builder

عامل عمیق فارسی‌محور برای ساخت فرانت‌اند Next.js از روی شرح محصول.

> **وضعیت فعلی: فاز ۵ (کیفیت نهایی، ممیزی مرورگر، Skills) کامل شده است (مشروط به در دسترس بودن pnpm و Chromium برای ممیزی واقعی).** مشخصات و تولید سورس در فاز ۲/۳ انجام می‌شود؛ سپس نصب وابسته، **امنیت وابستگی (سیاست نسخه + `pnpm audit`)**, lint، typecheck، production build، بازبینی سورس و تعمیر محدود (حداکثر ۲ دور) اجرا می‌شود. فاز ۵ پیش‌نمایش production محلی، Playwright + axe، اجرای Skills دسترس‌پذیری/SEO، بازبینی کیفیت نهایی و گزارش تحویل را اضافه می‌کند.

## معماری (خلاصه)

- Coordinator با `create_deep_agent` + تفویض `task`
- **فاز ۳:** scaffolder قطعی + `frontend-developer` برای صفحات محصول
- **فاز ۴ / ۴.۱:** `SafeCommandRunner` (allowlist شامل audit) → BuildReport + DependencySecurityReport → `code-review` → تعمیر agent-owned → گزارش نهایی
- **فاز ۵:** build موفق → `PreviewServerManager` (فقط `127.0.0.1`، `pnpm start`) → Playwright + axe → Skills `accessibility` / `seo` (کشف runtime) → `FinalQualityReview` (read-only) → تعمیر محدود (≤۲) → `FinalDeliveryReport`
- Baseline محافظت‌شده: **next@15.5.18** (نه `latest`، نه Next 16)، قالب `TEMPLATE_VERSION=5.0.0`
- Mock با `ScriptedChatModel` روی گراف واقعی — بدون OpenAI

### محدودیت‌های فاز ۵

- Skills دسترس‌پذیری و SEO در زمان اجرا از `skills/` کشف می‌شوند؛ نام‌ها در هستهٔ Coordinator سخت‌کد نشده‌اند.
- axe فقط مسائل قابل آزمون خودکار را می‌یابد — **ادعای انطباق کامل WCAG نمی‌شود**.
- بررسی SEO فقط on-page است — **رتبه‌بندی تضمین نمی‌شود**.
- اسکرین‌شات‌ها برای گالری و بازبینی انسانی‌اند؛ **بدون pixel regression / visual diff**.
- پیش‌نمایش فقط روی loopback است — **بدون URL عمومی یا deploy**.

## پیش‌نیازها

- Python 3.12+
- Node.js 20+ و **pnpm** (npm/yarn پذیرفته نیست)
- Chromium برای ممیزی واقعی مرورگر (نصب از طریق allowlist؛ زیر)

```bash
# فعال‌سازی pnpm از طریق Corepack (بدون نصب سراسری npm)
corepack enable
corepack prepare pnpm@9.15.0 --activate
```

اگر `pnpm` در PATH نباشد، `node …/corepack.js pnpm` به‌عنوان fallback امن استفاده می‌شود
(روی Windows از shimهای `.cmd` اجتناب می‌شود چون با `shell=False` ناپایدارند).

## نصب backend

```bash
uv sync --extra dev
```

## CLI

```bash
# فاز ۲+۳+۴ (پیش‌فرض)
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md

# فقط تولید سورس (بدون Node)
uv run aifb generate demo-fa --mock-model

# تأیید روی پروژهٔ موجود (فاز ۴)
uv run aifb verify demo-fa --mock-model

# ممیزی مرورگر فاز ۵ (نیازمند build موفق)
uv run aifb audit demo-fa

# نهایی‌سازی فاز ۵: audit در صورت stale + بازبینی کیفیت + تعمیر اختیاری + گزارش تحویل
uv run aifb finalize demo-fa --mock-model

uv run aifb status demo-fa
uv run aifb resume demo-fa --mock-model
```

پرچم‌ها: `--skip-verification`، `--no-repair`، `--max-repair-iterations` (۰–۲)، `--skip-generation`  
فاز ۵: `--headed`، `--keep-traces`، `--fake-playwright` (تست/دمو بدون Chromium)

## وابستگی‌های مرورگر (dev، محافظت‌شده)

قالب ۵.۰.۰ این پین‌های دقیق را در `package.json` تولید‌شده اضافه می‌کند:

- `@playwright/test@1.61.1`
- `@axe-core/playwright@4.12.1`

نصب Chromium فقط از طریق allowlist:

```text
pnpm exec playwright install chromium
```

(معادل enum `PLAYWRIGHT_INSTALL_CHROMIUM` در `SafeCommandRunner` — بدون آرگومان دلخواه.)

اگر `cdn.playwright.dev` در منطقهٔ شما مسدود باشد، قبل از audit/install این متغیر را تنظیم کنید
(اجازهٔ عبور دارد و در صورت ۴۰۳ به‌صورت خودکار روی این آینه یک‌بار retry می‌شود):

```bash
# PowerShell
$env:PLAYWRIGHT_DOWNLOAD_HOST = "https://cdn.npmmirror.com/binaries/playwright"
```

## تست

```bash
uv run pytest -q
uv run ruff check .
# build واقعی Next.js + production dependency audit (جدا از تست‌های سریع)
uv run pytest -m frontend_integration -vv
# ممیزی واقعی Chromium + پیش‌نمایش production (کند؛ نیازمند شبکه برای دانلود مرورگر)
uv run pytest -m browser_integration -vv
```

## وابستگی امن تولید‌شده

- `next@15.2.4` رد شد (محدوده advisory از جمله GHSA-26hh-7cqf-hhc6 / CVE-2026-45109: `>=15.2.0 <15.5.18`).
- حداقل پذیرفته‌شده روی خط ۱۵: **`next@15.5.18`** به‌همراه `eslint-config-next@15.5.18`.
- `react` / `react-dom` روی `19.0.0` (peerهای رسمی next@15.5.18).
- ارتقا فقط از scaffolder قطعی؛ verification هرگز به‌صورت خودکار نسخه را عوض نمی‌کند.

## فازها

| فاز | محتوا |
|-----|--------|
| ۱–۲ | قراردادها، workspace، orchestration، مشخصات mock |
| ۳ | تولید hybrid Next.js فارسی RTL |
| ۴ / ۴.۱ | install، audit، lint، typecheck، build، بازبینی سورس، امنیت وابستگی |
| **۵** | **پیش‌نمایش production، Playwright/axe، Skills a11y/SEO، کیفیت نهایی، گزارش تحویل** |

جزئیات: [docs/architecture.md](docs/architecture.md)
