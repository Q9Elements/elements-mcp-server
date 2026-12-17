#!/usr/bin/env python3
"""Join saved read_result_file replies into the original file bytes."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
from http.client import HTTPException
import json
from pathlib import Path
import re
import socket
import ssl
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit


class PagesError(Exception):
    """A saved reply or a page sequence could not be joined."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class _InvalidReply(PagesError):
    def __init__(self, path: Path, detail: str):
        super().__init__("invalid_reply", f"{path.name}: {detail}")


_REPLY_FIELDS = {"text", "readBytes", "totalBytes", "hasMore"}
_TOOL_DATA_END = "[TOOL DATA END]"


def _decode_reply_json(text: str):
    decoder = json.JSONDecoder()
    for match in re.finditer(r"[\[{]", text):
        try:
            value, end = decoder.raw_decode(text, match.start())
        except (ValueError, RecursionError):
            continue
        tail = text[end:].strip()
        if tail == _TOOL_DATA_END:
            return value
        if not tail:
            return value
    raise ValueError("invalid framed JSON")


def _is_reply(value) -> bool:
    return isinstance(value, dict) and (
        _REPLY_FIELDS <= value.keys()
        or isinstance(value.get("error"), str)
        or value.get("isError") is True
    )


def _content_replies(blocks: list) -> list:
    replies = []
    for block in blocks:
        if isinstance(block, dict) and block.get("type") == "text":
            text = block.get("text")
            if not isinstance(text, str):
                continue
            try:
                reply = _decode_reply_json(text)
            except (ValueError, RecursionError):
                continue
            if _is_reply(reply):
                replies.append(reply)
    return replies


def _replies(value) -> list:
    if isinstance(value, list):
        return _content_replies(value)
    if _REPLY_FIELDS <= value.keys() or isinstance(value.get("error"), str):
        return [value]
    blocks = value.get("content")
    replies = _content_replies(blocks) if isinstance(blocks, list) else []
    structured = value.get("structuredContent")
    if _is_reply(structured) and structured not in replies:
        replies.append(structured)
    if value.get("isError") is True and len(replies) <= 1:
        error = replies[0] if replies else value
        return [{**error, "isError": True}]
    return replies


def _saved_reply(path: Path) -> dict:
    saved = path.read_text(encoding="utf-8")
    for match in re.finditer(r"[\[{]", saved):
        try:
            value, end = json.JSONDecoder().raw_decode(saved, match.start())
        except (ValueError, RecursionError):
            continue
        replies = _replies(value)
        if not replies:
            continue
        tail = saved[end:].strip()
        if len(replies) != 1 or tail not in ("", _TOOL_DATA_END):
            break
        return replies[0]
    raise _InvalidReply(path, "expected exactly one reply")


def _load_reply(path: Path) -> tuple[dict, bytes]:
    try:
        reply = _saved_reply(path)
    except (OSError, ValueError, RecursionError) as error:
        raise _InvalidReply(path, "could not read saved JSON") from error

    if isinstance(reply.get("error"), str) or reply.get("isError") is True:
        return reply, b""
    if (
        not isinstance(reply.get("text"), str)
        or type(reply.get("hasMore")) is not bool
        or any(type(reply.get(key)) is not int or reply[key] < 0
               for key in ("readBytes", "totalBytes"))
    ):
        raise _InvalidReply(path, "invalid read_result_file fields")
    try:
        return reply, reply["text"].encode("utf-8")
    except UnicodeEncodeError as error:
        raise _InvalidReply(path, "page text is not valid UTF-8") from error


def _join(pages_dir: Path) -> tuple[bytes, int]:
    try:
        paths = sorted(path for path in pages_dir.iterdir() if path.is_file())
    except OSError as error:
        raise _InvalidReply(pages_dir, "could not list pages directory") from error
    if not paths:
        raise _InvalidReply(pages_dir, "no saved replies")
    replies = [_load_reply(path) for path in paths]
    for reply, _ in replies:
        code = reply.get("error")
        if isinstance(code, str) or reply.get("isError") is True:
            message = reply.get("message")
            raise PagesError(
                code if isinstance(code, str) and code else "tool_error",
                message if isinstance(message, str) and message else "read_result_file returned an error",
            )

    total = replies[0][0]["totalBytes"]
    if any(reply["totalBytes"] != total for reply, _ in replies):
        raise PagesError("inconsistent_total", "pages disagree on totalBytes")

    pages = [(reply["readBytes"] - len(data), data, reply) for reply, data in replies]
    pages.sort(key=lambda page: page[0])
    unique_pages = {}
    for start, data, reply in pages:
        first = unique_pages.setdefault((start, data), reply)
        # Matching starts and data imply matching readBytes. totalBytes was checked above.
        if first["hasMore"] != reply["hasMore"]:
            raise PagesError("conflicting_duplicate", f"pages at byte {start} disagree on hasMore")

    return _join_contiguous(unique_pages, total)


def _join_contiguous(pages: dict, total: int) -> tuple[bytes, int]:
    chunks = []
    end = 0
    cursor = None
    for index, ((start, data), reply) in enumerate(pages.items(), start=1):
        if start > end:
            raise _gap(end, start, cursor)
        if start < end:
            raise PagesError("overlap", f"page starts at byte {start}, before byte {end}")
        if index < len(pages) and not reply["hasMore"]:
            raise PagesError("premature_end", f"non-final page at byte {start} reports hasMore=false")
        chunks.append(data)
        end = reply["readBytes"]
        cursor = reply.get("nextCursor")
    if end < total:
        raise _gap(end, total, cursor)
    if end != total:
        raise PagesError("invalid_end", f"last readBytes ({end}) exceeds totalBytes ({total})")
    if reply["hasMore"]:
        raise PagesError("incomplete", "last page still reports hasMore=true")
    return b"".join(chunks), len(chunks)


def _gap(start: int, end: int, cursor) -> PagesError:
    message = f"missing bytes [{start}, {end})"
    if cursor:
        message += f". Resume with nextCursor {cursor}"
    return PagesError("gap", message)


def join_pages(pages_dir) -> bytes:
    """Return the file bytes reconstructed from the saved replies."""
    data, _ = _join(Path(pages_dir))
    return data


RESULT_NOT_READY_RECOVERY = (
    "Delete the saved error reply. Call the original tool again with identical arguments. "
    "When it reports complete, rerun with that reply; when it reports failed, follow its instruction."
)


class DownloadError(Exception):
    """Report a fetch failure without exposing the signed link."""


class ReadPages(Exception):
    """The command needs saved read_result_file replies before it can finish."""

    def __init__(self, files):
        self.files = list(files)
        super().__init__(json.dumps({
            "status": "read_pages",
            "files": self.files,
            "next": "Read each file with read_result_file, save every page reply into its "
                    "pagesDir, then rerun this command unchanged.",
        }))


def verify_bytes(data, descriptor):
    if descriptor.get("bytes") is not None and len(data) != descriptor["bytes"]:
        raise ValueError("byte count mismatch")
    if descriptor.get("sha256") and hashlib.sha256(data).hexdigest() != descriptor["sha256"].lower():
        raise ValueError("sha256 checksum mismatch")


def omit_download_links(reply):
    """Preserve metadata for cached results without retaining signed links."""
    return {
        **reply,
        **({"parts": [without_url(part) for part in reply["parts"]]}
           if isinstance(reply.get("parts"), list) else {}),
        **({"failedFile": without_url(reply["failedFile"])}
           if isinstance(reply.get("failedFile"), dict) else {}),
    }


def without_url(descriptor):
    if isinstance(descriptor, dict):
        return {key: value for key, value in descriptor.items() if key != "url"}
    return descriptor


def _signature_has_expired(url):
    try:
        query = {key.lower(): values[0] for key, values in parse_qs(urlsplit(url).query).items()}
        now = datetime.now(timezone.utc)
        if "x-amz-expires" in query and "x-amz-date" in query:
            signed = datetime.strptime(query["x-amz-date"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            return signed + timedelta(seconds=int(query["x-amz-expires"])) <= now
        if "expires" in query:
            return int(query["expires"]) <= now.timestamp()
    except (ValueError, OverflowError):
        pass
    return False


_BLOCKED_BODY = re.compile(
    rb"host_not_allowed|not allowed by|host .{0,253} is not allowed|blocked by (network )?policy|proxy",
    re.IGNORECASE,
)


def classify_download_error(error):
    """Classify a download error as blocked, expired, or failed."""
    if isinstance(error, HTTPError):
        headers = error.headers or {}
        if error.code == 407 or any(
            key.lower() == "x-deny-reason" and "host_not_allowed" in value.lower()
            for key, value in headers.items()
        ):
            return "blocked"
        try:
            body = error.read().lower()
        except (OSError, HTTPException):
            body = b""
        if _BLOCKED_BODY.search(body):
            return "blocked"
        if b"request has expired" in body or (
            b"accessdenied" in body and _signature_has_expired(error.geturl())
        ):
            return "expired"
    else:
        reason = error.reason if isinstance(error, URLError) else error
        if isinstance(reason, (ConnectionRefusedError, ConnectionResetError, TimeoutError,
                               socket.gaierror, socket.herror, ssl.SSLError)):
            return "blocked"
        if isinstance(error, URLError) and re.search(r"proxy|tunnel connection failed", str(reason), re.I):
            return "blocked"
    return "failed"


class ResultDownloads:
    """Acquire the needed files for one command, collecting blocked descriptors."""

    def __init__(self, directory, opener):
        self.directory = directory
        self.opener = opener
        self.pending = {}
        self.no_fallback = {}
        self.refresh = {}
        self.deferred = False

    def mark_acquired(self, part_key):
        """Clear earlier failures for this part after its bytes become available."""
        self.pending.pop(part_key, None)
        self.no_fallback.pop(part_key, None)
        self.refresh.pop(part_key, None)

    def fetch(self, descriptor, team_id=None, *, pages_ready, timeout=60, expired=False, part_key=None):
        url = descriptor["url"]
        file_id = descriptor.get("fileId")
        team_id = descriptor.get("teamId") or team_id
        if part_key is None:
            part_key = (file_id, team_id, descriptor.get("index"), descriptor.get("sha256"),
                        descriptor.get("bytes"))
        entry = None
        if pages_ready and file_id:
            digest = descriptor.get("sha256")
            if digest and not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
                raise ValueError("invalid descriptor sha256")
            key = digest or hashlib.sha256(file_id.encode("utf-8")).hexdigest()[:16]
            pages_dir = self.directory / "pages" / key
            entry = {
                "fileId": file_id, "bytes": descriptor.get("bytes"), "sha256": digest,
                "pagesDir": str(pages_dir),
            }
            if team_id is not None:
                entry["teamId"] = team_id
            if pages_dir.is_dir() and any(path.is_file() for path in pages_dir.iterdir()):
                try:
                    data = join_pages(pages_dir)
                except PagesError as error:
                    if error.code not in ("gap", "incomplete"):
                        # Saved replies can carry server messages. Keep the known error code.
                        code = error.code if re.fullmatch(r"[a-z_]+", error.code) else "tool_error"
                        message = f"Saved pages could not be joined ({code})"
                        if code == "result_not_ready":
                            message += f". {RESULT_NOT_READY_RECOVERY} Pages folder: {pages_dir}"
                        raise ValueError(message) from None
                    self.pending[part_key] = entry
                    return None
                verify_bytes(data, descriptor)
                self.mark_acquired(part_key)
                return data
        host = urlsplit(url).hostname
        if expired:
            if pages_ready:
                self.refresh[part_key] = "Expired link; repeat the same call for fresh links"
            else:
                self.deferred = True
            return None
        try:
            with self.opener(url, timeout=timeout) as response:
                data = response.read()
        except (OSError, HTTPException, ValueError) as error:
            try:
                if not pages_ready:
                    self.deferred = True
                    return None
                classification = classify_download_error(error)
                if classification == "expired":
                    self.refresh[part_key] = "Expired link; repeat the same call for fresh links"
                elif entry is not None:
                    pages_dir.mkdir(parents=True, exist_ok=True)
                    self.pending[part_key] = entry
                elif host and (classification == "blocked" or not isinstance(error, HTTPError)):
                    self.no_fallback[part_key] = f"Cannot fetch from {host}: no read fallback for this file"
                else:
                    self.refresh[part_key] = "Fetch failed; repeat the same call for fresh links"
            finally:
                if isinstance(error, HTTPError):
                    error.close()
            return None
        self.mark_acquired(part_key)
        return data

    def finish(self):
        if self.no_fallback:
            raise DownloadError("; ".join(dict.fromkeys(self.no_fallback.values())))
        if self.pending:
            raise ReadPages(list(self.pending.values()))
        if self.refresh:
            raise DownloadError("; ".join(dict.fromkeys(self.refresh.values())))


def write_atomic(path: Path, data: bytes) -> None:
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(data)
        temporary_path.replace(path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _integrity_mismatch(path: Path, message: str) -> int:
    print(message, file=sys.stderr)
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        print(f"could not remove {path}: {error.strerror}", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    join = commands.add_parser("join")
    join.add_argument("pages_dir", type=Path)
    join.add_argument("--out", required=True, type=Path)
    join.add_argument("--bytes", dest="expected_bytes", type=int)
    join.add_argument("--sha256")
    args = parser.parse_args()

    try:
        data, page_count = _join(args.pages_dir)
    except PagesError as error:
        message = RESULT_NOT_READY_RECOVERY if error.code == "result_not_ready" else error.message
        print(f"{error.code}: {message}", file=sys.stderr)
        return 2 if isinstance(error, _InvalidReply) else 1

    byte_count = len(data)
    if args.expected_bytes is not None and args.expected_bytes != byte_count:
        return _integrity_mismatch(args.out, f"bytes mismatch: expected {args.expected_bytes}, joined {byte_count}")
    digest = hashlib.sha256(data).hexdigest()
    if args.sha256 is not None and args.sha256.lower() != digest:
        return _integrity_mismatch(args.out, f"sha256 mismatch: joined {digest}")
    try:
        write_atomic(args.out, data)
    except OSError as error:
        print(f"could not write {args.out}: {error.strerror}", file=sys.stderr)
        return 1
    print(json.dumps({
        "status": "joined",
        "out": str(args.out),
        "bytes": byte_count,
        "sha256": digest,
        "pages": page_count,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
