"""Screen active automation peers using the shipped order rules."""

import csv
import re
from pathlib import Path
from delta_keys import ENTRY_CONDITION_CHANGE_KEY
from automation_state import active_state
from cli_common import normalize_type, field_object


DEFAULT_RULES = Path(__file__).resolve().parents[1] / "skills/analyze-change-impact/data/ooe-rules.csv"
CONDITIONS = {
    "same_phase_shared_write": "same phase and shared written field",
    "same_phase_write_read": "same phase and one writes a field the other reads",
    "same_phase_distinct_write": "same phase and both write triggering record on different fields",
    "different_phase": "different phases and both write triggering record",
    "peer_overwrites": "different stages and the peer can overwrite the proposed value",
    "proposal_overwrites": "different stages and the proposal can overwrite the peer's value",
    "different_phase_write_read": "different phases and one writes a field the other reads",
    "apex_peer": "two Apex triggers with overlapping events",
    "legacy_peer": "Workflow Rule or Process Builder peer",
    "unknown": "phase unknown or peer field facts unavailable",
    "no_shared_field": "known field facts share no written or read field",
}


def _phases(value):
    value = str(value or "").lower()
    if value == "processbuilder":
        return {"process_builder"}
    if "beforeandafter" in value:
        return {"before", "after"}
    return {phase for phase in ("before", "after") if phase in value}


def _phase(row):
    if normalize_type(row) == "Process Builder Workflow":
        return "ProcessBuilder"
    return row.get("phase") or row.get("triggerType") or row.get("recordTriggerType")


SAVE_STAGES = {
    ("Flow", "RecordBeforeSave"): 1,
    ("Apex Trigger", "RecordBeforeSave"): 2,
    ("Apex Trigger", "RecordAfterSave"): 3,
    ("Workflow Rule", "RecordAfterSave"): 4,
    ("Process Builder Workflow", "ProcessBuilder"): 5,
    ("Flow", "RecordAfterSave"): 6,
}


def _shared_write_condition(change, peer):
    proposed_stage = SAVE_STAGES.get((normalize_type(change), _phase(change)))
    peer_stage = SAVE_STAGES.get((normalize_type(peer), _phase(peer)))
    if proposed_stage is None or peer_stage is None:
        return None
    if proposed_stage == peer_stage:
        return "same_phase_shared_write"
    if SAVE_STAGES[("Apex Trigger", "RecordAfterSave")] in (proposed_stage, peer_stage):
        # A field edge cannot identify the target of a separate update from an after trigger.
        return None
    if (normalize_type(change) == "Workflow Rule" and normalize_type(peer) == "Apex Trigger"):
        events = _events(peer)
        if "update" in events:
            # A Workflow Field Update re-fires update triggers once, including on insert.
            return "peer_overwrites"
        if not events:
            return None
    return "peer_overwrites" if peer_stage > proposed_stage else "proposal_overwrites"


def _packaged(row):
    return (any(row.get(key) not in (None, "", False, "null", "None", "false", "{}")
                for key in ("managedPackage", "namespacePrefix", "namespace"))
            or bool(re.match(r"^[A-Za-z][A-Za-z0-9_]*__.+", row.get("apiName") or "")))


def _fields(row, key):
    value = row.get(key) or []
    if isinstance(value, str):
        value = [value]
    return set(value)


def _events(row):
    value = str(row.get("events") or row.get("recordTriggerType") or "").lower()
    return {event for event in ("create", "update", "delete", "undelete") if event in value}


def _field_names(row, key, object_name):
    return {field if "." in field or not object_name else f"{object_name}.{field}"
            for field in _fields(row, key)}


def _automation(peer):
    kind = normalize_type(peer)
    if kind == "Flow":
        return bool(_phases(peer.get("triggerType") or peer.get("phase")))
    return kind in {"Apex Trigger", "Process Builder Workflow", "Workflow Rule"}


def _peer_identity(peer):
    return peer.get("nodeId") or (peer.get("name") or peer.get("apiName") or peer.get("peer"),
                                  normalize_type(peer))


def _screen(change, peers, deleted_ids, rules, edges):
    trigger_object = change.get("trigger_object") or change.get("triggerObject") or field_object(change)
    if not trigger_object:
        trigger_object = next((field.split(".", 1)[0] for key in ("entry_fields", "written_fields")
                               for field in _fields(change, key) if "." in field), None)
    if not trigger_object or not _phases(_phase(change)):
        yield {"peer": change.get("name") or change.get("apiName"),
               "phase": _phase(change), "status": "not screened",
               "reason": "not screened: trigger object or phase unknown",
               "nodeId": change.get("nodeId"), "sfType": normalize_type(change)}, set()
        return
    host_writes = (_field_names(change, "written_fields", trigger_object)
                   | _field_names(change, "existing_written_fields", trigger_object))
    host_reads = _field_names(change, "read_fields", trigger_object) | _field_names(change, "entry_fields", trigger_object)
    for edge in edges:
        if (change.get("nodeId") and edge.get("inputNodeId") == change["nodeId"]
                and edge.get("direction") == "outgoing"
                and normalize_type(edge) == "Field"
                and edge.get("apiName")):
            parent = field_object(edge) or trigger_object
            field = str(edge["apiName"])
            qualified = field if "." in field or not parent else f"{parent}.{field}"
            if str(edge.get("write")).lower() in ("true", "1"):
                host_writes.add(qualified)
            if str(edge.get("read")).lower() in ("true", "1"):
                host_reads.add(qualified)
    for peer in peers:
        if (active_state(peer) is not True or not _automation(peer)
                or peer.get("nodeId") in deleted_ids
                or (peer.get("nodeId") and peer.get("nodeId") == change.get("nodeId"))):
            continue
        peer_object = (peer.get("trigger_object") or peer.get("triggerObject")
                       or field_object(peer))
        if trigger_object and peer_object and peer_object != trigger_object:
            continue
        peer = dict(peer)
        peer["phase"] = _phase(peer)
        peer_edges = [edge for edge in edges if edge.get("inputNodeId") == peer.get("nodeId") and edge.get("direction") == "outgoing"]
        field_facts = (any(normalize_type(edge) == "Field" for edge in peer_edges)
                       or any(key in peer for key in ("written_fields", "read_fields", "entry_fields")))
        for edge_key, field_key in (("write", "written_fields"), ("read", "read_fields")):
            fields = [f"{field_object(edge)}.{edge.get('apiName')}" if field_object(edge) and "." not in str(edge.get("apiName") or "") else edge.get("apiName")
                      for edge in peer_edges if normalize_type(edge) == "Field"
                      and str(edge.get(edge_key)).lower() in ("true", "1") and edge.get("apiName")]
            if fields:
                peer[field_key] = list(_fields(peer, field_key) | set(fields))
        shared_phases = _phases(_phase(change)) & _phases(peer.get("phase"))
        writes = {field for field in host_writes
                  if not trigger_object or field.startswith(trigger_object + ".")}
        peer_writes = {field for field in _field_names(peer, "written_fields", trigger_object)
                       if not trigger_object or field.startswith(trigger_object + ".")}
        reads = host_reads
        peer_reads = _field_names(peer, "read_fields", trigger_object) | _field_names(peer, "entry_fields", trigger_object)
        shared_writes = writes & peer_writes
        shared_write_read = (writes & peer_reads) | (peer_writes & reads)
        if field_facts and not writes and not (peer_writes & reads):
            continue
        conflict_fields = set()
        reason_override = None
        ambiguous_writes = bool(writes and trigger_object in (change.get("created_objects") or []))
        if ambiguous_writes or not field_facts:
            condition = "unknown"
        elif normalize_type(peer) == "Workflow Rule" and not _phases(peer.get("phase")):
            condition = "legacy_peer"
            if shared_writes:
                conflict_fields = shared_writes
                reason_override = "the order of writes to the triggering record is unresolved"
        elif not _phases(_phase(change)) or not _phases(peer.get("phase")):
            condition = "unknown"
            conflict_fields = shared_writes
        elif shared_writes:
            condition = _shared_write_condition(change, peer)
            conflict_fields = shared_writes
            if condition == "proposal_overwrites" and shared_phases and shared_write_read:
                condition, conflict_fields = "same_phase_write_read", shared_write_read
            if condition is None:
                condition = "same_phase_shared_write" if shared_phases else "different_phase"
                if not shared_phases or normalize_type(change) and normalize_type(peer):
                    reason_override = "the order of writes to the triggering record is unresolved"
        elif shared_phases and shared_write_read:
            condition, conflict_fields = "same_phase_write_read", shared_write_read
        elif shared_write_read:
            condition, conflict_fields = "different_phase_write_read", shared_write_read
        elif shared_phases and normalize_type(change) == "Apex Trigger" and normalize_type(peer) == "Apex Trigger" and _events(change) & _events(peer):
            condition = "apex_peer"
        elif shared_phases and normalize_type(peer) == "Workflow Rule":
            condition = "legacy_peer"
        elif not shared_write_read and (not writes or not peer_writes):
            condition = "no_shared_field"
        elif shared_phases:
            condition = "same_phase_distinct_write"
        else:
            condition = "different_phase"
        rule = rules[CONDITIONS[condition]]
        reason = ("host creates the same object; target record of these writes unknown"
                  if ambiguous_writes else reason_override or rule["reason_text"])
        fields = sorted(field for field in conflict_fields if field not in reason)
        if fields:
            reason = f"{reason} ({', '.join(fields)})"
        row = {"peer": peer.get("name") or peer.get("apiName"), "phase": peer.get("phase"),
               "status": rule["status"], "reason": reason,
               "nodeId": peer.get("nodeId"), "sfType": normalize_type(peer)}
        if not field_facts and _packaged(peer):
            row["note"] = "managed package: source not visible"
        yield row, conflict_fields


def screen(change, peers, *, deleted_ids=(), rules_path=None, edges=()):
    with (Path(rules_path) if rules_path else DEFAULT_RULES).open(encoding="utf-8", newline="") as handle:
        rules = {row["condition"]: row for row in csv.DictReader(handle)}
    existing_phase = change.get("existing_phase")
    old_blocks = {}
    if existing_phase is not None:
        baseline = {**change, "phase": existing_phase, "written_fields": [],
                    "read_fields": change.get("existing_read_fields", []),
                    "entry_fields": change.get("existing_entry_fields", [])}
        for row, fields in _screen(baseline, peers, deleted_ids, rules, edges):
            if row["status"] == "blocking":
                old_blocks.setdefault(_peer_identity(row), set()).update(fields)
    comparisons = {_peer_identity(peer): peer.get("condition_comparison") or {}
                   for peer in peers if _automation(peer)}
    entry_changed = ENTRY_CONDITION_CHANGE_KEY in change.get("delta", {})
    output = []
    for row, fields in _screen(change, peers, deleted_ids, rules, edges):
        if row["status"] != "not screened":
            identity = _peer_identity(row)
            comparison = comparisons.get(identity, {})
            if row["status"] == "blocking" and comparison.get("proposed_overlap") is False:
                row["status"] = "manageable"
            conditions_known = (comparison.get("current_overlap") is True
                                and comparison.get("proposed_overlap") is True)
            row["pre_existing"] = (row["status"] == "blocking" and identity in old_blocks
                                   and fields <= old_blocks[identity]
                                   and (conditions_known or (not entry_changed and not comparison)))
            if comparison.get("analyst_note"):
                row["analyst_note"] = comparison["analyst_note"]
        output.append(row)
    return output


if __name__ == "__main__":
    from cli_common import main
    raise SystemExit(main("ooe_screen"))
