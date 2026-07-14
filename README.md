# AI Frontend Builder

عامل عمیق فارسی‌محور برای ساخت فرانت‌اند Next.js از روی شرح محصول.

> **وضعیت فعلی: فاز ۴.۱ (امنیت وابستگی‌ها) کامل شده است (مشروط به در دسترس بودن pnpm).** مشخصات و تولید سورس در فاز ۲/۳ انجام می‌شود؛ سپس نصب وابسته، **امنیت وابستگی (سیاست نسخه + `pnpm audit`)**, lint، typecheck، production build، بازبینی سورس و تعمیر محدود (حداکثر ۲ دور) اجرا می‌شود.

## معماری (خلاصه)

- Coordinator با `create_deep_agent` + تفویض `task`
- **فاز ۳:** scaffolder قطعی + `frontend-developer` برای صفحات محصول
- **فاز ۴ / ۴.۱:** `SafeCommandRunner` (allowlist شامل audit) → BuildReport + DependencySecurityReport → `code-review` → تعمیر agent-owned → گزارش نهایی
- Baseline محافظت‌شده: **next@15.5.18** (نه `latest`، نه Next 16)، قالب `TEMPLATE_VERSION=4.1.0`
- Mock با `ScriptedChatModel` روی گراف واقعی — بدون OpenAI

## پیش‌نیازها

- Python 3.12+
- Node.js 20+ و **pnpm** (npm/yarn پذیرفته نیست)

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

# تأیید روی پروژهٔ موجود
uv run aifb verify demo-fa --mock-model

uv run aifb status demo-fa
uv run aifb resume demo-fa --mock-model
```

پرچم‌ها: `--skip-verification`، `--no-repair`، `--max-repair-iterations` (۰–۲)، `--skip-generation`

## تست

```bash
uv run pytest -q
uv run ruff check .
# build واقعی Next.js + production dependency audit (جدا از تست‌های سریع)
uv run pytest -m frontend_integration -vv
```

## وابستگی امن تولید‌شده

- `next@15.2.4` رد شد (محدوده advisory از جمله GHSA-26hh-7cqf-hhc6 / CVE-2026-45109: `>=15.2.0 <15.5.18`).
- حداقل پذیرفته‌شده روی خط ۱۵: **`next@15.5.18`** به‌همراه `eslint-config-next@15.5.18`.
- `react` / `react-dom` روی `19.0.0` (peerهای رسمی next@15.5.18).
- ارتقا فقط از scaffolder قطعی؛ verification هرگز به‌صورت خودکار نسخه را عوض نمی‌کند.

## فازهای بعدی

| فاز | محتوا |
|-----|--------|
| ۵ | بازبینی بصری، Playwright، Lighthouse (پیاده‌سازی نشده) |

جزئیات: [docs/architecture.md](docs/architecture.md)
