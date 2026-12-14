# Submission: Team Hotpot

Form: https://forms.gle/TWQzDJJZhM32Wtwo8 (closes 3:30 PM; the latest submission counts)

## Form answers (copy and paste)

**Team name:** Hotpot

**Team members:** Karrie Cheng, Sarang Patel, Tanya Sokhina, Ray Hernandez

**LinkedIn:**
- https://www.linkedin.com/in/karrie-c-8a059b1a/
- https://www.linkedin.com/in/sarangpatel1/
- https://www.linkedin.com/in/tanya-sokhina-86b702229/
- https://www.linkedin.com/in/ray-hernandez-2013a092/

**Problem:** Partner ordering (Problem 3: AI-assisted order review)

**Project link:** https://github.com/rfh0393/Claude-impact-lab-hotpot (must be public)

**What it does:**
Partners type anything they can't find in Primarius into a comment box, and most of those requests never become order lines: in the sample, only 35 of 112 item requests did, all milk. Our Claude plugin reads the day's order export, splits 237 comments into 269 requests, and sorts them into four tiers: clear requests it adds directly (87), requests that need one staff answer (96), changes to existing lines (48), and notes and questions to route (38). The facilitator reviews everything in one Claude conversation, answering in plain language ("give SO900399 6 cases of turkey"). Claude reads the comments, including Spanish and shorthand, matches them to the available-food list, converts units, checks stock, limits and cost, and turns the facilitator's instructions into changes. A connector enforces the rules in code: no invented items, no guessed quantities, nothing syncs without sign-off. The session ends with receipts per order, a to-do list, a Primarius sync file and plain-language pick slips for warehouse volunteers.

**Who it's for:** The food bank's order facilitator, who reviews partner orders before the warehouse processes them 48 hours out. Today they read and hand-key every comment; with this, the clear ones are done and each of the rest is one decision. Partner pantries get what they actually asked for.

**What's real and what's faked:**
Real: the triage of all 269 sample requests, unit conversion, stock and limit checks, impact ranking, the review-orders skill, an MCP connector with every review tool, approval rules enforced in code, removal of phone numbers and emails before Claude sees data, 52 unit tests and 45 evals passing on the full sample. Faked: SharePoint is a local folder; Primarius is not connected (the export is the sample CSVs and sync back writes an import file that nothing loads); the "changed since export" check uses a hand-edited copy of the export; item matching is keyword rules tuned to the two-week sample; business decisions like paid eggs are our guesses until staff confirm them.

**Live link:** none

**Demo video:** [hotpot-order-review-demo.mp4 on Google Drive](https://drive.google.com/file/d/1HF1L1txfBN2OlcF3wD43yQiYpF63C0y7/view?usp=sharing) (finalized version, also in this repo as [`docs/demo-v3.mp4`](demo-v3.mp4))

**OK to share publicly:** (team decides)

## Checklist

- [ ] Repo is public and opens in a private browser window
- [ ] README.md on `main` is the filled-in template
- [ ] Video is under 2 minutes and opens for anyone
- [ ] No keys, no real personal data (checked: none in any commit)
