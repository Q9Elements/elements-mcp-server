"""Call the fire chain once per target and digest its bundle files."""

import csv
import json
from collections import Counter
from pathlib import Path
from cli_common import normalize_type, field_object
from ooe_screen import _phases as save_phases


def _events(value):
    text = " ".join(map(str, value)) if isinstance(value, (list, tuple)) else str(value or "")
    text = text.lower()
    return {event for event in ("create", "update", "delete", "undelete") if event in text}


def _api_name(value):
    if isinstance(value, dict):
        value = value.get("apiName") or value.get("api_name")
    if value is not None and not isinstance(value, str):
        raise ValueError("field API name must be a string or an {apiName} object")
    return value or ""


def _is_formula(value):
    return (any(str(value.get(key) or "").casefold() in {"formula", "formula field", "formulafield"}
                for key in ("sfType", "type", "subtype", "subType", "dataType", "data_type"))
            or bool(value.get("formula"))
            or any(str(line).lstrip().startswith("formula:") for line in value.get("lines", [])))


def _qualified_field(element):
    name = _api_name(element.get("apiName"))
    obj = field_object(element)
    return name if "." in name else f"{obj}.{name}" if obj and name else ""


def targets(change_set, write_edges, definitions=()):
    """Return added, moved, or extended active automation writes for impact calls.

    existing_phase on the change or element supplies the baseline, including
    explicit null for a host not triggered on save. Otherwise use held phase
    facts or the Process Builder host type's implied phase. Unknown baselines
    do not establish a phase move; explicit null establishes a move to save.
    """
    result = []
    proposed = set()
    formulas = set()
    definitions_by_id = {record["nodeId"]: record for record in definitions if record.get("nodeId")}
    for row in change_set.get("elements", []):
        element = row.get("element") or {}
        definition = definitions_by_id.get(element.get("nodeId"), {})
        if row.get("action") in {"create", "update", "delete"} and (_is_formula(element) or _is_formula(definition)):
            name = _qualified_field(element)
            if name:
                formulas.add(name)
    for row in change_set.get("elements", []):
        element = row.get("element") or {}
        if row.get("action") != "create" or element.get("nodeId") or normalize_type(element) not in {"Field", "Formula Field"}:
            continue
        name = _api_name(element.get("apiName"))
        obj = field_object(element)
        if name and obj:
            full = name if "." in name else f"{obj}.{name}"
            if full not in formulas:
                proposed.add(full)
    creates_by_id = {record.get("nodeId"): set(record.get("created_objects") or [])
                     for record in definitions if record.get("nodeId")}
    for row in change_set.get("elements", []):
        if row.get("action") not in {"create", "update", "delete"}:
            continue
        element = row.get("element") or {}
        delta = row.get("delta") or {}
        kind = normalize_type(element)
        if _qualified_field(element) in formulas:
            continue
        if kind == "Custom Value":
            object_name = field_object(element)
            parent_field = (element.get("parentFieldApiName") or element.get("parent_field_api_name")
                            or element.get("parentField") or element.get("parent_field"))
            parent_field = _api_name(parent_field)
            if not object_name or not parent_field:
                raise ValueError("parent object and field required for Custom Value")
            result.append({"object": object_name, "writtenFields": [parent_field.rsplit(".", 1)[-1]], "operation": "update"})
            continue
        if row.get("action") == "delete":
            continue
        if kind == "Field":
            if row.get("action") == "create":
                continue
            api_name = _api_name(element.get("apiName"))
            object_name = field_object(element)
            if not object_name:
                raise ValueError(f"parent object required for field {api_name or element.get('name') or 'unnamed'}")
            field_name = api_name.rsplit(".", 1)[-1]
            if field_name:
                result.append({"object": object_name, "writtenFields": [field_name], "operation": "update"})
            continue
        fields = delta.get("written_fields", delta.get("writtenFields", []))
        if isinstance(fields, str):
            fields = [fields]
        if not isinstance(fields, (list, tuple)):
            raise ValueError("written_fields must be API-name strings or {apiName} objects")
        fields = [field if isinstance(field, str) else
                  (f"{field['object']}.{field['apiName']}" if field.get("object") else field["apiName"])
                  if isinstance(field, dict) and isinstance(field.get("apiName"), str)
                  and (not field.get("object") or isinstance(field.get("object"), str)) else None for field in fields]
        if any(not field for field in fields):
            raise ValueError("written_fields must be API-name strings or {apiName} objects")
        if delta.get("phase") is not None and not isinstance(delta["phase"], str):
            raise ValueError("phase must be a string")
        object_name = (delta.get("trigger_object") or element.get("trigger_object") or element.get("triggerObject")
                       or field_object(element))
        if any("." not in field for field in fields) and not object_name:
            raise ValueError("written fields require a trigger object")
        created_objects = set(delta.get("created_objects") or []) | creates_by_id.get(element.get("nodeId"), set())
        created_fields = delta.get("created_fields") or {}
        host_active = str(element.get("active", "true")).lower() in {"true", "1"}
        current = {(f"{field_object(edge) or object_name}.{edge.get('apiName')}"
                    if "." not in str(edge.get("apiName") or "") else edge.get("apiName")) for edge in write_edges
                   if host_active and edge.get("inputNodeId") == element.get("nodeId")
                   and normalize_type(edge) == "Field"
                   and str(edge.get("write")).lower() in {"true", "1"}
                   and str(edge.get("active") or "true").lower() in {"true", "1"}}
        baseline = row if "existing_phase" in row else element
        current_phase = (baseline["existing_phase"] if "existing_phase" in baseline
                         else element.get("phase") or element.get("triggerType")
                         or ("ProcessBuilder" if kind == "Process Builder Workflow" else None))
        starts_on_save = ("existing_phase" in baseline and current_phase is None
                          and bool(save_phases(delta.get("phase"))))
        current_object = (element.get("trigger_object") or element.get("triggerObject") or field_object(element))
        current_events = element.get("events") or element.get("recordTriggerType")
        moved = (bool(current_phase and delta.get("phase") and delta["phase"] != current_phase)
                 or starts_on_save
                 or bool(current_object and delta.get("trigger_object") and delta["trigger_object"] != current_object)
                 or bool(current_events and delta.get("events") and _events(delta["events"]) != _events(current_events)))
        extended = str(row.get("mode") or delta.get("mode") or change_set.get("mode") or "").casefold() in {
            "extend", "extended", "widen", "widened"}
        qualified = [field if "." in field else f"{object_name}.{field}" for field in fields]
        added = list(dict.fromkeys(fields if moved or extended or row.get("action") == "create" else
                                   [field for field, full in zip(fields, qualified) if full not in current]))
        added = [field for field in added if (field if "." in field else f"{object_name}.{field}") not in proposed | formulas]
        grouped = {}
        for field in added:
            target_object, separator, field_name = field.partition(".")
            target_object = target_object if separator else object_name
            field_name = field_name if separator else field
            operation = "update"
            names = grouped.setdefault((target_object, operation), [])
            if field_name not in names:
                names.append(field_name)
        for (target_object, operation), names in grouped.items():
            result.append({"object": target_object, "writtenFields": names, "operation": operation})
        for created_object in sorted(created_objects):
            names = [_api_name(field).rsplit(".", 1)[-1] for field in created_fields.get(created_object, [])
                     if (_api_name(field) if "." in _api_name(field) else f"{created_object}.{_api_name(field)}") not in proposed | formulas]
            result.append({"object": created_object, "writtenFields": list(dict.fromkeys(names)), "operation": "insert"})
    unique = {}
    for item in result:
        fields = unique.setdefault((item["object"], item["operation"]), [])
        fields.extend(field for field in item["writtenFields"] if field not in fields)
    return [{"object": object_name, "writtenFields": fields, "operation": operation, "estimatedVolume": 1000}
            for (object_name, operation), fields in unique.items()] + [
                {"object": name.split(".", 1)[0], "writtenFields": [name.split(".", 1)[1]],
                 "status": "not checked: proposed field"} for name in sorted(proposed)] + [
                {"object": name.split(".", 1)[0], "writtenFields": [name.split(".", 1)[1]],
                 "status": "not a save: formula field"} for name in sorted(formulas)]


def run_targets(targets, call):
    """Give each target an independent server budget and retain every result."""
    output = []
    for target in targets:
        if target.get("status") in {"not checked: proposed field", "not a save: formula field"}:
            output.append(target)
            continue
        request = {"targets": [{key: value for key, value in target.items() if value is not None}]}
        output.append(call(request))
    return output


def _rows(root, name):
    path = root / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def digest(bundle, *, status="complete", touched_fields=(), change_set=None):
    roots = [Path(item) for item in bundle] if isinstance(bundle, (list, tuple)) else [Path(bundle)]
    partial = status == "partial"
    reasons = set()
    groups = {"field-matched": [], "Apex assumed": [], "fires on every save": [],
              "validation rule": [], "assignment rule": [], "referenced, not save-triggered": []}
    delayed_writes = []
    next_hops = Counter()
    trigger_checks = []
    locks = []
    changed = (change_set or {}).get("elements", [])
    deleted = [row.get("element") or {} for row in changed if row.get("action") == "delete"]
    deleted_ids = {row.get("nodeId") for row in deleted}
    deleted_names = {row[key] for row in deleted for key in ("name", "apiName") if row.get(key)}
    related_objects = set()
    for item in changed:
        if item.get("action") not in {"create", "update"}:
            continue
        delta = item.get("delta") or {}
        writes = delta.get("written_fields") or delta.get("writtenFields") or []
        if isinstance(writes, str):
            writes = [writes]
        related_objects.update(str(field).split(".", 1)[0] for field in writes if "." in str(field))
        if any(str(field).endswith(".WhatId") for field in writes):
            related_objects.add(delta.get("trigger_object") or delta.get("triggerObject"))
    related_objects.discard(None)
    for root in roots:
        manifest_path = root / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        coverage_path = root / "coverage.json"
        coverage = (manifest.get("coverage") or {}) if manifest_path.exists() else (
            json.loads(coverage_path.read_text(encoding="utf-8")) if coverage_path.exists() else {})
        partial = partial or manifest.get("status") == "partial" or coverage.get("absenceIsEvidence") is not True
        reasons.update(reason for branch in coverage.get("incompleteBranches", []) for reason in branch.get("stopReasons", []))
        variant_fields = {}
        response_path = root / "response.json"
        if response_path.exists():
            response = json.loads(response_path.read_text(encoding="utf-8"))
            for target in response.get("targets", []):
                for chain in target.get("fireChain", []):
                    for digest_row in chain.get("digest", []):
                        entity = (digest_row.get("entity") or {}).get("apiName")
                        for variant in digest_row.get("variants", []):
                            automation = (variant.get("firingAutomation") or {}).get("apiName")
                            fields = [field.get("apiName") if isinstance(field, dict) else field
                                      for field in (variant.get("triggerFields") or [])]
                            variant_fields.setdefault((automation, entity), set()).update(field for field in fields if field)
            for (automation, entity), fields in variant_fields.items():
                if automation and automation not in deleted_names and fields & set(touched_fields):
                    trigger_checks.append(automation)
        for row in _rows(root, "automations.csv"):
            if str(row.get("active")).lower() not in ("true", "1"):
                continue
            if row.get("nodeId") in deleted_ids or row.get("name") in deleted_names or row.get("apiName") in deleted_names:
                continue
            kind = str(normalize_type(row) or row.get("kind") or "").lower()
            mechanism = str(row.get("mechanismFamily") or "").lower()
            save_triggered = (kind in {"apex trigger", "apextrigger", "trigger", "process builder workflow", "workflow rule"}
                              or mechanism in {"apex_trigger", "record_triggered_flow", "process_builder", "workflow_rule"}
                              or (kind == "flow" and any(phase in str(row.get("triggerType") or row.get("phase") or "").lower()
                                                        for phase in ("before", "after"))))
            if "validation" in kind:
                group = "validation rule"
            elif "assignment" in kind:
                group = "assignment rule"
            elif kind in {"apex class", "apexclass"} or (kind == "flow" and not save_triggered):
                group = "referenced, not save-triggered"
            elif str(row.get("matchedFields") or "").strip():
                group = "field-matched"
            elif mechanism == "apex_trigger" and str(row.get("partialReadsAssumed") or "").lower() in ("true", "1"):
                group = "Apex assumed"
            elif save_triggered:
                group = "fires on every save"
            else:
                group = "referenced, not save-triggered"
            name = row.get("name") or row.get("apiName") or "unnamed"
            groups[group].append(name)
            delayed = (row.get("timeTriggeredWrites") or "").split()
            if delayed:
                delayed_writes.append(
                    f"delayed writes (reported only, outside the transaction): {row.get('target') or 'unknown target'} / {name}: "
                    + ", ".join(delayed))
        for row in _rows(root, "fire-chain-digest.csv"):
            if row.get("firingAutomation") in deleted_names:
                continue
            if str(row.get("minDepth") or "") == "1" and row.get("entityApiName"):
                next_hops[row["entityApiName"]] += 1
        for row in _rows(root, "lock-rows.csv"):
            consequence = str(row.get("consequence") or "").strip().lower()
            if consequence not in {"locked", "conditional"}:
                continue
            verb = "locks" if consequence == "locked" else "may lock"
            possible = (row.get("parentObjects") or "").split()
            selected = [name for name in possible if name in related_objects and name != row.get("target")]
            if not selected and len(possible) == 1:
                selected = possible
            remainder = len(possible) - len(selected)
            label = ", ".join(selected) if selected else "record"
            extra = f" ({remainder} other possible object{'s' if remainder != 1 else ''})" if remainder else ""
            locks.append(f"saving {row.get('target') or 'a record'} {verb} the related {label}{extra}")
    lines = ["partial: " + (", ".join(sorted(reasons)) or "coverage incomplete") if partial else "complete"]
    for group, names in groups.items():
        lines.append(f"{group}: {', '.join(names) if names else 'none'}")
    lines.extend(dict.fromkeys(delayed_writes))
    if next_hops:
        ranked = sorted(next_hops.items(), key=lambda item: (-item[1], item[0]))
        summary = [f"{name} ({count} {'path' if count == 1 else 'paths'})" for name, count in ranked[:5]]
        if len(ranked) > 5:
            summary.append(f"{len(ranked) - 5} more objects")
        lines.append("next hop: " + ", ".join(summary))
    else:
        lines.append("next hop: none reported")
    lines.append(f"trigger-field check: {len(set(trigger_checks))} downstream automation{'s' if len(set(trigger_checks)) != 1 else ''} read{'s' if len(set(trigger_checks)) == 1 else ''} changed fields: {', '.join(sorted(set(trigger_checks)))}"
                 if trigger_checks else "trigger-field check: no matching trigger fields reported")
    lines.extend(dict.fromkeys(locks))
    return lines


if __name__ == "__main__":
    from cli_common import main
    raise SystemExit(main("fire_chain"))
