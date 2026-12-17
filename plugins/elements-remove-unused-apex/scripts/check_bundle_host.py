#!/usr/bin/env python3
"""Check access to the host that serves the candidate inventory bundle."""

import argparse
from email.parser import BytesHeaderParser
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from result_download import blocked_response, download_only


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="Evidence bundle hostname")
    args = parser.parse_args(argv)
    host = args.host.lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", host):
        parser.error("--host requires a hostname")

    url = f"https://{host}/"
    try:
        response = subprocess.run(
            ["curl", "--disable", "--silent", "--include", "--suppress-connect-headers",
             "--max-time", "10", "--write-out", "\n%{http_code}", url],
            capture_output=True, check=False,
        )
    except OSError:
        print("check_bundle_host: could not run curl", file=sys.stderr)
        return 2
    payload, _, status = response.stdout.rpartition(b"\n")
    blocked = response.returncode != 0 or not status.isdigit() or status == b"000"
    if not blocked:
        _, _, headers_and_body = payload.partition(b"\r\n")
        headers, _, body = headers_and_body.partition(b"\r\n\r\n")
        if headers_and_body.startswith(b"\r\n"):
            headers, body = b"", headers_and_body[2:]
        blocked = blocked_response(int(status), BytesHeaderParser().parsebytes(headers), body)
    if blocked:
        print(download_only(url, "This evidence bundle"))
        return 3
    print(host)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
