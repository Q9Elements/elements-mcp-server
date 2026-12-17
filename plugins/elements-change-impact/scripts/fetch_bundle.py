"""Save a data-load impact bundle under an engagement work directory."""

import hashlib
import io
import json
import re
import shutil
import sys
import urllib.error
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from zipfile import BadZipFile, ZipFile

from cli_common import SingleLineParser
from result_download import (DOWNLOAD_ERRORS, download_failure, download_only,
                             no_read_fallback, verified_file, write_atomic)
from text_results import LinkExpired, ReadPages, TextResults, is_zip_part, read_saved_pages, verify_part


class HTTPSRedirectHandler(HTTPRedirectHandler):
    """Keep downloads on Hypertext Transfer Protocol Secure (HTTPS)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("download redirects must use HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


urlopen = build_opener(HTTPSRedirectHandler()).open


def download(url):
    """Read bytes using the shared secure opener."""
    if urlsplit(url).scheme != "https":
        raise ValueError("bundleUrl must use HTTPS")
    with urlopen(url, timeout=30) as response:
        content = response.read()
    if re.search(br"<(?:[A-Za-z0-9_]+:)?Error(?:\s|>)", content.lstrip()):
        raise ValueError("S3 Error response")
    return content


def digest_matches(content, expected):
    return hashlib.sha256(content).hexdigest().lower() == expected.lower()


def fetch_bundle(envelope, work, refetch=None):
    """Download a complete zip; refetch() repeats the original tool arguments."""
    current = envelope
    for attempt in range(2):
        if current.get("status") != "complete":
            raise ValueError(f"bundle status: {current.get('status')}")
        if current.get("tool", "run_data_load_impact") != "run_data_load_impact":
            raise ValueError("fetch_bundle accepts run_data_load_impact zips only")
        if not re.fullmatch(r"[0-9a-fA-F]+", str(current.get("jobId", ""))):
            raise ValueError("unsafe jobId: expected hex")
        url = current["bundleUrl"]
        if urlsplit(url).scheme != "https":
            raise ValueError("bundleUrl must use HTTPS")
        digest = current["bundleSha256"]
        if not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise ValueError("invalid bundle SHA-256 digest")
        cache = Path(work) / ".downloads" / f"{digest.lower()}.zip"
        cached = verified_file(cache, digest)
        if cached is not None:
            content = cached
            break
        try:
            content = download(url)
        except DOWNLOAD_ERRORS as error:
            failure = download_failure(error, url)
            if failure == "blocked":
                raise ValueError(download_only(url, "This bundle")) from None
            if isinstance(error, urllib.error.HTTPError) and error.code in (401, 403):
                if not attempt and refetch is not None:
                    current = refetch()
                    continue
            if failure == "expired":
                raise LinkExpired() from None
            raise ValueError("bundle download failed") from None
        if digest_matches(content, digest):
            break
        if attempt or refetch is None:
            raise ValueError("bundle SHA-256 does not match")
        current = refetch()
    destination = Path(work) / current["jobId"]
    destination.mkdir(parents=True, exist_ok=True)
    with ZipFile(io.BytesIO(content)) as archive:
        for member in archive.infolist():
            target = (destination / member.filename).resolve()
            if not target.is_relative_to(destination.resolve()):
                raise ValueError("unsafe bundle member path")
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, target.open("wb") as sink:
                    shutil.copyfileobj(source, sink)
    manifest_path = destination / "manifest.json"
    manifest = (json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else
                {"coverage": json.loads((destination / "coverage.json").read_text(encoding="utf-8"))})
    if cached is None:
        write_atomic(cache, content)
    return {"path": destination, "manifest": manifest, "envelope": current}


def main(argv=None):
    parser = SingleLineParser(description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--url-file", help="Read the link from a file or - for stdin")
    source.add_argument("--pages", type=Path, help="Join saved read_result_file replies in raw mode")
    parser.add_argument("--bytes", type=int, help="Expected byte count in raw mode")
    parser.add_argument("--file-id", help="Stored result file identifier in raw mode")
    parser.add_argument("--team-id", help="Space of the call that produced the raw file")
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--out")
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--work")
    parser.add_argument("--job-id", "--result-id", dest="job_id")
    args = parser.parse_args(argv)
    try:
        url = None
        if args.url_file:
            try:
                url = (sys.stdin.read() if args.url_file == "-" else
                       Path(args.url_file).read_text(encoding="utf-8")).strip()
            except (OSError, UnicodeError):
                raise ValueError("could not read link input") from None
        if args.raw:
            if not args.out:
                raise ValueError("--raw requires --out")
            destination = Path(args.out)
            part = dict(url=url, sha256=args.sha256, bytes=args.bytes, fileId=args.file_id)
            zip_result = destination.suffix.lower() == ".zip" or is_zip_part(part)
            if zip_result and args.pages is not None:
                raise ValueError("ZIP bundles are download-only")
            content = verified_file(destination, args.sha256, args.bytes)
            if content is None:
                if args.pages is not None:
                    content = read_saved_pages(part, args.pages)
                elif args.file_id:
                    results = TextResults(destination.parent, allow_pages=not zip_result)
                    content = results.get(part, download, args.team_id)
                    results.finish()
                else:
                    try:
                        content = verify_part(part, download(url))
                    except DOWNLOAD_ERRORS as error:
                        failure = download_failure(error, url)
                        if failure == "blocked":
                            raise ValueError(no_read_fallback(url)) from None
                        if failure == "expired":
                            raise LinkExpired() from None
                        raise ValueError("HTTP download failed") from None
                write_atomic(destination, content)
            print(f"raw: {destination}")
            return 0
        if not url or not args.work or args.file_id or args.team_id or args.bytes is not None:
            raise ValueError("bundle download requires --url-file and --work")
        envelope = {"bundleUrl": url, "bundleSha256": args.sha256,
                    "jobId": args.job_id or args.sha256, "status": "complete", "tool": "run_data_load_impact"}
        result = fetch_bundle(envelope, args.work)
        name = "manifest.json" if (result['path'] / "manifest.json").exists() else "coverage.json"
        print(f"bundle: {result['path']} {name}: {result['path'] / name}")
        return 0
    except ReadPages as pending:
        print(pending)
        return 3
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as error:
        message = " ".join(str(error).splitlines())
        suffix = ("; repeat the original call for fresh links"
                  if args.raw and message.startswith(("HTTP download", "S3 Error", "part SHA-256")) and not args.pages else "")
        print(f"error: {message}{suffix}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
