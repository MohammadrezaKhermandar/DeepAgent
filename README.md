# AI Frontend Builder

عامل عمیق (Deep Agent) فارسی‌محور برای ساخت فرانت‌اند Next.js از روی شرح محصول به‌زبان طبیعی.

> **وضعیت فعلی: فاز ۲ کامل شده است.** هماهنگی واقعی با `create_deep_agent`، هفت ساب‌ایجنت تخصصی، حافظه پروژه، checkpointهای SQLite، resume با thread پایدار، و تست E2E با مدل اسکریپتی (بدون OpenAI) آماده است. تولید Next.js در فاز ۳ است.

## هدف پروژه

سیستم مثل یک تیم محصول/طراحی/توسعه فرانت‌اند عمل می‌کند: تحلیل درخواست، تولید مشخصات، سیستم طراحی، سپس در فازهای بعد تولید اپلیکیشن چندصفحه‌ای RTL، اعتبارسنجی، بازبینی و تعمیر.

## معماری Deep Agent (خلاصه)

- **Coordinator** با `deepagents.create_deep_agent` ساخته می‌شود.
- هفت ساب‌ایجنت: `product-analysis`, `design-system`, `color-branding`, `ui-components`, `animation`, `frontend-developer`, `code-review`.
- تفویض از طریق ابزار رسمی `task` (با `subagent_type`) انجام می‌شود.
- ابزارهای فایل/شل پیش‌فرض Deep Agents با `HarnessProfile.excluded_tools` مخفی می‌شوند؛ فقط ابزارهای محدود به `WorkspaceManager` در اختیار عامل‌هاست.
- `FakeAgentRunner` فقط به‌عنوان fixture سبک فاز ۱ نگه داشته شده؛ اثبات orchestration واقعی مدل اسکریپتی روی گراف کامپایل‌شده است.

جزئیات: [docs/architecture.md](docs/architecture.md) و [AGENTS.md](AGENTS.md).

## پیش‌نیازها

- Python 3.12+ (کمتر از 3.14)
- [uv](https://github.com/astral-sh/uv)
- برای اجرای واقعی: `OPENAI_API_KEY` و `OPENAI_MODEL`

## نصب

```bash
uv sync --extra dev
```

## متغیرهای محیطی

```bash
copy .env.example .env
```

| متغیر | توضیح |
|--------|--------|
| `OPENAI_API_KEY` | کلید API (هرگز commit نشود؛ فقط در runtime) |
| `OPENAI_MODEL` | شناسه مدل؛ پیش‌فرض مستند: `gpt-4.1` |
| `WORKSPACE_ROOT` | ریشه workspace (پیش‌فرض: `workspace`) |
| `AIFB_SKILLS_DIR` | مسیر اختیاری skills |

## دستورات CLI

```bash
uv run aifb --help
uv run aifb skills list
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md
uv run aifb status demo-fa
uv run aifb resume demo-fa --mock-model
```

### Mock (بدون API)

```bash
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md
```

گراف واقعی Deep Agent با `ScriptedChatModel` اجرا می‌شود؛ مشخصات معتبر، plan، memory، context summary و `memory/checkpoints.sqlite3` نوشته می‌شوند.

### اجرای واقعی

بدون `--mock-model` به `OPENAI_API_KEY` و `OPENAI_MODEL`/`--model` نیاز است. تست‌های خودکار این مسیر را صدا نمی‌زنند.

### Resume و Status

```bash
uv run aifb status <project-id>
uv run aifb resume <project-id> --mock-model
```

- `status` هیچ فراخوانی مدلی انجام نمی‌دهد.
- `resume` همان `thread_id` را از ProjectMemory بازمی‌خواند، checkpoint SQLite را استفاده می‌کند، و مراحل معتبر کامل‌شده را رد می‌کند.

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
  memory/checkpoints.sqlite3
  reports/frontend-readiness.json   # فاز ۲
  reports/review-report.json        # فاز ۲ (بازبینی مشخصات)
  generated-app/                    # فاز ۳
  logs/events.jsonl
```

## فازهای باقی‌مانده

| فاز | محتوا |
|-----|--------|
| ۳ | تولید Next.js RTL چند صفحه‌ای |
| ۴ | CommandRunner امن، lint/typecheck/build، بازبینی کد و تعمیر |
| ۵ | بازبینی بصری، یکپارچه‌سازی skills، دمو نهایی |

## مستندات

- [docs/architecture.md](docs/architecture.md)
- [docs/agent-contracts.md](docs/agent-contracts.md)
- [docs/security.md](docs/security.md)
- [docs/demo-script.md](docs/demo-script.md)
