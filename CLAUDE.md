# CLAUDE.md

Guidance for Claude Code in this repo.

## Artifacts

Self-contained HTML artifacts live in `artifacts/`, one file each (for example `artifacts/pick-list-SO900143.html`). Rules:

- Single file, no external dependencies, works offline.
- Build with the `make-artifact` skill (`/make-artifact <description>`), which holds the design, accessibility, review and publish steps.
- Content must match the project spec in `docs/` (the order-review spec lives on `origin/main` and `origin/claude/vigilant-faraday-gb3rej`). Do not invent numbers the spec defines, and keep contact details out of anything meant for warehouse volunteers.
- Target WCAG 2.2 AA: semantic HTML, keyboard access, visible focus, 4.5:1 contrast, color never the only cue, reduced-motion support.

## Previewing

```bash
python3 tools/preview.py        # http://127.0.0.1:8000/ , optional port argument
```

Standard library only, localhost only. The index lists every `.html` file in `artifacts/`.

## Publishing

Publish only with the native Artifact tool, and only report success when it returns a link. If the tool is not in the session, say so, keep the file in `artifacts/`, and do not use another host.

The tool needs: a claude.ai login (`/login`), a Pro, Max, Ultra, Team or Enterprise plan, the Anthropic API as provider, Claude Code 2.1.281 or later, and an organization that allows artifacts (no CMEK, HIPAA or Zero Data Retention). Check with `claude auth status` and `/config`. See https://code.claude.com/docs/en/artifacts.md
