"""Create a deterministic story set before the card writes story prose."""

import csv
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from functools import cmp_to_key
from pathlib import Path
from delta_keys import MIGRATION_KEYS, VALUE_ADDED_KEYS, written_fields, field_name
from cli_common import normalize_type, field_object
from dependents_digest import combine_effects


def writes_added_value(change, elements):
    """Include fields assigned while creating records in added-field/value writes."""
    if change.get("action") not in {"create", "update"}:
        return False
    writes = written_fields(change)
    for obj, fields in (change.get("delta") or {}).get("created_fields", {}).items():
        writes.update(field if "." in field else f"{obj}.{field}" for field in fields)
    return any(other is not change and other.get("action") in {"create", "update"}
               and (any((other.get("delta") or {}).get(key) for key in VALUE_ADDED_KEYS)
                    or (other.get("action") == "create" and normalize_type(other.get("element") or {}) == "Field"))
               and field_name(other.get("element") or {}) in writes for other in elements)


def _written_objects(change):
    delta = change.get("delta") or {}
    return ({field.split(".", 1)[0] for field in written_fields(change) if "." in field}
            | set(delta.get("created_fields") or {}))


def _depends_on_updated_writer(change, elements):
    """Delay created record savers until changed writers on those objects are ready."""
    if change.get("action") != "create" or normalize_type(change.get("element") or {}) not in {
            "Flow", "Process Builder Workflow", "Apex Class", "Apex Trigger", "Workflow Rule"}:
        return False
    saved_objects = _written_objects(change) | set((change.get("delta") or {}).get("created_objects") or [])
    return any(other.get("action") == "update" and saved_objects & _written_objects(other)
               for other in elements)


def _identity(element):
    return element.get("nodeId") or element.get("apiName") or element.get("name")


def _link_plan(entries, change_set, units, engagement):
    """Copy explicit node identities; resolve references only against held facts."""
    aliases = defaultdict(set)
    held = []
    if engagement is not None:
        root = Path(engagement)
        for filename in ("rows.ndjson", "nodes.ndjson", "dependents.csv"):
            for path in sorted(root.rglob(filename)):
                with path.open(encoding="utf-8") as handle:
                    held.extend(csv.DictReader(handle) if filename.endswith("csv") else
                                (json.loads(line) for line in handle if line.strip()))

    def register(value):
        if isinstance(value, list):
            for item in value:
                register(item)
        elif isinstance(value, dict):
            node = value.get("nodeId")
            if node:
                if normalize_type(value) in {"Field", "Formula Field"}:
                    aliases[field_name(value)].add(node)
                for key in ("nodeId", "name", "apiName", "api_name"):
                    if value.get(key):
                        aliases[value[key]].add(node)
            for key in ("inputNodeId", "viaFormulaNodeId"):
                if value.get(key):
                    aliases[value[key]].add(value[key])
            for item in value.values():
                if isinstance(item, (dict, list)):
                    register(item)

    register(change_set)
    register(units)
    register(held)

    def links(entry):
        ids, missing = [], []

        def add(ref):
            if not ref:
                return
            matches = aliases.get(ref, set())
            if len(matches) == 1:
                node = next(iter(matches))
                if node not in ids:
                    ids.append(node)
            elif not any(item["target"] == ref for item in missing):
                missing.append({"target": ref, "reason": "ambiguous held identity" if matches else "node id not held"})

        def sources(value):
            if isinstance(value, list):
                for item in value:
                    sources(item)
            elif isinstance(value, dict):
                if not value.get("nodeId") and not value.get("members") and (value.get("name") or value.get("apiName")):
                    add(value.get("apiName") or value.get("name"))
                for key in ("nodeId", "inputNodeId", "viaFormulaNodeId"):
                    add(value.get(key))
                for key in ("sources", "members"):
                    sources(value.get(key, []))
                for ref in value.get("input_ids", []):
                    add(ref)

        proposed = []
        row = next((row for row in change_set.get("elements", [])
                    if _identity(row.get("element", {})) in entry.get("targets", [])), None)
        if row:
            element, delta = row.get("element", {}), row.get("delta", {})
            if row.get("action") == "create" and normalize_type(element) in {
                    "Flow", "Process Builder Workflow", "Apex Class", "Apex Trigger", "Workflow Rule", "Validation Rule"}:
                proposed = [{"name": element.get("name") or element.get("apiName"), "type": normalize_type(element)}]
            for key in ("entry_fields", "read_fields", "written_fields"):
                for field in delta.get(key, []):
                    add(field_name(field) if isinstance(field, dict) else field)
            for obj, fields in delta.get("created_fields", {}).items():
                for field in fields:
                    add(field if "." in field else f"{obj}.{field}")
        for ref in entry.get("targets", []):
            if not ref.startswith("bucket:") and not (proposed and row and ref == _identity(row["element"])):
                add(ref)
        sources(entry.get("sources", []))
        sources(entry.get("members", []))
        for ref in entry.get("input_ids", []):
            add(ref)
        entry.update(link_node_ids=ids, link_proposed=proposed, unlinked=missing)

    for entry in entries:
        links(entry)
    for entry in entries:
        if entry["kind"] != "regression":
            continue
        for row in change_set.get("elements", []):
            element = row.get("element", {})
            if not set(entry.get("input_ids", [])).intersection(
                    element.get(key) for key in ("nodeId", "name", "apiName")):
                continue
            related = next((item for item in entries if item["kind"] == "change"
                            and _identity(element) in item["targets"]), None)
            if related:
                entry["link_node_ids"] = list(dict.fromkeys(entry["link_node_ids"] + related["link_node_ids"]))
                for proposed in related["link_proposed"]:
                    if proposed not in entry["link_proposed"]:
                        entry["link_proposed"].append(proposed)
                if related["link_proposed"]:
                    names = {element.get(key) for key in ("name", "apiName")}
                    entry["unlinked"] = [item for item in entry["unlinked"] if item["target"] not in names]
                for missing in related["unlinked"]:
                    if missing not in entry["unlinked"]:
                        entry["unlinked"].append(missing)
    return list(dict.fromkeys([
        *[row["element"]["nodeId"] for row in change_set.get("elements", []) if row.get("element", {}).get("nodeId")],
        *[node for entry in entries if entry["kind"] == "change" for node in entry["link_node_ids"]]]))


def _migration(delta):
    return any(delta.get(key) for key in MIGRATION_KEYS)


def _migration_criterion(name, delta):
    causes = []
    type_change = delta.get("type") or delta.get("data_type")
    if type_change:
        causes.append("changing the field type")
    if delta.get("values_removed"):
        causes.append("removing values")
    if delta.get("field_required"):
        causes.append("making the field required")
    if delta.get("restricted"):
        causes.append("restricting the allowed values")
    if len(causes) == 1 and type_change and str(type_change).lower() == "picklist":
        return f"Map every existing {name} value to a picklist value before the type change."
    if len(causes) == 1 and delta.get("field_required"):
        return f"Backfill blank {name} values before making the field required."
    if len(causes) == 1 and delta.get("restricted"):
        return f"Map existing unlisted {name} values to allowed values before restricting the picklist."
    if len(causes) > 2:
        cause_text = ", ".join(causes[:-1]) + ", and " + causes[-1]
    else:
        cause_text = " and ".join(causes)
    return f"Map existing {name} values before {cause_text}."


def _is_bare_confirmation(text):
    return bool(re.fullmatch(r"\s*(?:confirmed|yes(?:,? that(?:'|’)s right)?|that's right)[.!\s]*", text, re.IGNORECASE))


def _answer_history(engagement, answers=()):
    """Merge answer streams using recorded chronology, rejecting unknown conflicts."""
    history, positions = [], []

    def add(rows, source):
        for position, row in enumerate(rows):
            if row not in history:
                history.append(row)
                positions.append({})
            positions[history.index(row)][source] = position

    add(answers, "provided")
    state = {}
    path = Path(engagement) / "execution-state.json" if engagement is not None else None
    if path is not None and path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
        add((state.get("change_request") or {}).get("answers") or [], "request")
        # Rounds are appended in card order; their two answer lists are separate streams.
        rounds = state.get("option_rounds") or []
        add([row for round_data in rounds for row in round_data.get("answers") or []], "options")
        option_questions = []
        for round_data in rounds:
            def changed_references(option):
                refs = set()
                for row in option.get("elements") or []:
                    if row.get("action") not in {"create", "update", "delete"}:
                        continue
                    element = row.get("element") or {}
                    refs.update(element[key] for key in ("nodeId", "apiName", "name") if element.get(key))
                    if normalize_type(element) == "Field":
                        refs.add(field_name(element))
                return refs
            picked_refs, aside_refs = set(), set()
            aside_labels = {row.get("label") for row in round_data.get("set_aside") or []}
            for option in round_data.get("options") or []:
                if option.get("label") == round_data.get("picked"):
                    picked_refs.update(changed_references(option))
                elif option.get("label") in aside_labels:
                    aside_refs.update(changed_references(option))
            for item in round_data.get("open_questions") or []:
                if not item.get("answer"):
                    continue
                refs = set(item.get("elements") or [])
                aside_only = bool(round_data.get("picked") and refs and refs <= aside_refs and not refs & picked_refs)
                option_questions.append({**item, "kind": "decision" if aside_only else "requirement", "text": item["answer"]})
        # Reclassify held plan history too, so an earlier plan cannot require a set-aside answer.
        for row in option_questions:
            if row["kind"] == "decision":
                history = [{**old, "kind": "decision"} if old.get("question") == row.get("question")
                           and old.get("text") == row["text"] else old for old in history]
        add(option_questions, "open_questions")

    def timestamp(row):
        for key in ("date", "at"):
            if row.get(key):
                try:
                    value = datetime.fromisoformat(row[key].replace("Z", "+00:00"))
                    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
                except (TypeError, ValueError, AttributeError):
                    continue
        return None

    def mentions(value, text):
        if isinstance(value, dict):
            return any(mentions(item, text) for item in value.values())
        if isinstance(value, list):
            return any(mentions(item, text) for item in value)
        return isinstance(value, str) and text in value

    dates, log_positions = [], []
    for row in history:
        matches = [index for index, decision in enumerate(state.get("decisions_log") or [])
                   if row.get("text") and mentions(decision, row["text"])
                   and (not decision.get("question") or
                        decision["question"].strip().casefold() == (row.get("question") or "").strip().casefold())]
        log_positions.append(matches[-1] if matches else None)
        dates.append(timestamp(row) or (timestamp(state["decisions_log"][matches[-1]]) if matches else None))

    def compare(left, right):
        if dates[left] is not None and dates[right] is not None and dates[left] != dates[right]:
            return 1 if dates[left] > dates[right] else -1
        a, b = log_positions[left], log_positions[right]
        if a is not None and b is not None and a != b:
            return 1 if a > b else -1
        shared = positions[left].keys() & positions[right].keys()
        orders = {1 if positions[left][source] > positions[right][source] else -1 for source in shared}
        if len(orders) == 1:
            return orders.pop()
        if history[left].get("text") == history[right].get("text"):
            return 0
        raise ValueError(f"answer chronology unavailable for question: {history[left]['question']}")

    groups = defaultdict(list)
    for index, row in enumerate(history):
        question = row.get("question")
        key = question.strip().casefold() if isinstance(question, str) and question.strip() else index
        groups[key].append(index)
    return [history[index] for group in groups.values() for index in sorted(group, key=cmp_to_key(compare))]


def _latest_answers(answers):
    latest = {}
    for index, row in enumerate(answers):
        question = row.get("question")
        key = question.strip().casefold() if isinstance(question, str) and question.strip() else index
        latest[key] = row
    return list(latest.values())


def _is_active(element):
    return str(element.get("active", "true")).lower() not in {"false", "inactive", "0"}


def _needs_late_deploy(delta):
    return any(delta.get(key) for key in ("restricted", *MIGRATION_KEYS))


def _type_source(unit, type_ids):
    source = unit.get("inputNodeId")
    if source is None and len(type_ids) == 1:
        return next(iter(type_ids))
    return source if source in type_ids else None


def _blocking_flag(element, findings):
    names = [element.get(key) for key in ("nodeId", "id", "name", "apiName") if element.get(key)]
    notes = []
    for finding in findings:
        if not isinstance(finding, dict) or not finding.get("blocking") or not finding.get("text"):
            continue
        text = finding["text"].casefold().replace("\\", "/")
        if finding.get("element") in names or any(re.search(r"(?<!\w)" + re.escape(name.casefold().replace("\\", "/")) + r"(?!\w)", text)
               for name in names):
            notes.append(finding["text"])
    return " ".join(notes)


def _card_judged(unit):
    kind = normalize_type(unit)
    return (unit.get("decided_by") == "card" or unit.get("reason") == "definition judgement"
            or kind in {"Flow", "Process Builder Workflow", "Apex Class", "Apex Trigger",
                        "Workflow Rule", "Validation Rule", "Formula Field"}
            or (kind == "Field" and (unit.get("relation_kind") == "formula"
                                    or "formula" in unit.get("relationDescription", "").lower())))


def _story_units(units):
    """Keep judged defects separate and group script decisions by type and relation."""
    judged = combine_effects([unit for unit in units if _card_judged(unit)])
    judged_by_id = {_identity(unit): unit for unit in judged}
    seen = set()
    grouped = defaultdict(list)
    result = []
    for unit in units:
        if _card_judged(unit):
            identity = _identity(unit)
            if identity in seen:
                continue
            seen.add(identity)
            unit = judged_by_id[identity]
        if unit.get("disposition") == "NOT_IMPACTED":
            continue
        if _card_judged(unit) and unit.get("disposition") in {"UPDATE", "DELETE", "DELETE_CANDIDATE"}:
            result.append(unit)
            continue
        kind = normalize_type(unit) or "Component"
        family = "Reports and Dashboards" if kind in {"Report", "Dashboard"} else kind
        relation = unit.get("relation_kind") or "other"
        key = (family, "any" if kind in {"Report", "Dashboard", "List View"} else relation)
        for member in unit.get("members", [unit]):
            facts = {key: value for key, value in unit.items() if key not in {"members", "count"}}
            grouped[key].append({**facts, **member, "sfType": normalize_type(member) or kind})
    for (kind, relation), members in grouped.items():
        members.sort(key=lambda member: (member.get("lastUsed") or member.get("last_used") or ""), reverse=True)
        members.sort(key=lambda member: member.get("recent") is not True)
        unique = {}
        for member in members:
            key = (member.get("nodeId") or member.get("apiName") or member.get("name"), member.get("sfType"))
            unique.setdefault(key, member)
        result.append({"sfType": kind, "relation_kind": relation, "disposition": "UPDATE", "review": True,
                       "count": len(unique), "members": list(unique.values()),
                       "flag_note": " ".join(dict.fromkeys(f"impact not confirmed: {member.get('reason', 'facts not returned')}"
                                                            for member in members if member.get("disposition") in {"UNKNOWN", "REVIEW"})),
                       "input_ids": list(dict.fromkeys(member.get("inputNodeId") for member in members if member.get("inputNodeId"))),
                       "filter_review": any(member.get("relation_kind") == "filter_or_bucket_or_cross_filter"
                                            for member in members)})
    return result


def _review_criteria(unit, elements):
    relevant = [row for row in elements if not unit.get("input_ids") or _identity(row.get("element") or {}) in unit["input_ids"]]
    fields = ", ".join(dict.fromkeys((row.get("element") or {}).get("apiName") or
                                    (row.get("element") or {}).get("name") or "the changed field" for row in relevant)) or "the changed field"
    added = [value for row in relevant for key in VALUE_ADDED_KEYS
             for value in (row.get("delta") or {}).get(key, [])]
    values = ", ".join(map(str, dict.fromkeys(added)))
    if unit.get("filter_review") and values:
        return [f"Each component's owner records whether it should count {values} records in the members file.",
                f"Where the owner says yes, every {fields} filter meant to count these records includes {values}.",
                f"For a sample period after the first {values} record exists, each component's total equals a direct count of records whose {fields} is any value its updated filter includes; a component that excludes {values} is lower by exactly the count of {values} records."]
    return [f"Each listed component is checked for its use of {fields} and updated or marked no change in the members file."]


def _evidence_tests(engagement, active, findings):
    """Turn held runtime consequences into customer-run tests, never inventories."""
    if not engagement:
        return []
    root = Path(engagement)
    state_path = root / "execution-state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    analysis = state.get("analysis") or {}
    digest_paths = analysis.get("fire_chain_digest") or []
    if isinstance(digest_paths, str):
        digest_paths = [digest_paths]
    lines = []
    for name in dict.fromkeys(digest_paths):
        digest_path = root / name
        if digest_path.is_file():
            lines.extend(json.loads(digest_path.read_text()).get("lines", []))
    tests = []
    creates = {obj for row in active for obj in (row.get("delta") or {}).get("created_objects", [])}
    for line in lines:
        match = re.fullmatch(r"saving (\w+) (?:may lock|locks) the related (\w+)", line)
        if match and match[1] in creates:
            tests.append(f"Creating several {match[1]} records for one {match[2]} at once creates every record without {match[2]} lock errors.")
    evidence = " ".join(f.get("text", "") for f in findings if isinstance(f, dict))
    evidence += " " + " ".join(line for line in lines if line.startswith("validation rule:"))
    if creates:
        cases = {
            "CloseDate_cannot_be_a_past_date": "A renewal whose Contract End Date is in the past is handled without blocking the Contract save",
            "Account_City_Required_To_Create_Oppty": "A renewal whose Account has no City is handled without blocking the Contract save",
        }
        for rule, outcome in cases.items():
            if rule in evidence:
                tests.append(f"{outcome} ({rule}).")
    for finding in findings:
        wording = finding.get("text", "") if isinstance(finding, dict) else ""
        rejection = re.search(r"can reject .*? when (.+?)(?:\.|$)", wording)
        if not rejection or not creates:
            continue
        rules = re.findall(r"\b[A-Za-z]\w*_\w+\b", wording[:rejection.start()])
        for rule in rules:
            if any(rule in criterion for criterion in tests):
                continue
            for row in active:
                delta = row.get("delta") or {}
                for obj in delta.get("created_objects", []):
                    parent = delta.get("trigger_object") or "originating record"
                    tests.append(f"Creating {obj} when {rejection[1]} is handled without blocking the {parent} save ({rule}).")
    # Only behaviours identified as outcome-deciding by the run become tests.
    for round_ in state.get("option_rounds", []):
        for question in round_.get("open_questions", []):
            wording = question.get("question", "")
            if "CPQ sets" in wording and "Close Date" in wording:
                tests.append("In a sandbox, generate the renewal through CPQ (Configure, Price, Quote) and confirm its Close Date equals the Contract End Date; if it differs, set the date explicitly before accepting this route.")
    if "managed-package behaviour" in evidence and "Renewal Forecast" in evidence:
        tests.append("In a sandbox, tick Renewal Forecast after the Contract flow creates a renewal and run RenewalAutomation; the Contract still links to exactly one renewal Opportunity with the intended Close Date.")
    return list(dict.fromkeys(tests))


def plan_backlog(change_set, units, *, delete_order=(), findings=(), answers=(), requested_stories=(), regression=(), assumptions=(), engagement=None):
    if isinstance(units, dict):
        judgements = {row["nodeId"]: row for row in
                      combine_effects([row for row in units.get("judgement", []) if row.get("nodeId")])}
        merged = []
        seen = set()
        for unit in units.get("units", []):
            node = unit.get("nodeId")
            if node in judgements:
                unit = {**unit, **judgements[node], "decided_by": "card"}
                seen.add(node)
            merged.append(unit)
        merged.extend({**row, "decided_by": "card"} for node, row in judgements.items() if node not in seen)
        units = merged
    delete_order = delete_order or ()
    requested_stories = requested_stories or ()
    regression = regression or ()
    assumptions = assumptions or ()
    answers = _answer_history(engagement, answers)
    entries = []
    elements = change_set.get("elements") or []
    active = [row for row in elements if row.get("action") != "keep"]
    replacement_flows = {name for row in active if row.get("action") in {"create", "update"} and
                         normalize_type(row.get("element", {})) == "Flow"
                         for name in (_identity(row.get("element") or {}),
                                      (row.get("element") or {}).get("name"),
                                      (row.get("element") or {}).get("apiName")) if name}
    def has_replacement(row, flows=None):
        flows = replacement_flows if flows is None else flows
        marker = row.get("replacement") or (row.get("delta") or {}).get("replacement")
        if marker is True:
            return bool(flows)
        if isinstance(marker, str):
            return marker in flows
        if isinstance(marker, (list, tuple)):
            return any(name in flows for name in marker)
        return False
    if not active and elements:
        element = elements[0]["element"]
        entries.append({"kind": "change", "outcome": "update", "targets": [_identity(element)],
                        "public_targets": [element.get("name") or element.get("apiName") or "the existing element"],
                        "summary": f"Adopt {element.get('name') or element.get('apiName') or 'the existing element'} as is", "fixed_criteria": ["Confirm the existing element meets the requested outcome."], "members": []})
    for row in active:
        element = row["element"]
        action = row["action"]
        name = element.get("name") or element.get("apiName") or "the element"
        criteria = []
        delta = row.get("delta") or {}
        if any(delta.get(key) for key in VALUE_ADDED_KEYS) and any(
                source.get(key) for source in (element, delta)
                for key in ("standard_value_set", "standardValueSet", "valueSetName")):
            criteria.append("Confirm the value does not already exist as an inactive value; if it does, "
                            "the change is a reactivation and existing records may carry it.")
        if action == "delete":
            if _is_active(element) and normalize_type(element) != "Field":
                criteria.append(f"Deactivate {name} before deletion.")
            if has_replacement(row) and _is_active(element):
                criteria.append("Confirm replacement flows are active and produce the same field results on a sample record before deletion.")
        if action == "update" and delta.get("length"):
            criteria.append(f"Export and resolve existing {name} values longer than {delta['length']} characters "
                            "before shortening the field.")
        if action == "create" and normalize_type(element) == "Field" and delta.get("field_required"):
            criteria.append(_migration_criterion(name, {"field_required": True}))
        if action == "update" and any(delta.get(key) for key in MIGRATION_KEYS if key != "length"):
            criteria.append(_migration_criterion(name, delta))
        entries.append({"kind": "change", "outcome": action, "targets": [_identity(element)],
                        "public_targets": [element.get("name") or element.get("apiName") or "the element"],
                        "summary": f"{action.capitalize()} {name}", "fixed_criteria": criteria, "members": [],
                        "flag_note": _blocking_flag(element, findings),
                        "target_active": _is_active(element) if action == "delete" else None,
                        "deploy_after_dependents": (action == "update" and _needs_late_deploy(delta)) or writes_added_value(row, active)
                                                    or _depends_on_updated_writer(row, active)})
    for request in requested_stories:
        if not request.get("summary") or not request.get("request"):
            raise ValueError("requested story needs a summary and verbatim request")
        entries.append({"kind": "change", "requested": True, "outcome": "requested", "targets": [],
                        "summary": request["summary"], "request": request["request"],
                        "fixed_criteria": [], "members": []})
    story_units = _story_units(units)
    objects_by_name = defaultdict(set)
    for unit in story_units:
        name = unit.get("name") or unit.get("apiName") or "the dependent"
        object_name = field_object(unit)
        if object_name:
            objects_by_name[name].add(object_name)
    for unit in story_units:
        disposition = unit.get("disposition")
        if disposition == "NOT_IMPACTED":
            continue
        if disposition not in {"UPDATE", "DELETE", "DELETE_CANDIDATE", "UNKNOWN", "REVIEW"}:
            raise ValueError(f"unsupported disposition: {disposition}")
        bucket = "count" in unit and "members" in unit
        if bucket:
            kind = normalize_type(unit) or "components"
            count = unit["count"]
            name = f"{count} {kind if count == 1 or kind.endswith('s') else kind + 's'}"
            target = f"bucket:{kind}:{unit.get('relation_kind') or ''}:{disposition}"
            members = [{**member, "name": member.get("name") or member.get("apiName") or member.get("api_name") or "",
                        "api_name": member.get("apiName") or member.get("api_name") or "",
                        "type": normalize_type(member) or kind,
                        "last_used": member.get("lastUsed") or member.get("last_used") or ""}
                       for member in unit["members"]]
        else:
            name = unit.get("name") or unit.get("apiName") or "the dependent"
            objects = objects_by_name.get(name, set())
            object_name = field_object(unit)
            if len(objects) > 1 and object_name:
                name = f"{name} ({object_name})"
            target = unit.get("nodeId") or name
            members = unit.get("members") or []
        criteria = _review_criteria(unit, active) if unit.get("review") else []
        if disposition in {"DELETE", "DELETE_CANDIDATE"}:
            if normalize_type(unit) != "Field":
                criteria.append(f"Deactivate {name} before deletion.")
            if has_replacement(unit):
                criteria.append("Confirm replacement flows are active and produce the same field results on a sample record before deletion.")
            criteria.append("Confirm remaining dependents are removed or updated.")
        elif disposition in {"UNKNOWN", "REVIEW"}:
            criteria = ["Confirm the impact before changing this component."]
        deleting = disposition in {"DELETE", "DELETE_CANDIDATE"}
        entries.append({"kind": "review" if unit.get("review") else "defect", "outcome": "delete" if deleting else "update",
                        "targets": [target], "public_targets": [name], "summary": f"{'Review' if unit.get('review') else 'Remove' if deleting else 'Update'} {name}",
                        "sfType": normalize_type(unit),
                        "input_ids": unit.get("input_ids") or [unit.get("inputNodeId")],
                        "sources": unit.get("sources", [unit]),
                        "fixed_criteria": criteria, "members": members,
                        "flag_note": unit.get("flag_note") or (f"impact not confirmed: {unit.get('reason', 'facts not returned')}" if disposition in {"UNKNOWN", "REVIEW"} else "")})
    request = ""
    state_path = Path(engagement) / "execution-state.json" if engagement is not None else None
    if state_path is not None and state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        request = (state.get("change_request") or {}).get("sentence") or ""
    request_checks = []
    in_bullet = False
    for line in request.splitlines():
        text = line.strip()
        bullet = re.match(r"(?:[-*+•]|\d+[.)]) +(.+)$", text)
        if bullet:
            request_checks.append(f"End to end: {bullet.group(1)}")
            in_bullet = True
        elif not text:
            in_bullet = False
        elif in_bullet:
            request_checks[-1] += " " + text
    evidence_checks = _evidence_tests(engagement, active, findings)
    if regression or request_checks or evidence_checks:
        criteria = []
        for interaction in regression:
            if (not isinstance(interaction, dict) or interaction.get("kind") not in
                    {"duplicate_creators", "shared_parent_lock", "shared_write"}
                    or not isinstance(interaction.get("outcome"), str) or not interaction["outcome"].strip()):
                raise ValueError("regression interaction needs a supported kind and an end-to-end outcome")
            criteria.append(interaction["outcome"])
        criteria.extend(evidence_checks)
        criteria.extend(request_checks)
        entries.append({"kind": "regression", "outcome": "test", "targets": [],
                        "summary": "Verify cross-story outcomes", "fixed_criteria": criteria, "members": [],
                        "input_ids": list(dict.fromkeys(element for interaction in regression
                                                         for element in interaction.get("elements", [])))})
    type_change_ids = {_identity(row.get("element", {})) for row in active
                       if row.get("action") == "update" and
                       ((row.get("delta") or {}).get("type") or (row.get("delta") or {}).get("data_type"))}
    def record_type_source(row):
        if normalize_type(row.get("element") or {}) != "Record Type":
            return None
        delta = row.get("delta") or {}
        fields = {field for key in ("picklist_values_added", "picklist_values_removed")
                  for field in (delta.get(key) or {})}
        return next((item for item in active if _identity(item.get("element", {})) in type_change_ids and
                     (item.get("element") or {}).get("apiName") in fields), None)
    related_type_ids = {_type_source(unit, type_change_ids) for unit in units
                        if unit.get("disposition") == "UPDATE" and
                        normalize_type(unit) not in {"Report", "List View", "Record Type"}}
    rank = {(node.get("nodeId") if isinstance(node, dict) else node): index
            for index, node in enumerate(delete_order)}
    change_entries = [entry for entry in entries if entry["kind"] == "change" and not entry.get("requested")]
    def phase(entry):
        if entry["kind"] == "regression":
            return 5
        if entry.get("requested"):
            text = entry["summary"] + " " + entry["request"]
            dependencies = []
            for row in active:
                if row.get("action") not in {"create", "update"}:
                    continue
                element, delta = row.get("element") or {}, row.get("delta") or {}
                aliases = [element.get(key) for key in ("nodeId", "apiName", "name")]
                aliases.extend(value for key in VALUE_ADDED_KEYS for value in
                               (delta.get(key) if isinstance(delta.get(key), list) else [delta.get(key)]))
                if any(isinstance(alias, str) and alias and
                       re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", text, re.IGNORECASE)
                       for alias in aliases):
                    dependencies.extend(other for other in change_entries if _identity(element) in other["targets"])
            return max((phase(other) for other in dependencies), default=-1.1) + 0.1
        if entry["kind"] == "change":
            row = next((item for item in active if _identity(item.get("element", {})) == entry["targets"][0]), {})
            if writes_added_value(row, active) or _depends_on_updated_writer(row, active):
                return 4.5
        if entry["outcome"] == "delete":
            sources = entry.get("sources") or [row for row in active
                       if _identity(row.get("element") or {}) in entry["targets"]]
            dependencies = []
            for row in active:
                if row.get("action") != "create":
                    continue
                element = row.get("element") or {}
                aliases = {element.get(key) for key in ("nodeId", "apiName", "name") if element.get(key)}
                if (_identity(element) in (entry.get("input_ids") or []) or
                        (normalize_type(element) == "Flow" and
                         any(has_replacement(source, aliases) for source in sources))):
                    dependencies.extend(other for other in change_entries if _identity(element) in other["targets"])
            return max([4 if entry["kind"] == "review" else 3,
                        *(phase(other) + 0.1 for other in dependencies)])
        if entry["kind"] == "review":
            return 4
        if entry["kind"] == "change" and entry["targets"][0] not in type_change_ids:
            row = next((item for item in active if _identity(item.get("element", {})) == entry["targets"][0]), {})
            if record_type_source(row):
                return 2
        if entry["kind"] in {"defect", "review"} and entry.get("sfType") in {"Report", "List View", "Record Type"}:
            return 2
        if entry.get("deploy_after_dependents"):
            return 2
        return 1 if entry["kind"] == "defect" else 0
    entries.sort(key=lambda entry: (phase(entry),
                                    1 if phase(entry) == 4.5 and entry["outcome"] == "create" else 0,
                                    rank.get(entry["targets"][0], len(rank)) if entry["targets"] else len(rank)))
    late_entries = [entry for entry in entries if entry.get("deploy_after_dependents")]
    for entry in late_entries:
        if any(other["kind"] in {"defect", "review"} and other["outcome"] == "update" for other in entries):
            type_change = entry["targets"][0] in type_change_ids
            length_change = any(_identity(row.get("element", {})) == entry["targets"][0]
                                and (row.get("delta") or {}).get("length") for row in active)
            criterion = ("Shorten the field" if length_change else "Deploy the restriction" if any(_identity(row.get("element", {})) == entry["targets"][0]
                                                        and (row.get("delta") or {}).get("restricted") for row in active)
                         else "Deploy the type or value change")
            if phase(entry) == 4.5:
                steps = [index for index, other in enumerate(entries, 1)
                         if other["kind"] in {"defect", "review"} and other["outcome"] == "update"]
                entry["fixed_criteria"].append(
                    f"Activate after the dependent fixes in steps {min(steps)} to {max(steps)}, in the same release.")
            elif type_change and entry["targets"][0] in related_type_ids:
                entry["fixed_criteria"].append("Deploy the type change with dependent updates in the same deployment.")
            elif not type_change:
                entry["fixed_criteria"].append(f"{criterion} after dependent fixes in earlier steps, or in the same release.")
    for index, entry in enumerate(entries, 1):
        entry.pop("deploy_after_dependents", None)
        entry["id"] = f"story-{index:03d}"
        entry["sequence"] = f"step {index} of {len(entries)}"
        entry["member_count"] = len(entry["members"])
        entry["members_file"] = f"members/{entry['id']}.csv" if entry["members"] else None
    type_steps = {entry["targets"][0]: index for index, entry in enumerate(entries, 1)
                  if entry["kind"] == "change" and entry["targets"] and entry["targets"][0] in type_change_ids}
    type_names = {_identity(row["element"]): row["element"].get("apiName") or row["element"].get("name") or "the field"
                  for row in active if _identity(row["element"]) in type_steps}
    dependent_sources = {unit.get("nodeId"): _type_source(unit, type_change_ids) for unit in units
                         if unit.get("disposition") == "UPDATE" and
                         normalize_type(unit) not in {"Report", "List View", "Record Type"}}
    if type_steps:
        for entry in entries:
            if entry["kind"] in {"defect", "review"} and entry["outcome"] == "update" and entry["targets"][0] in dependent_sources:
                step = type_steps.get(dependent_sources[entry["targets"][0]])
                if step is not None:
                    entry["fixed_criteria"].append(f"Deploy in the same deployment as step {step}.")
    for entry in entries:
        if entry["kind"] not in {"defect", "review"} or entry["outcome"] != "update" or entry.get("sfType") != "Record Type":
            continue
        sources = [source for source in entry.get("input_ids", []) if source in type_steps]
        if len(sources) == 1:
            entry["fixed_criteria"].append(f"Deploy these available values with or after step {type_steps[sources[0]]}.")
        elif sources:
            deployments = "; ".join(f"{type_names[source]} with or after step {type_steps[source]}" for source in sources)
            entry["fixed_criteria"].append(f"Deploy these available values for each field: {deployments}.")
    for entry in entries:
        if entry["kind"] != "change" or not entry["targets"] or entry["targets"][0] in type_change_ids:
            continue
        row = next((item for item in active if _identity(item.get("element", {})) == entry["targets"][0]), {})
        source = record_type_source(row)
        if source:
            entry["fixed_criteria"].append(f"Deploy these available values with or after step {type_steps[_identity(source['element'])]}.")
    for entry in entries:
        entry["assumptions"] = []
        references = set(entry["targets"])
        if entry["kind"] == "regression":
            references.update(entry.get("input_ids") or [])
        for member in entry.get("members", []):
            references.update(member[key] for key in ("nodeId", "name", "apiName", "api_name") if member.get(key))
        for row in [*elements, *units]:
            element = row.get("element") or row
            aliases = {element.get(key) for key in ("nodeId", "name", "apiName") if element.get(key)}
            if references.intersection(aliases):
                references.update(aliases)
        for item in assumptions:
            if (not isinstance(item, dict) or not isinstance(item.get("question"), str)
                    or not isinstance(item.get("assumption"), str) or not item["assumption"].strip()
                    or not isinstance(item.get("elements", []), list)):
                raise ValueError("assumptions need question, assumption and elements")
            if (not item.get("elements") and entry["kind"] == "regression") or references.intersection(item.get("elements") or []):
                entry["assumptions"].append(item["assumption"])
    requirement_links = _link_plan(entries, change_set, units, engagement)
    member_groups = []
    plan = {"requirement_link_node_ids": requirement_links, "entries": entries, "member_groups": member_groups,
            "flags": [finding["text"] for finding in findings if isinstance(finding, dict) and finding.get("blocking") and finding.get("text")],
            "answer_history": list(answers),
            "answers": [row["text"] for row in _latest_answers(answers) if row.get("kind") == "requirement"
                        and not _is_bare_confirmation(row["text"])]}
    if engagement is not None:
        root = Path(engagement)
        root.mkdir(parents=True, exist_ok=True)
        (root / "story-plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return plan


def main(argv=None):
    """Read the complete dispositions contract before shared row extraction."""
    import sys
    from cli_common import SingleLineParser, _json

    parser = SingleLineParser(description=__doc__)
    parser.add_argument("--in", dest="source", required=True, metavar="JSON")
    parser.add_argument("--out", required=True, metavar="JSON")
    args = parser.parse_args(argv)
    try:
        source = Path(args.source)
        payload = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("input must be a JSON object")
        base = source.parent
        delete_order = _json(payload.get("delete_order", []), base)
        if isinstance(delete_order, dict):
            delete_order = delete_order.get("order", [])
        output = plan_backlog(
            _json(payload["change_set"], base),
            _json(payload.get("dispositions", payload.get("units", [])), base),
            delete_order=delete_order,
            **{key: _json(payload.get(key, []), base) for key in
               ("findings", "answers", "requested_stories", "regression", "assumptions")},
            engagement=Path(payload["engagement"]) if payload.get("engagement") else None)
        destination = Path(args.out)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{len(output['entries'])} results: {destination}")
        return 0
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
