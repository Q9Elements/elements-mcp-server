#!/usr/bin/env python3
"""Check access to the Elements result-file host."""

import argparse
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from mcp_result import classify_http_error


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
    parser.add_argument("--url", help="Result-file link, which takes priority over the instance host")
    args = parser.parse_args()
    if args.url is not None:
        try:
            link = urlsplit(args.url)
            host = link.hostname
        except ValueError:
            parser.error("--url must be a valid result-file link")
        if link.scheme not in ("http", "https") or not host:
            parser.error("--url must be a valid result-file link")
    elif args.instance_host is not None:
        host = RESULT_HOSTS.get(args.instance_host.strip().lower())
        if host is None:
            print("For this instance, ask Elements support for the result-file host.")
            return 2
    else:
        parser.error("provide --url or --instance-host")

    print(host)
    url = f"https://{host}/"
    try:
        with build_opener(NoRedirect()).open(url, timeout=5):
            return 0
    except HTTPError as response:
        if classify_http_error(response, urlsplit(url)) != 'blocked':
            return 0
    except (OSError, HTTPException):
        pass

    print("Result-file host is unreachable. Use read_result_file for files that have a fileId.")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
