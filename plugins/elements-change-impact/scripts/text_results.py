"""Acquire stored text results by download or from saved page replies."""

import hashlib
import io
import re
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import is_zipfile

from result_download import (DOWNLOAD_ERRORS, download_failure, download_only,
                             no_read_fallback, verified_file, write_atomic)
from result_pages import RESULT_NOT_READY_RECOVERY, PagesError, ReadPages, join_pages


_PAGE_RECOVERY = {
    "result_file_not_found": "Delete the saved error reply. Call the original tool again once with the same teamId, then report a repeated failure.",
    "invalid_cursor": "Drop the saved pages and restart this file without a cursor.",
    "result_changed": "Drop the saved pages and call the original tool again.",
    "result_not_ready": RESULT_NOT_READY_RECOVERY,
}


class LinkExpired(ValueError):
    def __init__(self):
        super().__init__("part link expired: repeat the original call once for fresh links")


class SavedPagesError(ValueError):
    """Saved pages require a correction before acquisition can continue."""


def verify_part(part, data):
    if part.get("sha256") is not None and hashlib.sha256(data).hexdigest() != part["sha256"].lower():
        raise ValueError("part SHA-256 checksum does not match")
    if part.get("bytes") is not None and len(data) != part["bytes"]:
        raise ValueError("part bytes does not match")
    return data


def is_zip_part(part):
    return (part.get("format") == "zip"
            or urlsplit(part.get("url") or "").path.lower().endswith(".zip"))


def _page_conflict(folder, reason):
    names = ", ".join(path.name for path in sorted(folder.iterdir()) if path.is_file())
    return SavedPagesError(f"{reason} in {folder}. Delete these page files before re-reading: {names}")


def read_saved_pages(part, folder, *, allow_incomplete=False):
    """Join with the canonical reader and report how to recover from saved errors."""
    try:
        data = join_pages(folder)
    except PagesError as error:
        if error.code in _PAGE_RECOVERY:
            raise SavedPagesError(f"{error.code}: {_PAGE_RECOVERY[error.code]} Pages folder: {folder}") from None
        if error.code in ("gap", "incomplete"):
            if allow_incomplete:
                return None
            raise SavedPagesError(f"{error.code}: {error}") from None
        raise _page_conflict(folder, "Saved pages could not be joined") from None
    try:
        verify_part(part, data)
    except ValueError as error:
        raise _page_conflict(folder, str(error)) from None
    if is_zipfile(io.BytesIO(data)):
        raise SavedPagesError("ZIP bundles are download-only")
    return data


class TextResults:
    def __init__(self, root, *, allow_pages=True):
        self.root = Path(root)
        self.allow_pages = allow_pages
        self.pending = {}

    def _paths(self, part, team_id):
        digest = part.get("sha256")
        file_id = part.get("fileId")
        if digest and re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            return self.root / "pages" / digest, self.root / ".downloads" / digest.lower()
        if file_id:
            page_key = hashlib.sha256(file_id.encode()).hexdigest()[:16]
            cache = None
            if part.get("bytes") is not None:
                cache_key = hashlib.sha256(f"{team_id or ''}\n{file_id}".encode()).hexdigest()
                cache = self.root / ".downloads" / cache_key
            return self.root / "pages" / page_key, cache
        return None, None

    def local(self, part, team_id=None, *, pages_ready=True):
        team_id = team_id or part.get("teamId")
        folder, cache = self._paths(part, team_id)
        if cache is not None:
            data = verified_file(cache, part.get("sha256"), part.get("bytes"))
            if data is not None:
                return data
        if (pages_ready and self.allow_pages and part.get("fileId") and not is_zip_part(part)
                and folder.is_dir() and any(path.is_file() for path in folder.iterdir())):
            data = read_saved_pages(part, folder, allow_incomplete=True)
            if data is not None and cache is not None:
                write_atomic(cache, data)
            return data
        return None

    def get(self, part, download, team_id=None, *, expired=False, pages_ready=True):
        team_id = team_id or part.get("teamId")
        data = self.local(part, team_id, pages_ready=pages_ready)
        if data is not None:
            return data

        url = part.get("url")
        file_id = part.get("fileId")
        folder, cache = self._paths(part, team_id)
        allowed = self.allow_pages and not is_zip_part(part)
        key = (file_id, team_id)
        if pages_ready and key in self.pending:
            return None
        if expired:
            raise LinkExpired()
        failure = None
        if url and download is not None:
            if urlsplit(url).scheme != "https":
                raise ValueError("part URL must use HTTPS")
            try:
                data = download(url)
            except DOWNLOAD_ERRORS as error:
                failure = download_failure(error, url)
                if failure == "expired" and pages_ready:
                    raise LinkExpired() from None
            else:
                verify_part(part, data)
                if cache is not None:
                    write_atomic(cache, data)
                return data
        if not pages_ready and file_id and allowed:
            return None
        if file_id and allowed:
            folder.mkdir(parents=True, exist_ok=True)
            entry = dict(fileId=file_id, bytes=part.get("bytes"), sha256=part.get("sha256"), pagesDir=str(folder))
            if team_id:
                entry["teamId"] = team_id
            self.pending[key] = entry
            return None
        if not allowed:
            if failure == "blocked":
                message = download_only(url, "This evidence")
                if not file_id:
                    message += " There is no read fallback for this file."
                raise NoReadFallback(message)
            raise ValueError("download-only evidence could not be downloaded")
        raise NoReadFallback(no_read_fallback(url))

    def finish(self):
        if self.pending:
            raise ReadPages(list(self.pending.values()))


class NoReadFallback(ValueError):
    """This result cannot be acquired through saved pages."""
