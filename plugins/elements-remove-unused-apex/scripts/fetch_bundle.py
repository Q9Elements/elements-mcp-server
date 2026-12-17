#!/usr/bin/env python3
"""Download a verified evidence bundle from a presigned link on standard input."""

import argparse
import hashlib
import io
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from zipfile import is_zipfile

# Resolve shipped sibling modules when invoked with python3 -I.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from result_download import DOWNLOAD_ERRORS, download_failure, download_only, verified_file, write_atomic


class HTTPSRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("bundle redirects must use HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        url = sys.stdin.read().strip()
        link = urlsplit(url)
        if link.scheme != "https" or not link.hostname:
            raise ValueError("bundle URL must use HTTPS")
        cached = verified_file(args.out, args.sha256)
        if cached is not None and is_zipfile(io.BytesIO(cached)):
            return 0
        try:
            with build_opener(HTTPSRedirectHandler()).open(url, timeout=30) as response:
                data = response.read()
        except DOWNLOAD_ERRORS as error:
            failure = download_failure(error, url)
            if failure == "blocked":
                raise ValueError(download_only(url, "This evidence bundle")) from None
            if failure == "expired":
                raise ValueError("bundle link expired: repeat the original call once for a fresh link") from None
            raise ValueError("bundle download failed") from None
        if hashlib.sha256(data).hexdigest() != args.sha256.lower():
            raise ValueError("bundle SHA-256 does not match")
        if not is_zipfile(io.BytesIO(data)):
            raise ValueError("bundle must be a ZIP archive")
        write_atomic(args.out, data)
    except ValueError as error:
        print(f"fetch_bundle: {error}", file=sys.stderr)
        return 1
    except OSError:
        print("fetch_bundle: could not read input or write bundle", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
