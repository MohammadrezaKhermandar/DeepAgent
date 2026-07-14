# AI Frontend Builder

عامل عمیق فارسی‌محور برای ساخت فرانت‌اند Next.js از روی شرح محصول.

> **وضعیت فعلی: فاز ۳ کامل شده است.** مشخصات فاز ۲ مصرف می‌شوند و یک اپ Next.js چندصفحه‌ای فارسی/RTL زیر `generated-app/` تولید می‌شود. نصب/build در فاز ۴ است و ادعا نمی‌شود که اپ الان compile می‌شود.

## معماری (خلاصه)

- Coordinator با `create_deep_agent` + تفویض `task`
- **هیبرید فاز ۳:** scaffolder قطعی برای فایل‌های محافظت‌شده + `frontend-developer` برای صفحات/کامپوننت‌های محصول
- اعتبارسنجی استاتیک بدون Node/pnpm
- Mock با `ScriptedChatModel` روی گراف واقعی — بدون OpenAI

## نصب backend

```bash
uv sync --extra dev
```

## CLI

```bash
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md
uv run aifb generate demo-fa --mock-model
uv run aifb status demo-fa
uv run aifb resume demo-fa --mock-model
```

- `build`: فاز ۲ + تولید فاز ۳ (با `--skip-generation` فقط مشخصات)
- `generate`: فقط از روی specs معتبر، بدون تحلیل دوباره
- `--regenerate`: بازتولید فایل‌های متعلق به agent (scaffold محافظت‌شده می‌ماند)
- هیچ‌کدام `pnpm install` یا build اجرا نمی‌کنند

## ساختار generated-app

```
generated-app/
  package.json, tsconfig.json, next.config.ts, ...
  src/app/layout.tsx, globals.css, page.tsx, about/...
  src/components/{app-shell,sections,shared,ui}/
  src/lib/{utils,navigation,fixtures}.ts
```

## تست

```bash
uv run pytest -q
uv run ruff check .
```

## فازهای بعدی

| فاز | محتوا |
|-----|--------|
| ۴ | pnpm install، lint/typecheck/build، بازبینی کد و تعمیر |
| ۵ | بازبینی بصری و skills |

جزئیات: [docs/architecture.md](docs/architecture.md)
