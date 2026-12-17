"""Check card prose and write the draft backlog and uncapped members files."""

import csv
import json
import re
from pathlib import Path
from plan_backlog import _answer_history, _latest_answers, _is_bare_confirmation


def _customer_text(value):
    value = re.sub(r"\bRunner answer, verbatim:\s*", "Answer, verbatim: ", value, flags=re.IGNORECASE)
    value = re.sub(r"\bRunner request, verbatim:\s*", "Request, verbatim: ", value, flags=re.IGNORECASE)
    value = re.sub(r"\bthe runner chose\b", "the selected approach was", value, flags=re.IGNORECASE)
    value = re.sub(r"\brunner(?= requirements\b)", lambda match: "Your" if match[0][0].isupper() else "your",
                   value, flags=re.IGNORECASE)
    return re.sub(r"\brunner\b", lambda match: "You" if match[0][0].isupper() else "you", value, flags=re.IGNORECASE)


def _compact_sources(value, members_file):
    if isinstance(value, list):
        return [_compact_sources(item, members_file) for item in value]
    if isinstance(value, dict):
        return {**{key: _compact_sources(item, members_file) for key, item in value.items() if key != "members"},
                **({"members_file": members_file} if "members" in value else {})}
    return value


def finish_backlog(plan, drafts, engagement, *, requirement=None, units=()):
    entries = plan.get("entries") or []
    if not entries:
        raise ValueError("complete backlog has no plan entries")
    by_id = {story.get("id"): story for story in drafts}
    expected = {entry["id"] for entry in entries}
    if set(by_id) != expected or len(drafts) != len(entries):
        raise ValueError("draft stories do not match the story plan")
    history = _answer_history(engagement, plan.get("answer_history") or [])
    latest = _latest_answers(history)
    current_texts = {row["text"] for row in latest if row.get("text")}
    stale_texts = {row["text"] for row in history if row.get("text")} - current_texts
    latest_by_question = {row["question"].strip().casefold(): row["text"] for row in latest
                          if row.get("question") and row.get("text")}
    replacements = {row["text"]: latest_by_question[row["question"].strip().casefold()]
                    for row in history if row.get("text") in stale_texts and row.get("question")}
    aside_answers = {row["text"] for row in latest if row.get("kind") == "decision"}
    required_answers = [text for text in plan.get("answers", []) if text not in stale_texts and text not in aside_answers]
    for row in latest:
        text = row.get("text")
        if row.get("kind") == "requirement" and text and not _is_bare_confirmation(text) and text not in required_answers:
            required_answers.append(text)
    normalize = lambda text: " ".join(text.split())
    reply_texts = [row["text"] for row in latest if row.get("text")]
    reply_texts.extend(text for text in required_answers if text not in reply_texts)
    normalized_replies = [normalize(text) for text in reply_texts]
    all_quotes = set()
    stories = []
    for entry in entries:
        draft = dict(by_id[entry["id"]])
        for key in ("summary", "description", "problem_statement", "implementation_details"):
            if isinstance(draft.get(key), str):
                draft[key] = _customer_text(draft[key])
        if not draft.get("problem_statement") and draft.get("description"):
            draft["problem_statement"] = next((line.strip() for line in draft["description"].splitlines()
                                                if line.strip() and not line.startswith("Request, verbatim:")), "")
        draft["acceptance_criteria"] = [_customer_text(item) for item in draft.get("acceptance_criteria") or []]
        if (entry.get("outcome") == "delete" and entry.get("target_active") is False
                and re.search(r"\bdeactivate\b", draft.get("summary", ""), re.IGNORECASE)):
            draft["summary"] = entry["summary"]
        if entry.get("kind", "change") in {"change", "adopt"} and not requirement:
            raise ValueError(f"{entry['id']}: change request sentence required for requirement")
        description = draft.get("description", "")
        for request in (requirement, entry.get("request")):
            if request:
                description = description.replace("Request, verbatim: " + request, "")
        description = re.sub(r"(?im)^Request, verbatim:.*(?:\n|$)", "", description)
        lines = []
        quoted = set()
        for line in description.split("\n"):
            matches = list(re.finditer(r"Answer, verbatim:", line))
            if not matches:
                lines.append(line)
                continue
            parts = [line[:matches[0].start()]]
            for index, match in enumerate(matches):
                end = matches[index + 1].start() if index + 1 < len(matches) else len(line)
                text = line[match.end():end]
                answer = text.strip()
                answer = replacements.get(answer, answer)
                if answer in quoted:
                    continue
                normalized = normalize(answer)
                if not normalized or not any(normalized in reply for reply in normalized_replies):
                    raise ValueError(f"{entry['id']}: answer is not a verbatim substring of a requester reply: {answer}")
                all_quotes.add(normalized)
                quoted.add(answer)
                parts.append("Answer, verbatim: " + answer)
                if index + 1 < len(matches):
                    parts.append(text[len(text.rstrip()):])
            if any(parts):
                lines.append("".join(parts))
        description = "\n".join(lines)
        draft.pop("request", None)
        draft["description"] = description
        for assumption in entry.get("assumptions", []):
            line = "Assumes: " + assumption
            if line not in draft.get("description", "").splitlines():
                draft["description"] = draft.get("description", "") + "\n\n" + line
        criteria = draft.get("acceptance_criteria") or []
        if entry.get("kind") == "regression":
            if criteria != entry.get("fixed_criteria") or not criteria:
                raise ValueError(f"{entry['id']}: regression needs exactly the planned interaction and request criteria")
        elif not 3 <= len(criteria) <= 6:
            raise ValueError(f"{entry['id']}: expected 3 to 6 acceptance criteria")
        if any(fixed not in criteria for fixed in entry.get("fixed_criteria", [])):
            raise ValueError(f"{entry['id']}: fixed criterion missing")
        for key in ("summary", "description", "problem_statement", "implementation_details"):
            if not draft.get(key):
                raise ValueError(f"{entry['id']}: {key} missing")
        stories.append({**draft, "kind": entry.get("kind", "change"), "outcome": entry["outcome"], "targets": entry.get("public_targets", []),
                        "link_node_ids": entry.get("link_node_ids", []),
                        "link_proposed": entry.get("link_proposed", []), "unlinked": entry.get("unlinked", []),
                        "input_ids": entry.get("input_ids", []), "sources": _compact_sources(entry.get("sources", []), entry.get("members_file")),
                        "sequence": entry["sequence"], "member_count": entry.get("member_count", 0),
                        "members_file": entry.get("members_file"),
                        "flag_note": entry.get("flag_note") or draft.get("flag_note", ""),
                        **({"requested": True} if entry.get("requested") else {})})
    for answer in required_answers:
        if not any(quote in normalize(answer) for quote in all_quotes):
            raise ValueError(f"requirement missing from stories: {answer}")
    covered = {target for entry in entries for target in entry["targets"]}
    covered.update(member.get("nodeId") for entry in entries for member in entry.get("members", []) if member.get("nodeId"))
    for unit in units:
        if unit.get("disposition") == "NOT_IMPACTED":
            continue
        ids = [member.get("nodeId") for member in unit.get("members", [])] if "count" in unit else [unit.get("nodeId")]
        if any(node_id not in covered for node_id in ids):
            raise ValueError(f"work unit has no story: {unit.get('nodeId') or unit.get('sfType')}")
    root = Path(engagement)
    members_dir = root / "members"
    members_dir.mkdir(parents=True, exist_ok=True)
    for group in [*entries, *plan.get("member_groups", [])]:
        if not group.get("members_file"):
            continue
        with (root / group["members_file"]).open("w", encoding="utf-8", newline="") as handle:
            members = group.get("members", [])
            fieldnames = ["name", "api_name", "type", "last_used", "owner", "decision"]
            if members and all(member.get("elements_link") for member in members):
                fieldnames.append("elements_link")
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for member in members:
                writer.writerow({key: ("" if key in {"owner", "decision"} else member.get(key, "")) for key in writer.fieldnames})
    member_groups = [{"name": group.get("name", "Older reports"), "member_count": group["member_count"],
                      "members_file": group["members_file"]} for group in plan.get("member_groups", [])]
    output = {"requirement_link_node_ids": plan.get("requirement_link_node_ids", []), "drafted": True, "flags": plan.get("flags", []), "requirement": requirement, "stories": stories, "member_groups": member_groups,
              "status": "Not saved to Elements unless you ask"}
    (root / "backlog.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Draft backlog", "", "Not saved to Elements unless you ask.", ""]
    if requirement:
        lines += ["Request, verbatim: " + requirement, ""]
    for flag in output["flags"]:
        lines += [f"Flag: {flag}", ""]
    for story in stories:
        description = story["description"]
        problem = story["problem_statement"]
        if next((line.strip() for line in description.splitlines() if line.strip()), "") == problem:
            problem = ""
        marker = " [requested]" if story.get("requested") else ""
        lines += [f"## {story['sequence']}: {story['summary']}{marker}", "", description, ""]
        if problem:
            lines += [problem, ""]
        lines += ["Acceptance criteria:", ""]
        lines += [f"- {criterion}" for criterion in story["acceptance_criteria"]]
        lines += ["", story["implementation_details"], ""]
        if story["members_file"]:
            lines += [f"Members: [{story['member_count']} items]({story['members_file']})", ""]
        if story["flag_note"]:
            lines += [f"Flag: {story['flag_note']}", ""]
    (root / "backlog.md").write_text("\n".join(lines), encoding="utf-8")
    return output


def incomplete_backlog(engagement, reason):
    root = Path(engagement)
    root.mkdir(parents=True, exist_ok=True)
    output = {"drafted": False, "status": "not drafted", "reason": reason, "stories": []}
    (root / "backlog.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_reason = re.sub(r"^not drafted:[ \t]*", "", str(reason), flags=re.IGNORECASE)
    (root / "backlog.md").write_text(f"# Backlog not drafted\n\n{markdown_reason}\n", encoding="utf-8")
    return output


if __name__ == "__main__":
    from cli_common import main
    raise SystemExit(main("finish_backlog"))
