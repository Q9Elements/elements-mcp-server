#!/usr/bin/env python3
"""## Contents
- Command-line download and verification of get_access file parts.

Usage: python3 fetch_parts.py REPLY.json OUTPUT_DIRECTORY
Input is a parsed reply object, a JavaScript Object Notation (JSON) text block, or parts.
Uniform resource locators (URLs) use Hypertext Transfer Protocol (HTTP)
or its secure form (HTTPS), or use a local file.
Exit actions: 0 verified, 1 mismatch, 2 link failure.
Exit 3: read_pages requests saved read_result_file replies. Other output gives the continuation.
"""

import argparse
import csv
import io
import hashlib
import json
import math
import re
from pathlib import Path
import urllib.request
import urllib.parse
import time

from result_pages import DownloadError, ReadPages, ResultDownloads, omit_download_links, verify_bytes, without_url


NETWORK_TIMEOUT = 30  # Bound socket waits independently of returned link validity.
PART_FIELDS = ("sha256", "bytes", "rows", "format")  # Compare content independently of refreshed links.


def validate_parts(parts, *, saved=False):
    if not isinstance(parts, list):
        raise ValueError("parts must be a list")
    seen = set()
    for part in parts:
        for key in ("index", "rows") + (("bytes",) if "bytes" in part else ()):
            if type(part[key]) is not int or part[key] < 0:
                raise ValueError(f"invalid {key}")
        if part["index"] in seen:
            raise ValueError("duplicate part index")
        seen.add(part["index"])
        if part["format"] not in ("ndjson", "csv", "json"):
            raise ValueError("invalid part format")
        if "sha256" in part and not re.fullmatch(r"[a-fA-F0-9]{64}", part["sha256"]):
            raise ValueError("invalid digest")
        expiry = part["expiresInSeconds"]
        if type(expiry) not in (int, float) or not math.isfinite(expiry):
            raise ValueError("invalid returned expiry")
        if not saved and urllib.parse.urlsplit(part["url"]).scheme not in ("http", "https", "file"):
            raise ValueError("part URL must use HTTP, HTTPS or a local file")


def document_rows(value):
    """Select rows from a whole JavaScript Object Notation (JSON) result."""
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in ('items', 'objects', 'list', 'rows', 'nodes', 'deps', 'chains',
                    'workUnits', 'deleteOrder', 'risks', 'automations', 'schemaNodes'):
            if isinstance(value.get(key), list):
                return value[key]
        arrays = [rows for rows in value.values() if isinstance(rows, list)]
        if arrays:
            return max(arrays, key=lambda rows: len(json.dumps(
                rows, ensure_ascii=False, separators=(',', ':')).encode('utf-16-le')))
    return [value]


def row_continuation(reply, row_count):
    """Keep row pagination separate from acquisition of a page's part links."""
    meta = reply.get('pagination', reply)
    cursor = reply.get('_truncated', {}).get('nextSkip', meta.get('nextSkip'))
    if cursor is None and meta.get('hasMore'):
        cursor = meta.get('skip', 0) + row_count
    if cursor is not None:
        return 'Consume this verified page; repeat the tool selection with skip=%s and rerun' % cursor
    if reply.get('_truncated'):
        raise ValueError('Unresolved truncation; recover omitted evidence and rerun')
    return None


def reply_provenance(reply):
    """Keep the identity of the reply that verified a part's descriptor."""
    return {key: reply.get(key) for key in ('resultId', 'status', 'computedAt')}


def matches_completion(state, key, reply):
    """Require a completed descriptor, with identity for reuse across replies."""
    origin = state.get('provenance', {}).get(key, {})
    if origin.get('status') != 'complete' or origin.get('resultId') != reply.get('resultId'):
        return False
    if reply.get('computedAt'):
        return origin.get('computedAt') == reply['computedAt']
    # Without a completion identity, only this reply can attest its own parts.
    return any(str(part['index']) == key for part in reply['parts'])


def acquire(reply, output, age=0):
    started = time.monotonic()
    if isinstance(reply, dict) and "content" in reply:
        texts = [item["text"] for item in reply["content"] if item.get("type") == "text"]
        if len(texts) != 1:
            raise ValueError("save one parsed tool reply")
        reply = json.loads(texts[0])
    if isinstance(reply, list):
        reply = {"parts": reply}
    if reply.get("status") == "failed" and isinstance(reply.get("error"), dict) and reply["error"].get("code") == "result_changed":
        raise ValueError("result_changed: retry the same call up to 3 attempts in total; discard that attempt's parts, wait retryAfterSeconds, call again with identical arguments; after the third attempt stop and report that the data kept changing")
    if reply.get("isError") or reply.get("status") == "failed" or reply.get("error"):
        return 3, "Acquisition stopped: " + json.dumps(omit_download_links(reply)) + "; read references/refusals.md and re-request an actionable result."
    validate_parts(reply["parts"])
    for key in ("totalRows", "partsTotal", "nextPartsFrom", "failedTotal"):
        if key in reply and (type(reply[key]) is not int or reply[key] < 0):
            raise ValueError(f"invalid {key}")
    output.mkdir(parents=True, exist_ok=True)
    state_path = output / "acquisition.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {"parts": {}}
    validate_parts(list(state["parts"].values()), saved=True)
    changed = state.get("resultId") != reply.get("resultId")
    changed |= bool(state.get("computedAt") and reply.get("computedAt")
                    and state["computedAt"] != reply["computedAt"])
    for part in reply["parts"]:
        old = state["parts"].get(str(part["index"]))
        changed |= bool(old and any(old.get(k) != part.get(k) for k in PART_FIELDS))
    if changed:
        for old in state["parts"].values():
            (output / f'part-{old["index"]}.{old["format"]}').unlink(missing_ok=True)
        state = {"parts": {}}
    state["resultId"] = reply.get("resultId")
    state["computedAt"] = reply.get("computedAt") or state.get("computedAt")
    provenance = state.setdefault("provenance", {})
    saved = state["parts"]
    downloads = ResultDownloads(output, urllib.request.urlopen)
    team_id = reply.get("teamId")
    pages_ready = reply.get("status") == "complete"
    mismatch = None
    for key, part in list(saved.items()):
        path = output / f'part-{part["index"]}.{part["format"]}'
        if not path.is_file():
            del saved[key]
            continue
        try:
            verify_bytes(path.read_bytes(), part)
        except ValueError:
            del saved[key]
        else:
            saved[key] = without_url(part)
    for part in reply["parts"]:
        old = saved.get(str(part["index"]))
        if old and part.get("sha256") and all(old.get(k) == part.get(k) for k in PART_FIELDS):
            provenance[str(part["index"])] = reply_provenance(reply)
            continue
        remaining = part["expiresInSeconds"] - age - (time.monotonic() - started)
        expiry_applies = urllib.parse.urlsplit(part["url"]).scheme != "file"
        try:
            data = downloads.fetch(part, team_id, pages_ready=pages_ready,
                                   expired=expiry_applies and remaining <= 0,
                                   timeout=min(NETWORK_TIMEOUT, remaining) if expiry_applies and remaining > 0
                                   else NETWORK_TIMEOUT)
            if data is None:
                continue
            verify_part(data, part)
        except ValueError as error:
            mismatch = str(error)
            continue
        (output / f'part-{part["index"]}.{part["format"]}').write_bytes(data)
        saved[str(part["index"])] = without_url(part)
        provenance[str(part["index"])] = reply_provenance(reply)
    state_path.write_text(json.dumps(state), encoding="utf-8")
    failed_rows = None
    failure_file = reply.get("failedFile")
    # A legacy reply can refer to a failure file without a verifiable descriptor.
    if isinstance(failure_file, dict) and {"url", "format", "rows"} <= failure_file.keys():
        failed_rows = acquire_failures(failure_file, output, downloads, team_id, age,
                                       pages_ready=pages_ready)
    if mismatch:
        return 1, f"Verification mismatch: {mismatch}; correct the evidence and rerun."
    downloads.finish()
    rows = sum(part["rows"] for part in saved.values())
    evidence = {k: reply[k] for k in ("failed", "failedTotal") if k in reply}
    if evidence:
        print(json.dumps(evidence, ensure_ascii=True))
    if "status" not in reply:
        return 3, "Parts verified: supply the final envelope to check partsTotal and totalRows, then rerun."
    if "nextPartsFrom" in reply and not downloads.deferred:
        return 3, f"Continue: call get_access with partsFrom {reply['nextPartsFrom']} and rerun."
    if reply.get("status") == "running":
        return 3, f"Continue: repeat get_access after retryAfterSeconds={reply.get('retryAfterSeconds')} and rerun."
    final = (reply.get("status") == "complete" and bool(reply.get("computedAt"))
             and all(type(reply.get(k)) is int for k in ("partsTotal", "totalRows"))
             and reply.get("batchesDone", 0) == reply.get("batchesTotal", 0))
    if not final:
        return 3, "Coverage incomplete: re-request get_access for a final complete envelope and rerun."
    if {p["index"] for p in saved.values()} != set(range(reply["partsTotal"])):
        return 3, "Coverage incomplete: missing parts; re-request get_access from the first missing partsFrom index and rerun."
    unconfirmed = next((index for index in range(reply["partsTotal"])
                        if not matches_completion(state, str(index), reply)), None)
    if unconfirmed is not None:
        return 3, (f"Coverage incomplete: call get_access with partsFrom {unconfirmed} "
                   "to confirm completed descriptors and rerun.")
    if rows != reply["totalRows"]:
        return 1, "Total row count mismatch: re-request the same get_access read and rerun."
    failures = reply.get('failed', [])
    for part in saved.values():
        if part['format'] == 'json':
            whole = json.loads((output / f'part-{part["index"]}.json').read_bytes())
            if isinstance(whole, dict) and isinstance(whole.get('failed'), list):
                failures = whole['failed']
                if any(f not in failures for f in reply.get('failed', [])):
                    raise ValueError('Whole-result failures disagree with inline failures')
    if failed_rows is not None:
        failures = failed_rows
        if any(failure not in failures for failure in reply.get('failed', [])):
            raise ValueError('failedFile disagrees with inline failures')
    (output / 'failures.json').write_text(json.dumps(failures))
    if reply.get('failedTotal', len(failures)) != len(failures):
        return 3, "Failure coverage incomplete: inspect failedFile; if unavailable, re-request the same read and report the gap."
    page = dict(reply)
    count = rows
    if len(saved) == 1:
        part = next(iter(saved.values()))
        if part['format'] == 'json':
            whole = json.loads((output / f'part-{part["index"]}.json').read_bytes())
            if isinstance(whole, dict):
                page = {**whole, **reply}
            count = len(document_rows(whole))
    action = row_continuation(page, count)
    if action:
        return 3, action
    return 0, f"Complete: {len(saved)} parts, {rows} rows verified; inspect failures before reporting."


def verify_part(data, part):
    verify_bytes(data, part)
    fmt = part["format"]
    if fmt == "csv":
        count = max(0, sum(1 for _ in csv.reader(io.StringIO(data.decode("utf-8"), newline=""))) - 1)
    elif fmt == "json":
        count = max(1, len(document_rows(json.loads(data))))
    else:
        count = len(data.split(b"\n")) - int(not data or data.endswith(b"\n"))
    if count != part["rows"]:
        raise ValueError("Row count mismatch")


def acquire_failures(descriptor, output, downloads, team_id, age, *, pages_ready):
    validate_parts([{**descriptor, "index": 0}])
    fmt = descriptor["format"]
    path = output / f"failed.{fmt}"
    data = None
    if descriptor.get("sha256") and path.is_file():
        cached = path.read_bytes()
        if hashlib.sha256(cached).hexdigest() == descriptor["sha256"].lower():
            data = cached
    if data is None:
        remote = urllib.parse.urlsplit(descriptor["url"]).scheme != "file"
        data = downloads.fetch(descriptor, team_id, pages_ready=pages_ready, timeout=NETWORK_TIMEOUT,
                               expired=remote and descriptor["expiresInSeconds"] <= age)
    if data is None:
        return None
    verify_bytes(data, descriptor)
    if fmt == "json":
        rows = document_rows(json.loads(data))
    elif fmt == "csv":
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))
    else:
        rows = [json.loads(line) for line in data.split(b"\n") if line.strip()]
    if len(rows) != descriptor["rows"] or any(not isinstance(row, dict) for row in rows):
        raise ValueError("failedFile row mismatch")
    path.write_bytes(data)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reply", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        code, message = acquire(json.loads(args.reply.read_text(encoding="utf-8")), args.output,
                                max(0, time.time() - args.reply.stat().st_mtime))
    except ReadPages as request:
        code, message = 3, str(request)
    except DownloadError as error:
        code, message = 2, f"{error}; rerun."
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        code, message = 1, f"Input or local storage mismatch ({error}): save a valid reply and use a writable dedicated output directory, then rerun."
    print(message)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
