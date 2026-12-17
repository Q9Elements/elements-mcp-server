# Bundle acquisition commands

`check_bundle_host.py --host HOST` probes the bundle hostname with curl. A plain
Hypertext Transfer Protocol (HTTP) 403 shows that the host is reachable. A 407,
policy denial or blocked connection, including curl exit 56, exits 3 and names the host
that serves the required download.

`fetch_bundle.py --sha256 HEX --out FILE.zip` reads `bundleUrl` from standard
input. It verifies the Secure Hash Algorithm, 256-bit (SHA-256) digest and writes
the ZIP archive for local extraction. Reruns reuse a verified output archive. A blocked download exits 1 with the
bundle host. For an expired link, repeat the original tool call once.
Candidate inventory evidence stays local and is available only by download.
