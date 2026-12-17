"""Classify result downloads without exposing signed links."""

import errno
import hashlib
import re
import socket
import ssl
import time
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit


DOWNLOAD_ERRORS = (OSError, HTTPException)
_BLOCKED_BODY = re.compile(
    rb"host_not_allowed|not allowed by|host .{0,253} is not allowed|blocked by (network )?policy|proxy",
    re.IGNORECASE,
)
_BLOCKED_ERRNOS = {errno.ECONNREFUSED, errno.ECONNRESET, errno.ETIMEDOUT}


def blocked_response(status, headers, body):
    return (status == 407
            or any(key.lower() == "x-deny-reason" and "host_not_allowed" in value.lower()
                   for key, value in headers.items())
            or bool(_BLOCKED_BODY.search(body)))


def _signature_expired(url):
    query = parse_qs(urlsplit(url or "").query)
    try:
        if "X-Amz-Expires" in query:
            issued = datetime.strptime(query["X-Amz-Date"][0], "%Y%m%dT%H%M%SZ")
            expires = issued.replace(tzinfo=timezone.utc).timestamp() + int(query["X-Amz-Expires"][0])
        else:
            expires = int(query["Expires"][0])
    except (KeyError, ValueError):
        return False
    return time.time() >= expires


def download_failure(error, url=None):
    if isinstance(error, HTTPError):
        with error:
            try:
                body = error.read()
            except DOWNLOAD_ERRORS:
                body = b""
            if blocked_response(error.code, error.headers or {}, body):
                return "blocked"
            body = body.lower()
            if (b"request has expired" in body
                    or (b"accessdenied" in body and _signature_expired(url or error.geturl()))):
                return "expired"
        return "failed"

    reason = error.reason if isinstance(error, URLError) else error
    if (isinstance(reason, (ConnectionRefusedError, ConnectionResetError, TimeoutError,
                            socket.gaierror, ssl.SSLError))
            or getattr(reason, "errno", None) in _BLOCKED_ERRNOS):
        return "blocked"
    # urllib reports HTTPS proxy tunnel refusals as text inside URLError.
    detail = str(reason).lower()
    if "proxy" in detail or "tunnel connection failed" in detail:
        return "blocked"
    return "failed"


def download_only(url, evidence):
    host = urlsplit(url or "").hostname or "unknown host"
    return f"Host {host} is blocked. {evidence} is only available as a download from {host}."


def no_read_fallback(url):
    host = urlsplit(url or "").hostname or "unknown host"
    return f"download failed from {host}: there is no read fallback for this file"


def verified_file(path, sha256, size=None):
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    if size is not None and len(data) != size:
        return None
    if sha256 is not None and hashlib.sha256(data).hexdigest() != sha256.lower():
        return None
    return data


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
