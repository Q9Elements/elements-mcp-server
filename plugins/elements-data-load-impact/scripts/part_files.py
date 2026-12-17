#!/usr/bin/env python3
"""Join saved tool reply parts into one verified local file."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

# Resolve shipped sibling modules when invoked with python3 -I.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from source_files import _fetch
from text_results import LinkExpired, NoReadFallback, ReadPages, SavedPagesError, TextResults


_PAGEABLE_TOOLS = {"list_metadata_by_criteria", "get_metadata_component", "explain_metadata_components"}


class PartError(ValueError):
    """A safe diagnostic and exit code for a refused join."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def join(replies: Path, out: Path, *, download_only_source: bool = False,
         cache_root: Path | None = None) -> dict:
    saved = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(
        replies.glob("*.json"), key=lambda path: int(path.stem))]
    kept = []
    group = None
    previous_status = None
    changed_attempts = 0
    for item in saved:
        reply = item["reply"]
        if reply.get("status") == "failed" and isinstance(reply.get("error"), dict) and reply["error"].get("code") == "result_changed":
            kept = []
            group = None
            changed_attempts += 1
            if changed_attempts >= 3:
                raise PartError(4, "data kept changing; stop after 3 attempts in total")
            if item is saved[-1]:
                raise PartError(2, "discard that attempt’s parts; wait retryAfterSeconds; call again with identical arguments, at most 3 attempts in total; after the third, stop and report that the data kept changing")
            continue
        if "resultId" not in reply and "error" in reply:
            continue
        key = (reply["resultId"], reply.get("computedAt"))
        if (group is None or key[0] != group[0]
                or (reply["status"] == "running" and previous_status == "complete")
                or (key[1] is not None and group[1] is not None and key[1] != group[1])):
            kept = []
        group = key
        previous_status = reply["status"]
        kept.append(item)
    if any(item["reply"].get("status") == "failed" or item["reply"].get("failed")
           or item["reply"].get("failedTotal", 0) > 0
           for item in kept):
        raise PartError(4, "result contains failed items")
    final_reply = saved[-1]["reply"] if saved else None
    if (not kept or kept[-1]["reply"]["status"] != "complete"
            or (final_reply is not None and "resultId" not in final_reply
                and "error" in final_reply)):
        raise PartError(2, "incomplete result; collect a final complete reply")
    parts = {}
    complete_indices = set()
    teams = {}
    tools = set()
    known_team = None
    for item in kept:
        reply = item["reply"]
        call = item.get("_call") or {}
        inputs = reply.get("inputs") or {}
        tools.update(source["tool"] for source in (item, call, reply, inputs) if source.get("tool"))
        team = call.get("teamId") or inputs.get("teamId") or item.get("teamId") or reply.get("teamId")
        known_team = team or known_team
        for part in reply["parts"]:
            previous = parts.get(part["index"])
            if previous and previous.get("sha256") != part.get("sha256"):
                raise PartError(5, "conflicting checksums for a repeated part index")
            parts[part["index"]] = part
            if reply["status"] == "complete":
                complete_indices.add(part["index"])
            else:
                complete_indices.discard(part["index"])
            teams[part["index"]] = part.get("teamId") or team or teams.get(part["index"])
    saved_at = {part["index"]: datetime.fromisoformat(item["savedAt"].replace("Z", "+00:00")).timestamp()
                for item in kept for part in item["reply"]["parts"]}
    final = kept[-1]["reply"]
    if "nextPartsFrom" in final:
        raise PartError(2, "incomplete paging; collect the remaining replies")
    if set(parts) != set(range(final["partsTotal"])):
        raise PartError(2, "incomplete part indices")
    if any(part["format"] not in ("ndjson", "json") for part in parts.values()):
        raise PartError(5, "unsupported part format; expected newline-delimited JSON or whole-result JSON")
    now = time.time()
    expired = {index for index, part in parts.items()
               if now >= saved_at[index] + part["expiresInSeconds"]}
    allow_pages = not download_only_source and bool(tools) and tools <= _PAGEABLE_TOOLS
    results = TextResults(cache_root if cache_root is not None else out.parent, allow_pages=allow_pages)
    chunks = {}
    unconfirmed = []
    try:
        for index in sorted(expired):
            pages_ready = index in complete_indices
            data = results.local(parts[index], teams[index] or known_team, pages_ready=pages_ready)
            if data is not None:
                chunks[index] = data
            elif not pages_ready and allow_pages and parts[index].get("fileId"):
                unconfirmed.append(index)
            else:
                raise LinkExpired()
        for index in sorted(parts.keys() - expired):
            chunks[index] = results.get(parts[index], _fetch, teams[index] or known_team,
                                        pages_ready=index in complete_indices)
            if chunks[index] is None and index not in complete_indices:
                unconfirmed.append(index)
        results.finish()
    except LinkExpired as error:
        raise PartError(6, str(error)) from None
    except (NoReadFallback, SavedPagesError) as error:
        raise PartError(5, str(error)) from None
    if unconfirmed:
        raise PartError(2, f"Call the original tool with partsFrom={min(unconfirmed)} and the same other arguments. "
                           "Save the complete reply and rerun.")
    data = b"".join(chunks[index] for index in sorted(chunks))
    if any(part["format"] == "json" for part in parts.values()):
        if len(parts) != 1:
            raise PartError(5, "whole-result JSON requires one part")
        value = json.loads(data)
        lists = [v for k, v in value.items() if isinstance(v, list) and k != "failed"] if isinstance(value, dict) else []
        count = (len(lists[0]) or 1) if lists else 1
        if count != parts[0]["rows"]:
            raise PartError(5, "part row count mismatch")
    else:
        count = len(data.splitlines())
    if count != final["totalRows"]:
        raise PartError(5, "joined row count mismatch")
    out.parent.mkdir(parents=True, exist_ok=True)
    temporary = out.with_suffix(out.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(out)
    return {"parts": len(parts), "rows": count, "bytes": len(data)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("join")
    command.add_argument("--replies", type=Path, required=True)
    command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(join(args.replies, args.out)))
        return 0
    except ReadPages as pending:
        print(pending)
        return 3
    except PartError as error:
        print(f"part_files: {error}", file=sys.stderr)
        return error.code
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        print("part_files: invalid reply, download or file integrity error", file=sys.stderr)
        return 5


if __name__ == "__main__":
    raise SystemExit(main())
