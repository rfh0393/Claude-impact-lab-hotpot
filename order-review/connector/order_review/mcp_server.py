"""SharePoint connector for the order-review plugin, as an MCP server.

Standard library only. Two transports:

    python -m order_review.mcp_server --root DIR               # stdio
    python -m order_review.mcp_server --root DIR --http 8765    # POST JSON-RPC at /mcp

DIR stands in for the SharePoint site: the export folders and the working
folder must sit under it, and nothing outside it is read or written. Working
state (working_file.json) and every output (receipts, to-do list, change log,
pick lists, sync file) are written to DIR/<workdir>, the SharePoint working
folder. Nothing here can reach Primarius.

With the Microsoft 365 setup (order-review/SETUP-M365.md), DIR is the
facilitator's OneDrive-synced copy of the Order Review library, so outputs land
in SharePoint without Claude using Microsoft 365 write tools. Exports can be
read through the Microsoft 365 connector instead (read_export with files and
manifest), and the connector checks them against the manifest the export
step's redaction wrote.

Tools mirror order_review.tools, without the working-file argument.
"""
import argparse
import csv
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import outputs, tools
from .errors import OrderReviewError
from .workingfile import WorkingFile

PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "order-review-sharepoint", "version": "0.1.0"}


def _obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required),
            "additionalProperties": False}


S = {"type": "string"}
I = {"type": "integer"}
IDS = {"type": "array", "items": S}
# CSV text read through the Microsoft 365 connector, passed unchanged.
FILES_ARG = {"type": "object", "properties": {"orders": S, "order_lines": S, "food": S,
                                             "delivery": S},
             "required": ["orders", "order_lines", "food"], "additionalProperties": False}

TOOLS = {
    "read_export": ("Read the Primarius export, triage every comment into tiers 1 to 4, and start a "
                    "new working file. Either export_dir (a folder the connector can read), or "
                    "files plus manifest: the text of the three clean CSVs and manifest.json as read "
                    "through the Microsoft 365 connector, unchanged. reset=true replaces an "
                    "existing working file.",
                    _obj({"export_dir": S, "files": FILES_ARG, "manifest": S,
                          "reset": {"type": "boolean"}})),
    "list_requests": ("List triaged comment requests, filtered by tier, status or order.",
                      _obj({"tier": I, "status": S, "order_no": S})),
    "show_order": ("Show one order: header, lines (partner, auto, proposed) and its requests.",
                   _obj({"order_no": S}, ["order_no"])),
    "apply_tier1": ("Apply every open Tier 1 request to the working file as an 'auto' line, "
                    "pending the facilitator's batch acknowledgement.", _obj({})),
    "acknowledge_auto": ("Record the facilitator's acknowledgement of auto lines in one batch. "
                         "Omit change_ids for all; list exclude to hold some back.",
                         _obj({"change_ids": IDS, "exclude": IDS})),
    "propose_change": ("Propose a change to an order: add, remove or set_cases. Stays 'proposed' "
                       "until the facilitator approves it. source_text is the comment or prompt.",
                       _obj({"order_no": S, "action": {"type": "string",
                                                       "enum": ["add", "remove", "set_cases"]},
                             "item_code": S, "cases": {"type": "number", "description": "Whole cases; milk (D2001) may be quarter cases, one per gallon (R7)"},
                             "source": {"type": "string", "enum": ["comment", "prompt", "call"]},
                             "source_text": S, "request_id": S, "override_reason": S},
                            ["order_no", "action", "item_code", "source", "source_text"])),
    "approve_change": ("Facilitator approves a proposed or deferred change.",
                       _obj({"change_id": S, "note": S}, ["change_id"])),
    "reject_change": ("Facilitator rejects a change, or pulls an auto line.",
                      _obj({"change_id": S, "note": S}, ["change_id"])),
    "defer_change": ("Facilitator defers a proposed change to the to-do list.",
                     _obj({"change_id": S, "note": S}, ["change_id"])),
    "close_request": ("Close a request with no line change: rejected, deferred, closed (no-op) "
                      "or routed (Tier 4 to the to-do list).",
                      _obj({"request_id": S, "resolution": {"type": "string", "enum": [
                          "rejected", "deferred", "closed", "routed"]}, "note": S},
                           ["request_id", "resolution"])),
    "request_signoff": ("Summarize every change by order and return a sign-off token for exactly "
                        "this state. Show the summary to the facilitator before approving.", _obj({})),
    "approve_working_file": ("Mark the working file approved, only after the facilitator has seen "
                             "the request_signoff summary and said yes. Needs that token.",
                             _obj({"token": S, "confirmed_by": S}, ["token", "confirmed_by"])),
    "sync_check": ("Compare the approved working file with a fresh Primarius export (R12). Orders "
                   "changed since the export are held, not overwritten.",
                   _obj({"fresh_export_dir": S, "fresh_files": FILES_ARG, "fresh_manifest": S})),
    "build_sync_file": ("Write the Primarius import file for synced orders to the working folder. "
                        "Staff load it; Claude never writes Primarius.",
                        _obj({"fresh_export_dir": S, "fresh_files": FILES_ARG,
                              "fresh_manifest": S})),
    "write_receipts": ("Write one receipt per approved order to the working folder (receipts.md, receipts.json).", _obj({})),
    "write_todo": ("Write the to-do list of everything not settled in the session (todo.csv, todo.json).", _obj({})),
    "change_log": ("Write and return the change log.", _obj({})),
    "pick_lists": ("Write pick lists for synced orders (needs sync_check; pick_lists.md, pick_lists.json).",
                   _obj({"order_nos": IDS})),
}


class Connector:
    def __init__(self, root, workdir="working"):
        self.root = Path(root).resolve()
        self.work = self._path(workdir)
        self.lock = threading.Lock()  # one working file: serialize calls

    def _path(self, rel):
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise OrderReviewError(f"{rel} is outside the SharePoint site this connector may use.")
        return p

    def _wf(self):
        return WorkingFile.load(self.work)

    def _out(self, name, text):
        d = self.work / "out"
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text, encoding="utf-8")
        return str((d / name).relative_to(self.root))

    def _json(self, name, key, items):
        """The structured file the printed receipt / pick list / to-do UI reads (ui-contract/)."""
        kind = {"receipts": "receipts", "pick_lists": "pick_lists", "items": "todo"}[key]
        return self._out(name, json.dumps({"schema_version": outputs.SCHEMA_VERSION, "kind": kind,
                                           key: items}, indent=1))

    def _csv(self, name, rows):
        d = self.work / "out"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / name, "w", newline="", encoding="utf-8") as fh:
            if rows:
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
        return str((d / name).relative_to(self.root))

    def _export(self, export_dir, files, manifest):
        if files is not None:
            if export_dir:
                raise OrderReviewError("Pass either a folder or files, not both.")
            if manifest is None:
                raise OrderReviewError("files need the manifest.json from the same export folder.")
            return tools.read_export_files(files, manifest)
        if not export_dir:
            raise OrderReviewError("Pass the export folder, or the files and manifest read "
                                   "through Microsoft 365.")
        return tools.read_export(self._path(export_dir))

    def call(self, name, args):
        with self.lock:
            return self._call(name, args)

    def _call(self, name, args):
        if name not in TOOLS:
            raise OrderReviewError(f"Unknown tool {name}.")
        args = dict(args or {})
        if name == "read_export":
            if (self.work / "working_file.json").exists() and not args.get("reset"):
                raise OrderReviewError("A working file already exists; pass reset=true to start over.")
            ex = self._export(args.get("export_dir"), args.get("files"), args.get("manifest"))
            wf = tools.open_working_file(ex)
            wf.save(self.work)
            tiers = {}
            for r in wf.requests.values():
                tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1
            return dict(orders=len(wf.orders), commented=sum(1 for o in wf.orders.values()
                                                             if o["comment_box"].strip()),
                        requests=len(wf.requests), by_tier=tiers,
                        contacts_voided_on_load=ex.voided_on_load)
        wf = self._wf()
        fresh = None
        if name in ("sync_check", "build_sync_file"):
            fresh = self._export(args.pop("fresh_export_dir", None), args.pop("fresh_files", None),
                                 args.pop("fresh_manifest", None))
        if name == "list_requests":
            result = tools.list_requests(wf, **args)
        elif name == "show_order":
            result = tools.show_order(wf, args["order_no"])
        elif name in ("sync_check", "build_sync_file"):
            result = getattr(tools, name)(wf, fresh)
            if name == "build_sync_file":
                result["file"] = self._csv("primarius_import.csv", result["rows"])
        elif name == "write_receipts":
            rec = tools.write_receipts(wf)
            data = tools.receipt_data(wf)
            result = dict(count=len(rec), file=self._out("receipts.md", "\n\n---\n\n".join(rec.values())),
                          data_file=self._json("receipts.json", "receipts", list(data.values())),
                          receipts=rec)
        elif name == "write_todo":
            td = tools.write_todo(wf)
            result = dict(count=len(td), file=self._csv("todo.csv", td),
                          data_file=self._json("todo.json", "items", td), items=td)
        elif name == "change_log":
            log = tools.change_log(wf)
            result = dict(count=len(log), file=self._csv("change_log.csv", log), rows=log)
        elif name == "pick_lists":
            pl = tools.pick_lists(wf, args.get("order_nos"))
            data = tools.pick_list_data(wf, args.get("order_nos"))
            result = dict(count=len(pl), file=self._out("pick_lists.md", "\n\n---\n\n".join(pl.values())),
                          data_file=self._json("pick_lists.json", "pick_lists", list(data.values())),
                          pick_lists=pl)
        else:
            result = getattr(tools, name)(wf, **args)
        wf.save(self.work)
        self._csv("working_file.csv", [dict(order_no=no, **{k: l.get(k, "") for k in (
            "item_code", "description", "storage", "cases", "marker", "removed", "source_text")})
            for no in sorted(wf.orders) for l in wf.lines(no)])
        return result


def handle(conn, msg):
    """Handle one JSON-RPC message. Returns a response dict, or None for notifications."""
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:
        return None
    try:
        if method == "initialize":
            result = {"protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
                      "capabilities": {"tools": {"listChanged": False}}, "serverInfo": SERVER_INFO}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [{"name": n, "description": d, "inputSchema": s}
                                for n, (d, s) in TOOLS.items()]}
        elif method == "tools/call":
            try:
                out = conn.call(params.get("name"), params.get("arguments"))
                result = {"content": [{"type": "text", "text": json.dumps(out, indent=1, default=str)}],
                          "isError": False}
            except (OrderReviewError, KeyError, TypeError) as e:
                kind = type(e).__name__
                result = {"content": [{"type": "text", "text": f"{kind}: {e}"}], "isError": True}
        else:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32601, "message": f"Method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    except Exception as e:  # noqa: BLE001
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(e)}}


def serve_stdio(conn):
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            resp = [r for r in map(lambda m: handle(conn, m), msg) if r] if isinstance(msg, list) \
                else handle(conn, msg)
        if resp:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


def serve_http(conn, port, host="127.0.0.1"):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            if self.path.rstrip("/") != "/mcp":
                self.send_error(404)
                return
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            try:
                msg = json.loads(body)
            except json.JSONDecodeError:
                self.send_error(400, "Parse error")
                return
            resp = [r for r in (handle(conn, m) for m in msg) if r] if isinstance(msg, list) \
                else handle(conn, msg)
            if not resp:
                self.send_response(202)
                self.end_headers()
                return
            data = json.dumps(resp).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            self.send_error(405)

        def log_message(self, *a):
            pass

    ThreadingHTTPServer((host, port), H).serve_forever()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True, help="folder standing in for the SharePoint site")
    ap.add_argument("--workdir", default="working", help="working folder, relative to --root")
    ap.add_argument("--http", type=int, help="serve streamable HTTP on this port instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args(argv)
    conn = Connector(a.root, a.workdir)
    if a.http:
        serve_http(conn, a.http, a.host)
    else:
        serve_stdio(conn)


if __name__ == "__main__":
    main()
