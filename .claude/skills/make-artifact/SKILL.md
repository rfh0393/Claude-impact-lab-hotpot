---
name: make-artifact
description: Build a polished, accessible, self-contained HTML artifact from a natural-language request, save it in artifacts/, preview it locally, and publish it as a Claude Artifact when the Artifact tool is available.
argument-hint: "[describe the artifact]"
---

# Make an artifact

Request: $ARGUMENTS

If the request is empty or ambiguous in a way that changes the design (who uses it, what data it shows), ask one short question. Otherwise decide sensibly and go.

## 1. Ground it in the project
- Read `CLAUDE.md` and any spec the request refers to. Specs for this project live in `docs/` (on some branches); if the current branch has none, look at `origin/main` and say which source you used.
- Use the spec's real names, numbers and rules. Never invent data that the spec defines. Keep totals consistent and check the arithmetic.

## 2. Build
- One self-contained `.html` file in `artifacts/`, named `kebab-case.html` (or `name-ID.html` for a specific record). No external fonts, scripts or images.
- Visual: clear hierarchy, one cohesive palette, icons as inline SVG, realistic data.
- Every visible control works. Forms validate. No dead buttons.
- Accessibility (WCAG 2.2 AA): semantic HTML, real table headers and captions, labels and accessible names, visible focus, 44px touch targets, contrast of 4.5:1 for text, color never the only cue, `prefers-reduced-motion`, a skip link, `lang` on `<html>`.
- Responsive down to 360px. Add print styles if the artifact is meant to be printed.

## 3. Review before publishing
Check against the request and spec: completeness, arithmetic, accessibility list above, narrow-width layout. Fix problems first. State what you checked and what you could not (for example, "not opened in a browser").

## 4. Preview
Run `python3 tools/preview.py` (serves `artifacts/` at http://127.0.0.1:8000/). Stop it when done, by process id, only if you started it.

## 5. Publish
- Use the native Artifact tool only if it is in your tool list (ToolSearch "artifact"). Do not substitute another host, and do not use DesignSync, which is for design-system projects.
- If it is unavailable, say so plainly, keep the file in `artifacts/`, and give the user the fix path in `CLAUDE.md` ("Publishing"). Never say something is published unless the tool returned a link.
- On success, return the link.
