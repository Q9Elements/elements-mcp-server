#!/usr/bin/env python3
"""Check access to the Elements result-file host."""

import argparse
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener


# Resolve shipped sibling modules when invoked with python3 -I.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from result_download import DOWNLOAD_ERRORS, download_failure


RESULT_HOSTS_BY_INSTANCE = {
    "q9elements.com": "production-elements-content-668783629007-eu-west-1.s3.eu-west-1.amazonaws.com",
    "us.elements.cloud": "production-elements-content-448905033567-us-east-2.s3.us-east-2.amazonaws.com",
    "ja1.elements.cloud": "jp-elements-content-466414787598-ap-northeast-1.s3.ap-northeast-1.amazonaws.com",
}
RESULT_HOSTS = {
    f"{prefix}.{instance}": host
    for instance, host in RESULT_HOSTS_BY_INSTANCE.items()
    for prefix in ("app", "api")
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # The response already proves the original host is reachable.
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance-host", help="Elements app or connector host")
    parser.add_argument("--url-file", help="Read the result-file link from a file or - for stdin")
    args = parser.parse_args()
    if args.url_file is not None:
        try:
            source = sys.stdin.read() if args.url_file == "-" else Path(args.url_file).read_text(encoding="utf-8")
            link = urlsplit(source.strip())
            host = link.hostname
        except (OSError, ValueError):
            parser.error("--url-file must be a valid result-file link")
        if link.scheme not in ("http", "https") or not host:
            parser.error("--url-file must be a valid result-file link")
    elif args.instance_host is not None:
        host = RESULT_HOSTS.get(args.instance_host.strip().lower())
        if host is None:
            print("For this instance, ask Elements support for the result-file host.")
            return 2
    else:
        parser.error("provide --url-file or --instance-host")

    blocked = False
    try:
        with build_opener(NoRedirect()).open(f"https://{host}/", timeout=5):
            pass
    except DOWNLOAD_ERRORS as error:
        blocked = download_failure(error) == "blocked"
    if blocked:
        print(host)
        print("fallback: read_result_file")
        return 3

    print(host)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
