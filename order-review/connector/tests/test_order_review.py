"""Unit tests for the order-review connector. Standard library only.

    python3 -m unittest discover -s order-review/connector/tests

Set ORDER_REVIEW_DATA to the Impact Lab data/ folder to also run the checks
against the full two-week sample.
"""
import csv
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from order_review import tools  # noqa: E402
from order_review.errors import ApprovalError, OrderReviewError, RuleViolation  # noqa: E402
from order_review.mcp_server import Connector, handle  # noqa: E402
from order_review.redact import redact_export  # noqa: E402
from order_review.workingfile import WorkingFile  # noqa: E402

FIXTURE = HERE / "fixtures" / "export"


def fresh_wf():
    ex = tools.read_export(FIXTURE)
    return tools.open_working_file(ex)


def by_order(wf, order_no, tier=None):
    return [r for r in tools.list_requests(wf, tier=tier, order_no=order_no)]


def finish_review(wf):
    """Settle everything the way a facilitator would, then sign off."""
    tools.apply_tier1(wf)
    tools.acknowledge_auto(wf)
    eggs = by_order(wf, "SO2")[0]
    cid = tools.propose_change(wf, "SO2", "add", "D2020", 2, "prompt", "Give SO2 2 cases of eggs",
                               eggs["request_id"], override_reason="Partner agreed to pay")
    tools.approve_change(wf, cid, "facilitator said yes")
    sig = tools.request_signoff(wf)
    tools.approve_working_file(wf, sig["token"], "Dana")
    return wf


class TriageTest(unittest.TestCase):
    def test_tiers_and_conversion(self):
        reqs = tools.triage(tools.read_export(FIXTURE))
        got = {r["request_id"]: (r["tier"], r["item_code"], r["cases"]) for r in reqs}
        self.assertEqual(got["SO1-R1"], (1, "D2001", 2))   # 8 gal -> 2 cases (R7)
        self.assertEqual(got["SO1-R2"], (1, "M3000", 10))
        self.assertEqual(got["SO5-R1"], (1, "D2001", 1.5))   # Spanish, 6 gal = 1.5 cases, no rounding (R2, R7)
        self.assertEqual(got["SO2-R1"], (2, "D2020", None))  # no quantity (R6)
        self.assertEqual(got["SO4-R1"][0], 3)
        self.assertEqual(got["SO6-R1"][0], 4)

    def test_contact_details_never_loaded(self):
        ex = tools.read_export(FIXTURE)
        self.assertNotIn("contact_phone", ex.orders[0])
        so6 = ex.order("SO6")["comment_box"]
        self.assertNotIn("555", so6)
        self.assertNotIn("@", so6)

    def test_warehouse_added_lines_are_rebuilt_not_kept(self):
        wf = fresh_wf()
        self.assertEqual([l["item_code"] for l in wf.lines("SO1")], ["P1108", "V8005"])


class ApprovalTest(unittest.TestCase):
    def test_tier1_is_auto_and_blocks_signoff_until_acknowledged(self):
        wf = fresh_wf()
        ids = tools.apply_tier1(wf)
        self.assertEqual(len(ids), 2)  # SO5 is Picked: too late
        self.assertEqual({wf.change(i)["marker"] for i in ids}, {"auto"})
        self.assertEqual(wf.requests["SO5-R1"]["status"], "deferred")
        # auto lines are in the working file, marked auto
        self.assertIn("auto", [l["marker"] for l in wf.lines("SO1")])
        sig = tools.request_signoff(wf)
        self.assertFalse(sig["ready"])
        with self.assertRaises(ApprovalError):
            tools.approve_working_file(wf, sig["token"], "Dana")
        self.assertEqual(sorted(tools.acknowledge_auto(wf)), sorted(ids))
        sig = tools.request_signoff(wf)
        self.assertTrue(sig["ready"])
        tools.approve_working_file(wf, sig["token"], "Dana")
        self.assertTrue(wf.approved)

    def test_acknowledge_with_exclude_and_pull_out(self):
        wf = fresh_wf()
        ids = tools.apply_tier1(wf)
        done = tools.acknowledge_auto(wf, exclude=[ids[0]])
        self.assertEqual(done, ids[1:])
        tools.reject_change(wf, ids[0], "milk not needed")
        self.assertNotIn("D2001", [l["item_code"] for l in wf.lines("SO1")])

    def test_proposals_do_not_touch_the_order_until_approved(self):
        wf = fresh_wf()
        req = by_order(wf, "SO3")[0]
        rm = tools.propose_change(wf, "SO3", "remove", "G7002", source="comment",
                                  source_text=req["comment"], request_id=req["request_id"])
        add = tools.propose_change(wf, "SO3", "add", "G7011", 4, "comment", req["comment"],
                                   req["request_id"])
        self.assertEqual([l["item_code"] for l in wf.lines("SO3")], ["G7002"])
        tools.approve_change(wf, rm, "yes")
        tools.approve_change(wf, add, "yes")
        live = [l for l in wf.lines("SO3") if not l.get("removed")]
        self.assertEqual([(l["item_code"], l["cases"]) for l in live], [("G7011", 4)])
        self.assertEqual(wf.requests[req["request_id"]]["status"], "approved")

    def test_pending_proposal_blocks_signoff(self):
        wf = fresh_wf()
        tools.propose_change(wf, "SO2", "add", "B3001", 1, "prompt", "add a bread")
        with self.assertRaises(ApprovalError):
            tools.approve_working_file(wf, tools.request_signoff(wf)["token"], "Dana")

    def test_token_must_match_the_summary_shown(self):
        wf = fresh_wf()
        tools.apply_tier1(wf)
        tools.acknowledge_auto(wf)
        sig = tools.request_signoff(wf)
        cid = tools.propose_change(wf, "SO2", "add", "B3001", 1, "prompt", "add a bread")
        tools.approve_change(wf, cid, "yes")
        with self.assertRaises(ApprovalError):
            tools.approve_working_file(wf, sig["token"], "Dana")

    def test_confirmed_by_required(self):
        wf = fresh_wf()
        with self.assertRaises(ApprovalError):
            tools.approve_working_file(wf, tools.request_signoff(wf)["token"], " ")

    def test_any_edit_after_approval_clears_it(self):
        wf = finish_review(fresh_wf())
        self.assertTrue(wf.approved)
        tools.propose_change(wf, "SO8", "add", "B3001", 1, "call", "P-008 called: one more bread")
        self.assertFalse(wf.approved)
        with self.assertRaises(ApprovalError):
            tools.write_receipts(wf)
        with self.assertRaises(ApprovalError):
            tools.sync_check(wf, tools.read_export(FIXTURE))

    def test_open_requests_are_deferred_at_signoff(self):
        wf = finish_review(fresh_wf())
        self.assertEqual(wf.requests["SO7-R1"]["status"], "deferred")
        todo = {t["request_id"] for t in tools.write_todo(wf)}
        self.assertIn("SO7-R1", todo)
        self.assertIn("SO6-R1", todo)

    def test_state_survives_save_and_load(self):
        wf = finish_review(fresh_wf())
        with tempfile.TemporaryDirectory() as d:
            wf.save(d)
            back = WorkingFile.load(d)
        self.assertTrue(back.approved)
        self.assertEqual(back.state_token(), wf.state_token())


class RuleTest(unittest.TestCase):
    def setUp(self):
        self.wf = fresh_wf()

    def bad(self, *a, **kw):
        with self.assertRaises(RuleViolation):
            tools.propose_change(self.wf, *a, **kw)

    def test_r5_off_list_item(self):
        self.bad("SO2", "add", "X9999", 1, "prompt", "add chicken")

    def test_r6_no_guessed_quantity(self):
        self.bad("SO2", "add", "B3001", None, "prompt", "add bread")
        self.bad("SO2", "add", "B3001", 0, "prompt", "add bread")
        self.bad("SO2", "add", "B3001", 1.5, "prompt", "add bread")

    def test_r7_milk_in_whole_gallons_no_rounding(self):
        cid = tools.propose_change(self.wf, "SO2", "add", "D2001", 1.5, "prompt", "6 gallons of milk")
        self.assertEqual(self.wf.change(cid)["cases"], 1.5)        # 6 gal, not rounded to 8
        self.bad("SO2", "add", "D2001", 1.3, "prompt", "some milk")  # not a whole gallon

    def test_r10_source_required(self):
        self.bad("SO2", "add", "B3001", 1, "prompt", "  ")

    def test_r4_change_needs_the_line(self):
        self.bad("SO4", "remove", "G7035", source="comment", source_text="Cancel the oats line please")
        self.bad("SO4", "set_cases", "G7035", 2, "comment", "fewer oats")

    def test_r8_stock_is_a_hard_gate(self):
        self.bad("SO7", "add", "F5020", 9, "prompt", "9 turkeys")          # 8 available

    def test_r8_limit_and_cost_need_an_override_to_apply(self):
        pasta = tools.propose_change(self.wf, "SO3", "add", "G7011", 7, "prompt", "7 pasta")  # limit 6
        eggs = tools.propose_change(self.wf, "SO2", "add", "D2020", 1, "prompt", "1 eggs")   # paid
        self.assertEqual(self.wf.change(eggs)["gate_notes"], ["partner cost $7.25/case"])
        for cid in (pasta, eggs):
            with self.assertRaises(RuleViolation):
                tools.approve_change(self.wf, cid, "yes")
            self.assertEqual(self.wf.change(cid)["status"], "proposed")
        tools.approve_change(self.wf, eggs, "yes", override_reason="Partner confirmed the $7.25")
        self.assertIn("D2020", [l["item_code"] for l in self.wf.lines("SO2")])

    def test_r8_stock_counts_other_changes(self):
        tools.propose_change(self.wf, "SO7", "add", "F5020", 6, "prompt", "6 turkeys")
        self.bad("SO8", "add", "F5020", 3, "prompt", "3 turkeys")

    def test_closed_order_cannot_change(self):
        self.bad("SO5", "add", "B3001", 1, "prompt", "add bread")

    def test_bad_action_and_source(self):
        self.bad("SO2", "delete", "B3001", 1, "prompt", "x")
        self.bad("SO2", "add", "B3001", 1, "email", "x")

    def test_no_op_closes_without_change(self):
        tools.close_request(self.wf, "SO4-R1", "closed", "no oats line")
        self.assertEqual(self.wf.requests["SO4-R1"]["status"], "closed")
        self.assertEqual(self.wf.changes, [])


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.fresh_dir = self.tmp / "fresh"
        shutil.copytree(FIXTURE, self.fresh_dir)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def edit_fresh(self, order_no, field, value):
        p = self.fresh_dir / "p3_orders.csv"
        with open(p, newline="") as fh:
            rows = list(csv.DictReader(fh))
        for r in rows:
            if r["order_no"] == order_no:
                r[field] = value
        with open(p, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    def test_sync_needs_approval(self):
        wf = fresh_wf()
        tools.apply_tier1(wf)
        with self.assertRaises(ApprovalError):
            tools.build_sync_file(wf, tools.read_export(self.fresh_dir))

    def test_orders_changed_in_primarius_are_held(self):
        wf = finish_review(fresh_wf())
        self.edit_fresh("SO1", "comment_box", "partner edited the order")
        out = tools.build_sync_file(wf, tools.read_export(self.fresh_dir))
        self.assertEqual([h["order_no"] for h in out["held"]], ["SO1"])
        self.assertEqual(out["synced"], ["SO2"])
        self.assertEqual({r["order_no"] for r in out["rows"]}, {"SO2"})
        # the import carries the whole order: partner lines untouched, the new line marked
        self.assertEqual([(r["item_code"], r["cases"], r["change"]) for r in out["rows"]],
                         [("B3001", 2, ""), ("D2020", 2, "add")])
        self.assertIn("SO1", {t["order_no"] for t in tools.write_todo(wf)})

    def test_order_picked_since_export_is_held(self):
        wf = finish_review(fresh_wf())
        self.edit_fresh("SO2", "status", "Picked")
        out = tools.sync_check(wf, tools.read_export(self.fresh_dir))
        self.assertIn("SO2", [h["order_no"] for h in out["held"]])

    def test_pick_lists_only_after_sync_and_only_synced_orders(self):
        wf = finish_review(fresh_wf())
        with self.assertRaises(ApprovalError):
            tools.pick_lists(wf)
        self.edit_fresh("SO1", "comment_box", "changed")
        tools.sync_check(wf, tools.read_export(self.fresh_dir))
        pl = tools.pick_lists(wf)
        self.assertEqual(list(pl), ["SO2"])
        self.assertIn("Facilitator: Give SO2 2 cases of eggs", pl["SO2"])

    def test_receipt_and_pick_list_layout(self):
        wf = finish_review(fresh_wf())
        rec = tools.write_receipts(wf)["SO1"]
        self.assertIn("| D2001 | MILK 1 GAL ASST | 2 (8 gallons) | 70 |", rec)
        self.assertIn("2 listed lines, unchanged", rec)
        tools.sync_check(wf, tools.read_export(self.fresh_dir))
        pl = tools.pick_lists(wf)["SO1"]
        self.assertLess(pl.index("Dry: "), pl.index("Cooler: "))
        self.assertLess(pl.index("P1108"), pl.index("V8005"))  # 50 lb case before 34 lb


class OutputPrivacyTest(unittest.TestCase):
    def test_no_contact_details_in_any_output(self):
        wf = finish_review(fresh_wf())
        tools.sync_check(wf, tools.read_export(FIXTURE))
        blob = json.dumps([wf.to_dict(), tools.write_receipts(wf), tools.write_todo(wf),
                           tools.change_log(wf), tools.pick_lists(wf)])
        for needle in ("555-01", "555-1234", "@example.org", "contact_phone"):
            self.assertNotIn(needle, blob)

    def test_call_note_contacts_are_voided(self):
        wf = fresh_wf()
        cid = tools.propose_change(wf, "SO8", "add", "B3001", 1, "call",
                                   "P-008 called from 713-555-0142, jo@example.org: one more bread")
        self.assertEqual(wf.change(cid)["source_text"],
                         "P-008 called from [phone removed], [email removed]: one more bread")

    def test_receipt_data_matches_the_markdown(self):
        wf = finish_review(fresh_wf())
        d = tools.receipt_data(wf)["SO1"]
        self.assertEqual((d["sync_status"], d["approval"]["approved_by"]), ("not_checked", "Dana"))
        milk = next(l for l in d["changed_lines"] if l["item_code"] == "D2001")
        self.assertEqual((milk["change"], milk["marker"], milk["cases"], milk["line_lb"]),
                         ("added", "auto", 2, 70))
        self.assertIn(f"Order total: {d['totals']['lines']} lines", tools.write_receipts(wf)["SO1"])

    def test_stacking_layers(self):
        from order_review.outputs import layer
        wf = fresh_wf()
        wf.food.update({"B3005": dict(category="Bakery", packing="1 TOTE ~20 LB"),
                        "G7060": dict(category="Dry grocery", packing="1 TOTE ~30 LB"),
                        "G7055": dict(category="Dry grocery", packing="48/5 OZ")})
        self.assertEqual([layer(wf, c) for c in ("G7055", "G7060", "B3005")],
                         ["base", "middle", "top"])

    def test_every_change_has_source_text(self):
        wf = finish_review(fresh_wf())
        self.assertTrue(all(r["source_text"].strip() for r in tools.change_log(wf)))


class RedactTest(unittest.TestCase):
    PHONES = ["713-555-0199", "(713) 555-0199", "713.555.0199", "7135550199", "+1 713 555 0199",
              "713 555 0199 ext 4", "555-0199"]
    KEEP = ["SO900143", "2026-12-07", "08:30", "10 boxes", "leche 6 galones", "P-035", "1,872 lb"]

    def test_phone_forms_are_voided(self):
        for p in self.PHONES:
            clean, hit = tools.redact_contacts(f"Call {p} before delivery")
            self.assertEqual(clean, "Call [phone removed] before delivery", p)
            self.assertTrue(hit)

    def test_email_is_voided(self):
        self.assertEqual(tools.redact_contacts("write ops@example.org"),
                         ("write [email removed]", True))

    def test_order_text_survives(self):
        for k in self.KEEP:
            self.assertEqual(tools.redact_contacts(k), (k, False), k)

    def test_read_export_flags_and_cleans_before_triage(self):
        ex = tools.read_export(FIXTURE)
        so6 = ex.order("SO6")
        self.assertEqual(so6["comment_box"],
                         "Call me before delivery at [phone removed] or [email removed]")
        self.assertEqual(so6["contact_redacted"], "yes")
        self.assertEqual(ex.order("SO1")["contact_redacted"], "")  # column dropped, text clean
        self.assertNotIn("contact_phone", ex.order("SO1"))
        req = [r for r in tools.triage(ex) if r["order_no"] == "SO6"][0]
        self.assertIn("[phone removed]", req["comment"])

    def test_standalone_export_step(self):
        with tempfile.TemporaryDirectory() as d:
            report = redact_export(FIXTURE, d)
            self.assertEqual(report["p3_orders.csv"]["phone"], 1)
            self.assertEqual(report["p3_orders.csv"]["email"], 1)
            raw = "".join(Path(d, f).read_text() for f in os.listdir(d))
            self.assertNotIn("555-0", raw)
            self.assertNotIn("example.org", raw)
            self.assertNotIn("contact_phone", raw)
            # running it again on clean data changes nothing
            with tempfile.TemporaryDirectory() as d2:
                again = redact_export(d, d2)
                self.assertEqual(again["p3_orders.csv"]["phone"], 0)
                self.assertEqual(Path(d, "p3_orders.csv").read_text(),
                                 Path(d2, "p3_orders.csv").read_text())

    def test_export_step_writes_a_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            redact_export(FIXTURE, d)
            m = json.loads(Path(d, "manifest.json").read_text())
            self.assertIs(m["redacted"], True)
            for name in ("p3_orders.csv", "p3_order_lines.csv", "p3_available_food_list.csv"):
                self.assertEqual(len(m["files"][name]["sha256"]), 64)
            self.assertNotIn("555", json.dumps(m))

    def _m365_read(self, d):
        """What Claude passes after reading the folder through Microsoft 365."""
        files = {k: Path(d, n).read_text() for k, n in (
            ("orders", "p3_orders.csv"), ("order_lines", "p3_order_lines.csv"),
            ("food", "p3_available_food_list.csv"))}
        return files, Path(d, "manifest.json").read_text()

    def test_m365_files_match_the_folder_read(self):
        with tempfile.TemporaryDirectory() as d:
            redact_export(FIXTURE, d)
            files, manifest = self._m365_read(d)
            # line endings may change on the way through SharePoint
            files["orders"] = files["orders"].replace("\n", "\r\n") + "\r\n"
            ex = tools.read_export_files(files, manifest)
            self.assertEqual(ex.voided_on_load, {"phone": 0, "email": 0})
            self.assertEqual(tools.triage(ex), tools.triage(tools.read_export(d)))
            self.assertEqual(ex.order("SO6")["contact_redacted"], "yes")

    def test_m365_refuses_unredacted_or_altered_files(self):
        with tempfile.TemporaryDirectory() as d:
            redact_export(FIXTURE, d)
            files, manifest = self._m365_read(d)
            with self.assertRaisesRegex(OrderReviewError, "redacted"):
                tools.read_export_files(files, "{}")
            with self.assertRaisesRegex(OrderReviewError, "redacted"):
                tools.read_export_files(files, json.dumps(dict(json.loads(manifest), redacted=False)))
            cut = dict(files, order_lines=files["order_lines"][:200])
            with self.assertRaisesRegex(OrderReviewError, "does not match"):
                tools.read_export_files(cut, manifest)
            # a raw file dropped into the clean folder does not match the manifest
            raw = dict(files, orders=(FIXTURE / "p3_orders.csv").read_text())
            with self.assertRaisesRegex(OrderReviewError, "does not match"):
                tools.read_export_files(raw, manifest)

    def test_m365_delivery_sheet_is_redacted_and_hashed(self):
        with tempfile.TemporaryDirectory() as raw, tempfile.TemporaryDirectory() as d:
            for f in FIXTURE.iterdir():
                shutil.copy(f, raw)
            Path(raw, "p3_delivery_sheets.csv").write_text(
                "order_no,driver,window_given,pallets_dry,pallets_refrigerated,pallets_frozen,note\n"
                "SO1,B,8-10,2,1,0,call 713-555-0100 at dock\n")
            redact_export(raw, d)
            m = json.loads(Path(d, "manifest.json").read_text())
            self.assertIn("p3_delivery_sheets.csv", m["files"])
            files, manifest = self._m365_read(d)
            files["delivery"] = Path(d, "p3_delivery_sheets.csv").read_text()
            self.assertNotIn("555", files["delivery"])
            ex = tools.read_export_files(files, manifest)
            self.assertEqual(ex.delivery["SO1"]["driver"], "B")
            with self.assertRaisesRegex(OrderReviewError, "does not match"):
                tools.read_export_files(dict(files, delivery=files["delivery"] + "SO2,C,,,,,\n"),
                                        manifest)

    def test_folder_read_reports_contacts_it_had_to_void(self):
        self.assertEqual(tools.read_export(FIXTURE).voided_on_load, {"phone": 1, "email": 1})

    def test_change_source_keeps_the_cleaned_comment(self):
        wf = fresh_wf()
        cid = tools.propose_change(wf, "SO6", "add", "B3001", 1, "comment",
                                   wf.orders["SO6"]["comment_box"])
        self.assertIn("[phone removed]", wf.change(cid)["source_text"])


class McpTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        shutil.copytree(FIXTURE, self.root / "export")
        self.conn = Connector(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def call(self, name, **args):
        r = handle(self.conn, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                               "params": {"name": name, "arguments": args}})["result"]
        text = r["content"][0]["text"]
        return (json.loads(text) if not r["isError"] else text), r["isError"]

    def test_protocol(self):
        init = handle(self.conn, {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}})
        self.assertIn("tools", init["result"]["capabilities"])
        self.assertIsNone(handle(self.conn, {"jsonrpc": "2.0", "method": "notifications/initialized"}))
        names = {t["name"] for t in handle(self.conn, {"jsonrpc": "2.0", "id": 2,
                                                       "method": "tools/list"})["result"]["tools"]}
        self.assertTrue({"read_export", "apply_tier1", "acknowledge_auto", "request_signoff",
                         "approve_working_file", "build_sync_file"} <= names)

    def test_full_session_over_mcp(self):
        out, err = self.call("read_export", export_dir="export")
        self.assertFalse(err)
        self.assertEqual(out["requests"], 8)
        self.call("apply_tier1")
        out, err = self.call("approve_working_file", token="x", confirmed_by="Dana")
        self.assertTrue(err)
        self.assertIn("ApprovalError", out)
        self.call("acknowledge_auto")
        sig, _ = self.call("request_signoff")
        out, err = self.call("approve_working_file", token=sig["token"], confirmed_by="Dana")
        self.assertFalse(err)
        out, err = self.call("build_sync_file", fresh_export_dir="export")
        self.assertFalse(err)
        self.assertTrue((self.root / out["file"]).exists())
        out, err = self.call("pick_lists")
        self.assertFalse(err)
        self.assertEqual(out["count"], 1)
        data = json.loads((self.root / out["data_file"]).read_text())
        self.assertEqual((data["kind"], len(data["pick_lists"])), ("pick_lists", 1))
        for tool, kind in (("write_receipts", "receipts"), ("write_todo", "todo")):
            out, err = self.call(tool)
            self.assertFalse(err)
            self.assertEqual(json.loads((self.root / out["data_file"]).read_text())["kind"], kind)

    def test_session_over_mcp_with_m365_files(self):
        clean = self.root / "clean"
        redact_export(self.root / "export", clean)
        files = {k: (clean / n).read_text() for k, n in (
            ("orders", "p3_orders.csv"), ("order_lines", "p3_order_lines.csv"),
            ("food", "p3_available_food_list.csv"))}
        manifest = (clean / "manifest.json").read_text()
        out, err = self.call("read_export", files=files, reset=True)
        self.assertTrue(err)
        self.assertIn("manifest", out)
        out, err = self.call("read_export", files=files, manifest=manifest, reset=True)
        self.assertFalse(err)
        self.assertEqual(out["requests"], 8)
        self.assertEqual(out["contacts_voided_on_load"], {"phone": 0, "email": 0})
        self.call("apply_tier1")
        self.call("acknowledge_auto")
        sig, _ = self.call("request_signoff")
        self.call("approve_working_file", token=sig["token"], confirmed_by="Dana")
        out, err = self.call("build_sync_file", fresh_files=files, fresh_manifest=manifest)
        self.assertFalse(err, out)
        self.assertTrue((self.root / out["file"]).exists())

    def test_paths_outside_the_site_are_refused(self):
        out, err = self.call("read_export", export_dir="../../etc", reset=True)
        self.assertTrue(err)
        self.assertIn("outside", out)

    def test_rule_violation_is_a_tool_error(self):
        self.call("read_export", export_dir="export")
        out, err = self.call("propose_change", order_no="SO2", action="add", item_code="CHICKEN",
                             cases=1, source="prompt", source_text="add chicken")
        self.assertTrue(err)
        self.assertIn("R5", out)


@unittest.skipUnless(os.environ.get("ORDER_REVIEW_DATA"), "set ORDER_REVIEW_DATA to the sample data")
class SampleDataTest(unittest.TestCase):
    def test_counts_match_the_docs(self):
        reqs = tools.triage(tools.read_export(os.environ["ORDER_REVIEW_DATA"]))
        self.assertEqual(len(reqs), 269)
        self.assertEqual(sum(r["tier"] == 1 for r in reqs), 87)

    def test_no_false_positives_in_sample(self):
        ex = tools.read_export(os.environ["ORDER_REVIEW_DATA"])
        self.assertEqual([o["order_no"] for o in ex.orders if o["contact_redacted"]], [])

    def test_spec_example_receipt(self):
        wf = tools.open_working_file(tools.read_export(os.environ["ORDER_REVIEW_DATA"]))
        tools.apply_tier1(wf)
        tools.acknowledge_auto(wf)
        tools.approve_working_file(wf, tools.request_signoff(wf)["token"], "Dana")
        rec = tools.write_receipts(wf)["SO900143"]
        self.assertIn("Order total: 11 lines, 2,242 lb", rec)


if __name__ == "__main__":
    unittest.main()
