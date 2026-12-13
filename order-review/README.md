# order-review plugin

The Claude plugin from [`docs/workflow-spec.md`](../docs/workflow-spec.md): two
skills, `review-orders` (the review playbook) and `stack-pallets` (how each
synced order prints as a pick list), plus a SharePoint connector. The
facilitator runs `/order-review:review-orders` (or asks Claude to "review
today's orders") and the whole review happens in the conversation.

```text
order-review/
├── .claude-plugin/plugin.json
├── .mcp.json                      SharePoint connector, by URL
├── SETUP-M365.md                  setup for program staff with the Microsoft 365 connector
├── skills/review-orders/
│   ├── SKILL.md                   playbook: three phases, hard rules
│   └── references/                rules.md, items.md, formats.md
├── skills/stack-pallets/
│   ├── SKILL.md                   pick list walk order and pallet stacking
│   └── references/                layers.md: every item's zone and layer
└── connector/                     prototype of the connector (not shipped in the plugin zip)
    ├── order_review/
    │   ├── triage.py              keyword triage, R1 to R8 and R11
    │   ├── redact.py              voids phone numbers and emails (SharePoint-level step)
    │   ├── export.py              reads the export, always through redact.py
    │   ├── workingfile.py         working file, approval rules, sync check (R4 to R12)
    │   ├── outputs.py             receipts, to-do list, change log, pick lists
    │   ├── tools.py               one function per tool (what the evals import)
    │   └── mcp_server.py          MCP server, stdio or HTTP
    └── tests/                     52 unit tests and a small fixture export
```

## Approval rules, enforced in code

The skill tells Claude the rules, and the connector refuses calls that break them,
so a misread prompt cannot get past them:

| Rule | Enforced by |
| --- | --- |
| Nothing changes an order without staff (R9) | Tier 1 lines are applied with status `auto` and block sign-off until the facilitator acknowledges them in one batch (`acknowledge_auto`). Every other change is `proposed` and leaves the order untouched until `approve_change`. |
| Sign-off just before sync | `request_signoff` returns a summary and a token for that exact state; `approve_working_file` needs the token and the facilitator's name. Any later edit clears the approval. |
| Only approved files sync (R12) | `sync_check`, `build_sync_file`, receipts and pick lists raise `ApprovalError` without a current approval. Orders changed in Primarius since the export, or already picked, are held. Stock is rechecked against the fresh export. |
| No invented items, no guessed quantities (R5, R6) | `propose_change` raises `RuleViolation` for items off the available-food list and for missing, zero or fractional cases. |
| Check before changing (R4) | `remove` and `set_cases` need the line on the order. |
| Inventory gates (R8) | Stock is a hard gate. Agency limit and partner cost can be proposed but need an `override_reason` to apply. |
| Source on every change (R10) | Empty `source_text` is refused. |
| No partner contact details | `redact.py` voids them at the SharePoint level, before any model sees the data: contact columns are dropped, phone numbers and emails in any text become `[phone removed]` / `[email removed]`, and a row whose text changed gets `contact_redacted: yes`. The export step can run it (`python3 -m order_review.redact <raw> <clean>`), and `read_export` always runs it again. In the Microsoft 365 setup the export step must run first, because that connector hands file text to the model; `read_export` refuses files without a matching redaction manifest. |
| Claude never writes Primarius | There is no Primarius write path. `build_sync_file` writes an import file to the working folder for staff to load. |

## Tools

| Tool | What it does |
| --- | --- |
| `read_export` | Read the export (a folder, or the files and manifest read through Microsoft 365), triage every comment, start the working file |
| `list_requests`, `show_order` | Look at requests and orders |
| `apply_tier1` | Apply Tier 1 as `auto` lines |
| `acknowledge_auto` | Batch acknowledgement (all, a list, or all except) |
| `propose_change` | add, remove or set_cases, with source and source text |
| `approve_change`, `reject_change`, `defer_change` | Facilitator decisions on a change |
| `close_request` | Close a request with no change: rejected, deferred, closed (no-op), routed |
| `request_signoff`, `approve_working_file` | Two-step sign-off |
| `sync_check`, `build_sync_file` | R12 check against a fresh export, then the import file |
| `write_receipts`, `write_todo`, `change_log`, `pick_lists` | Session outputs (markdown or CSV, plus `receipts.json`, `todo.json`, `pick_lists.json` for the printed UI) |
| `receipt_data`, `pick_list_data` | The same receipts and pick lists as structured data; the contract is in `../ui-contract/` |

In Python, `from order_review import tools` gives the same functions with the
working file as the first argument (see `tools.py`).

## Run it locally

```bash
# tests (standard library only)
python3 -m unittest discover -s order-review/connector/tests
ORDER_REVIEW_DATA=path/to/impact-labs-december-2026/data \
  python3 -m unittest discover -s order-review/connector/tests   # also checks the full sample

# the connector, with a local folder standing in for the SharePoint site
mkdir -p site && cp -r path/to/impact-labs-december-2026/data site/export
cd order-review/connector
python3 -m order_review.mcp_server --root ../../site --http 8765     # http://127.0.0.1:8765/mcp
```

Milk is the one item picked in single units: `order_review/units.py` keeps the
partner's gallons exactly (6 gallons is 1.5 cases, never rounded up), and
receipts and pick lists carry `units` and `unit` so they print in gallons.
Pick list zones and layers come from `skills/stack-pallets/references/layers.md`;
the volunteer pick slip that prints them is `../ui-contract/pick_slip.py`.

`.mcp.json` points the plugin at `${ORDER_REVIEW_CONNECTOR_URL}`, defaulting to
`http://127.0.0.1:8765/mcp`. Then load the plugin in Claude Code with
`claude --plugin-dir order-review` and run `/order-review:review-orders`.

## Microsoft 365 setup (MCFB pilot)

[`SETUP-M365.md`](SETUP-M365.md) is the initial setup for program staff:
Claude reads the clean export through Claude's Microsoft 365 connector, and
this connector keeps the working file and writes outputs to a OneDrive-synced
copy of the SharePoint `Working` folder. It covers admin enablement, Entra
consent, the SharePoint layout, the export and redaction step, staff sign-in
and a boundary test.

The Microsoft 365 connector returns file text straight to the model, so it
cannot redact. Redaction therefore runs in the export step, raw exports sit
where facilitators (and so Claude) cannot open them, and `read_export` with
`files` refuses any file that does not match the `manifest.json` the
redaction step wrote.

For chat or Cowork, this connector runs as a remote MCP server instead, and
`ORDER_REVIEW_CONNECTOR_URL` points at it. That choice is an open decision in
the spec.
