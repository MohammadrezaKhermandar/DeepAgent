# AI Frontend Builder

عامل عمیق (Deep Agent) فارسی‌محور برای ساخت فرانت‌اند Next.js از روی شرح محصول به‌زبان طبیعی.

> **وضعیت فعلی: فاز ۱ کامل شده است.** داربست پروژه، قراردادهای Pydantic، Workspace امن، Skills، CLI و MockModel آماده است. هماهنگی واقعی Deep Agents در فاز ۲ پیاده‌سازی می‌شود.

## هدف پروژه

سیستم مثل یک تیم محصول/طراحی/توسعه فرانت‌اند عمل می‌کند: تحلیل درخواست، تولید مشخصات، سیستم طراحی، تولید اپلیکیشن چندصفحه‌ای RTL، اعتبارسنجی، بازبینی و تعمیر.

## معماری Deep Agent (خلاصه)

- **Coordinator** هماهنگ‌کننده اصلی است.
- هفت ساب‌ایجنت تخصصی: `product-analysis`, `design-system`, `color-branding`, `ui-components`, `animation`, `frontend-developer`, `code-review`.
- در فاز ۱ فقط **رجیستری متادیتا** و **FakeAgentRunner** وجود دارد؛ فراخوانی `create_deep_agent` در فاز ۲ اضافه می‌شود.
- مهارت‌ها از `skills/*/SKILL.md` کشف می‌شوند و در منطق Coordinator هاردکد نیستند.

جزئیات بیشتر: [docs/architecture.md](docs/architecture.md) و [AGENTS.md](AGENTS.md).

## پیش‌نیازها

- Python 3.12+ (کمتر از 3.14)
- [uv](https://github.com/astral-sh/uv)
- برای اجرای واقعی بعدی: کلید OpenAI (فاز ۲+)

## نصب

```bash
uv sync --extra dev
```

این دستور وابستگی‌ها را نصب و `uv.lock` را اعمال می‌کند.

## متغیرهای محیطی

فایل `.env.example` را کپی کنید:

```bash
copy .env.example .env
```

| متغیر | توضیح |
|--------|--------|
| `OPENAI_API_KEY` | کلید API (هرگز commit نشود) |
| `OPENAI_MODEL` | شناسه مدل؛ پیش‌فرض مستند: `gpt-4.1` |
| `WORKSPACE_ROOT` | ریشه workspace (پیش‌فرض: `workspace`) |
| `AIFB_SKILLS_DIR` | مسیر اختیاری skills |

مدل در سورس هاردکد نمی‌شود؛ فقط از `OPENAI_MODEL` یا `--model` خوانده می‌شود.

## دستورات CLI (فاز ۱)

```bash
uv run aifb --help
uv run aifb skills list
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md
uv run aifb status demo-fa
uv run aifb resume demo-fa
```

### اجرای Mock (بدون API)

```bash
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md
```

خروجی زیر `workspace/demo-fa/` شامل `plan/plan.json`، مشخصات، و `memory/project-memory.json` است.

### اجرای واقعی

در فاز ۱ هماهنگی واقعی هنوز فعال نیست. بدون `--mock-model` CLI مدل را از محیط می‌خواند و یادآوری می‌کند که فاز ۲ لازم است.

### Resume و Status

```bash
uv run aifb status <project-id>
uv run aifb resume <project-id>
```

در فاز ۱ این دستورها وضعیت و Todo را نشان می‌دهند؛ resume کامل LangGraph در فاز ۲ است.

## تست و کیفیت

```bash
uv run pytest
uv run ruff check .
```

## ساختار خروجی پروژه

```
workspace/<project-id>/
  input/brief.md
  plan/plan.json
  specs/*.json
  memory/project-memory.json
  memory/context-summary.md
  generated-app/          # فاز ۳
  reports/                # فاز ۴
  logs/events.jsonl
```

## فازهای باقی‌مانده

| فاز | محتوا |
|-----|--------|
| ۲ | Coordinator واقعی Deep Agents، ساب‌ایجنت‌ها، حافظه، checkpoint |
| ۳ | تولید Next.js RTL چندصفحه‌ای |
| ۴ | CommandRunner امن، lint/typecheck/build، بازبینی و تعمیر |
| ۵ | بازبینی بصری، یکپارچه‌سازی skills، دمو نهایی |

## مستندات

- [docs/architecture.md](docs/architecture.md)
- [docs/agent-contracts.md](docs/agent-contracts.md)
- [docs/security.md](docs/security.md)
- [docs/demo-script.md](docs/demo-script.md)
