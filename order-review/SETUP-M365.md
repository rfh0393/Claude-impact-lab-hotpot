# Set up order-review with the Microsoft 365 connector

For MCFB program staff (the facilitators) and the admins who set them up. This
is the initial setup for a pilot: Claude reads the day's Primarius export from
SharePoint through Claude's [Microsoft 365 connector](https://support.claude.com/en/articles/12542951-set-up-the-microsoft-365-connector),
and the `order-review` plugin's own connector keeps the working file, enforces
the approval rules and writes the outputs.

## Read this first: where redaction happens

The Microsoft 365 connector cannot redact. When Claude opens a file with it, the
file's text comes straight back to the model, and there is no place to run our
redaction in between. It also acts as the signed-in user (delegated
permissions) and its search covers every SharePoint site that user can open;
it cannot be limited to one site.

So the rule "phone numbers and emails are voided before any model touches the
data" holds only if **no facilitator account can open a raw export**. The setup
below does that:

1. The raw Primarius export lands in a **restricted** location that only the
   export job (and IT) can open. Facilitators have no access to it, so neither
   does Claude.
2. The export job runs the redaction step (`python3 -m order_review.redact`)
   and writes the clean files to the **Order Review** site, with a
   `manifest.json` that says the folder was redacted and holds a hash of each
   file.
3. Claude opens `manifest.json` first and reads the CSVs only if it says
   `"redacted": true`. The plugin's connector then refuses any file whose hash
   does not match the manifest, so a raw file copied into the clean folder by
   mistake, or a truncated read, is caught and never reaches the working file.
4. The plugin's connector runs the redaction again on load and reports
   `contacts_voided_on_load`. On a clean folder that is always zero.

What this does not cover: if someone gives a facilitator access to the raw
location, or a raw file is saved anywhere a facilitator can open, Claude can
read it. The SharePoint permissions are the safeguard, so step 4 below is not
optional, and the check in step 8 tests it.

If the food bank cannot keep raw exports away from facilitator accounts, use
the folder setup instead: the plugin's connector reads the export itself from a
synced folder and redacts it before any tool returns data (see the
[plugin README](README.md#run-it-locally)). Microsoft 365 is then used only
for finding and sharing files.

## How it fits together

```text
Primarius
   │  export (scheduled job, or a staff member)
   ▼
Order Review Restricted  (SharePoint site: export job + IT only)
   raw/2026-12-12/  p3_orders.csv  p3_order_lines.csv  p3_available_food_list.csv
   │  python3 -m order_review.redact   (phone numbers and emails voided, manifest written)
   ▼
Order Review  (SharePoint site: facilitators)
   Exports/2026-12-12/  three clean CSVs, manifest.json, redaction_report.json
   │  Claude reads them with the Microsoft 365 connector (read only)
   ▼
order-review connector (plugin)   checks the manifest, triages, enforces sign-off
   │  writes to the facilitator's OneDrive-synced copy of the Working folder
   ▼
Order Review / Working/   working file, change log, receipts, to-do list,
                          primarius_import.csv, pick lists
   │  staff load the import file
   ▼
Primarius
```

Claude never writes to SharePoint with the Microsoft 365 connector. The only
thing that writes the working file and outputs is the plugin's connector, so
the approval rules in code cannot be bypassed by a direct file edit.

## Who does what

| Role | Steps |
| --- | --- |
| Claude organization Owner (Team or Enterprise plan) | 1, 3 |
| Microsoft Entra Global Administrator | 2 |
| SharePoint admin | 4 |
| IT, or whoever owns the Primarius export | 5 |
| Each facilitator (program staff) | 6, 7 |
| IT plus one facilitator | 8 |

## 1. Turn on the connector for the organization

Claude Team or Enterprise only (Free, Pro and Max users skip this).

1. In Claude, go to **Organization settings > Connectors**.
2. Click **+ Add**, then **All available**, find **Microsoft 365**, and click
   **Add to your team**.

## 2. Grant tenant consent and limit it to facilitators

Facilitators need a work account in MCFB's Microsoft Entra tenant with a
Microsoft 365 license.

1. **Consent, once for the tenant.** Either the Global Administrator connects
   the connector in Claude (**Customize > Connectors > Microsoft 365 >
   Connect**, work or school account) and ticks the box to grant access for the
   whole organization, or, without a Claude account, grants consent manually in
   Entra for the two apps the support article names: "M365 MCP Client for
   Claude" and "M365 MCP Server for Claude".
2. **Limit who can use it.** Create a security group, for example
   `Order Review Facilitators`. In **Entra > Enterprise applications**, open
   each of the two apps, set **Assignment required?** to **Yes**, and add the
   group under **Users and groups**. Do this on both apps.
3. Optional: under the "M365 MCP Server for Claude" app's **Permissions**, you
   can revoke scopes the pilot does not need (mail, calendar, Teams). The
   article warns that scopes overlap and that re-consenting later restores all
   of them, including write scopes, so treat this as tidying, not a safeguard.

## 3. Keep the connector read only for this workflow

Read access is the default; write tools are only available after an Entra
admin re-consents to the updated permissions and the Owner turns them on.

- For the pilot, leave the file write tools **Blocked** for facilitators (on
  Enterprise, scope them with a custom role if other teams need them). The
  plugin does not need them: its own connector writes the outputs.
- If MCFB turns write tools on for other work, set the file tools to **Always
  ask**, not Always allow. The skill tells Claude not to use them on the Order
  Review site, but only the setting enforces it.

## 4. Create the two SharePoint locations

| Location | Who can open it | Holds |
| --- | --- | --- |
| **Order Review Restricted** (its own site, or a library with unique permissions on a site facilitators cannot open) | The export job's service account and IT. **Not** facilitators, and not "Everyone" or "Everyone except external users". | `raw/<date>/`: the export straight from Primarius |
| **Order Review** site, `Exports` library | Facilitators: read. Export service account: write. | `Exports/<date>/`: clean CSVs, `manifest.json`, `redaction_report.json` |
| **Order Review** site, `Working` library | Facilitators: edit. | One folder per review day, written by the plugin |

Checks for the SharePoint admin:

- Break permission inheritance on the restricted location and remove every
  broad group. Search runs as the user, so anything a facilitator can open,
  Claude can find.
- Do not put a sensitivity label with encryption on the Exports library. The
  article notes that labels and password protection can block the connector
  from reading files.
- If MCFB uses Conditional Access, the connector's requests come from
  Anthropic's IP ranges; see the support article's troubleshooting section if
  reads are blocked.

## 5. Set up the export and redaction step

The redaction step is plain Python 3 (standard library only) from this repo:

```bash
python3 -m order_review.redact <raw_export_folder> <clean_export_folder>
```

Run it from `order-review/connector`. It writes the three cleaned CSVs,
`redaction_report.json` (counts only) and `manifest.json`.

- **Scheduled job (recommended).** On a machine or service IT controls, with
  the export service account: pull the export from Primarius into the
  restricted location (or a local temp folder), run the step, and upload the
  clean folder to `Order Review/Exports/<YYYY-MM-DD>/`. Delete the local raw
  copy afterwards.
- **By hand, until the job exists.** A staff member exports from Primarius to
  a local folder that is **not** synced to OneDrive and **not** shared with
  Claude, runs the command, and uploads only the clean folder. Never connect
  the raw folder to Claude (Cowork folder access or Claude Code).

Always upload the whole clean folder together; a CSV without its manifest, or
a CSV edited after the step ran, is refused by the connector.

## 6. Connect each facilitator

Each facilitator, once:

1. In Claude, go to **Customize > Connectors**, find **Microsoft 365**, click
   **Connect**, choose **Work or school account** and sign in with their MCFB
   account. With tenant consent done in step 2, there is no consent prompt.
2. In OneDrive or SharePoint, open the **Order Review** site's `Working`
   library and click **Sync** (or **Add shortcut to My files**), so it appears
   on their computer, for example
   `~/Library/CloudStorage/OneDrive-MCFB/Order Review - Working`.
3. Install the plugin and start its connector with the synced folder as its
   root (see the [plugin README](README.md#run-it-locally)):

   ```bash
   cd order-review/connector
   python3 -m order_review.mcp_server --root "<synced Working folder>" --http 8765
   ```

   Then load the plugin (`claude --plugin-dir order-review` in Claude Code).
   Where facilitators run Claude (chat, Cowork or Claude Code) is still an
   open decision in the spec; for chat or Cowork the plugin's connector has to
   be hosted at an `https://` URL instead, set in `ORDER_REVIEW_CONNECTOR_URL`.
4. Check both connectors are there: in Claude Code, `/mcp` lists the
   plugin's `sharepoint` server and Microsoft 365.

## 7. Run a review

Ask Claude to "review today's orders" or run `/order-review:review-orders`.
Claude will:

1. Open `Order Review/Exports/<today>/manifest.json` through Microsoft 365 and
   stop if it is missing or does not say `"redacted": true`.
2. Read the three CSVs in full and hand them, unchanged, to the plugin's
   `read_export`. If search cannot find the folder (the connector's search
   skips some file types), paste the folder's SharePoint link.
3. Carry on with the three phases in the skill. Outputs appear in the synced
   `Working` folder, and so in SharePoint.

A two-week export is about 190 KB of CSV. A single day's export is small
enough to pass through the conversation; for larger ones, use the folder setup.

## 8. Before the first live session: test the boundary

With IT, before any real data:

1. Put a test file in the restricted location containing a made-up phone
   number and email, for example `Test partner, call 713-555-0100,
   test@example.org`.
2. As a facilitator, ask Claude to search SharePoint for "713-555-0100" and
   for the test file's name. **Claude must find nothing.** If it finds the
   file, fix the permissions in step 4 before going further.
3. Run the redaction step on the test export, upload it to `Exports`, and run
   a dry review. `read_export` should report `contacts_voided_on_load` of zero
   and the comment should show `[phone removed]`.
4. Copy a raw CSV into the clean folder by mistake on purpose: `read_export`
   must refuse it ("does not match manifest.json").
5. Delete the test files.

## Open questions for MCFB

- Who owns the export job, and where does it run?
- Is the Order Review site new, or a library on an existing program site?
  (The restricted location must not inherit that site's permissions.)
- Do facilitators run Claude in chat, Cowork or Claude Code? That decides
  whether the plugin's connector runs on their computer or is hosted.
- Does MCFB already have Microsoft 365 write tools turned on for other teams?
