---
name: seo
description: On-page SEO guidance for Persian multi-page Next.js App Router sites (metadata, headings, sitemap readiness).
version: "1.0.0"
tags:
  - seo
  - metadata
  - persian
---

# SEO Skill

Use this skill when defining metadata and content structure for generated sites.

## Requirements

- Unique `<title>` and meta description per route (Persian-first copy)
- Open Graph basics (`title`, `description`, `locale=fa_IR`)
- Canonical route awareness for multi-page sites
- Meaningful heading hierarchy matching content sections
- Descriptive link text (avoid «اینجا کلیک کنید» alone)
- Image `alt` text in Persian when images convey meaning
- Avoid keyword stuffing; prefer clear product language
- Ensure robots-friendly static routes under App Router

## Output

Return a short SEO checklist result referencing routes and metadata files.
Do not invent analytics scripts or third-party trackers unless the brief requires them.
