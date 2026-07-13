---
name: accessibility
description: Persian RTL accessibility checklist for generated Next.js UIs (focus, semantics, contrast, keyboard).
version: "1.0.0"
tags:
  - a11y
  - rtl
  - wcag
---

# Accessibility Skill

Use this skill when reviewing or generating UI for Persian RTL applications.

## Requirements

- Semantic HTML landmarks (`header`, `nav`, `main`, `footer`)
- One `h1` per page; logical heading order
- Visible focus rings on interactive elements
- Keyboard navigation for menus and dialogs
- Sufficient color contrast in light and dark themes
- `lang="fa"` and `dir="rtl"` on the document
- Decorative icons marked `aria-hidden="true"`
- Directional icons mirrored or swapped for RTL when meaning depends on direction
- Form controls have associated labels
- Loading, empty, and error states announced appropriately

## Output

When applied, produce concrete findings with file paths and suggested fixes.
Do not rewrite the entire app; prefer targeted remediation notes.
