"""Attribute Workflow Field Update writes to the owning Workflow Rules."""

import csv
import json
import re
import sys
from pathlib import Path

from automation_state import active_state
from cli_common import SingleLineParser, _edges, _json, _path, field_object, normalize_type, types_match
from normalize_reads import DEPENDENTS, _csv


ACTION_TIMING = re.compile(r"^\s*(?:-\s*)?FieldUpdate\s+'(Immediate|Time-triggered)(?=\s|')", re.MULTILINE)


def _timings(description):
    description = str(description or "")
    timings = ACTION_TIMING.findall(description)
    if timings:
        return timings
    parts = description.split("Used in ", 2)
    locations = parts[1] if len(parts) > 1 else ""
    time_triggered = "Time trigger:" in locations
    timings = ["Immediate"] if not time_triggered or locations.startswith("Immediate") else []
    if time_triggered:
        timings.append("Time-triggered")
    return timings


def _ids(shortlist, using, peers):
    rules = {row["nodeId"] for row in shortlist["candidates"] if normalize_type(row) == "Workflow Rule"}
    targets = set(shortlist["target_objects"])
    rules.update(row["nodeId"] for row in peers
                 if row.get("direction") == "incoming" and row.get("nodeId")
                 and normalize_type(row) == "Workflow Rule" and active_state(row) is True
                 and types_match(row.get("inputSfType"), "Object") and row.get("inputApiName") in targets
                 and (field_object(row) or row["inputApiName"]) in targets)
    updates = {}
    for row in using:
        rule_id = row.get("inputNodeId")
        if (rule_id not in rules or row.get("direction") != "outgoing"
                or normalize_type(row) not in {"Field Update", "Workflow Field Update"} or not row.get("nodeId")):
            continue
        update = updates.setdefault(row["nodeId"], {"name": row.get("name") or row.get("apiName"), "rules": []})
        if (row.get("automation_status") or "").casefold() == "deleted":
            update["deleted"] = True
        for timing in _timings(row.get("relationDescription")):
            owner = {"nodeId": rule_id, "apiName": row.get("inputApiName"),
                     "object": row.get("inputObject"), "timing": timing}
            if owner not in update["rules"]:
                update["rules"].append(owner)
    return {"nodeIds": sorted(node_id for node_id, update in updates.items() if not update.get("deleted")),
            "field_updates": updates}


def _join(selected, using, failures):
    updates = selected["field_updates"]
    seen = set()
    joined = {}
    for row in using:
        update_id = row.get("inputNodeId")
        update = updates.get(update_id)
        if update is None or update.get("deleted") or row.get("direction") != "outgoing":
            continue
        seen.add(update_id)
        if (not row.get("nodeId") or str(row.get("write")).lower() not in {"true", "1"}
                or not (types_match(row, "Field") or types_match(row, "Object"))):
            continue
        for rule in update["rules"]:
            if rule["timing"] != "Immediate":
                continue
            key = (rule["nodeId"], row["nodeId"])
            edge = joined.setdefault(key, {
                **row, "inputNodeId": rule["nodeId"], "inputApiName": rule["apiName"],
                "inputSfType": "Workflow Rule", "inputObject": rule["object"],
                "read": False, "write": True, "operation": "update", "viaFieldUpdates": {},
            })
            edge["viaFieldUpdates"][update_id] = {"nodeId": update_id, "name": update["name"]}
    rows = list(joined.values())
    for row in rows:
        row["viaFieldUpdates"] = json.dumps(list(row["viaFieldUpdates"].values()), ensure_ascii=False)
    unavailable = []
    for update_id in sorted(updates.keys() - seen):
        update = updates[update_id]
        issue = {"nodeId": update_id, "name": update["name"],
                 "reason": "deleted" if update.get("deleted") else "missing"}
        if update_id in failures:
            issue["failure"] = failures[update_id]
        unavailable.append(issue)
    return rows, unavailable


def _failures(folders, base):
    failures = {}
    for folder in folders:
        manifest = _path(folder, base) / "manifest.json"
        if manifest.is_file():
            failures.update((item["nodeId"], item) for item in _json(str(manifest), base).get("failed", []))
    return failures


def _write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    parser = SingleLineParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", parser_class=SingleLineParser, required=True)
    ids = commands.add_parser("ids")
    ids.add_argument("--shortlist", required=True)
    ids.add_argument("--peers", nargs="+", action="extend", default=[])
    join = commands.add_parser("join")
    join.add_argument("--ids", required=True)
    for command in (ids, join):
        command.add_argument("--using", nargs="+", action="extend", default=[])
        command.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        base = Path.cwd()
        using = _edges(args.using, base)
        destination = Path(args.out)
        if args.command == "ids":
            output = _ids(_json(args.shortlist, base), using, _edges(args.peers, base))
            destination.parent.mkdir(parents=True, exist_ok=True)
            _write_json(destination, output)
            print(f"{len(output['nodeIds'])} results: {destination}")
        else:
            rows, unavailable = _join(_json(args.ids, base), using, _failures(args.using, base))
            destination.mkdir(parents=True, exist_ok=True)
            _csv(destination / "dependents.csv", rows, (*DEPENDENTS, "viaFieldUpdates"))
            _write_json(destination / "manifest.json", {
                "tool": "field_update_writes", "status": "complete", "totals": {"rows": len(rows)},
                "unavailable": unavailable,
            })
            print(f"{len(rows)} results: {destination}")
        return 0
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        print("error: " + " ".join(str(error).splitlines()), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
