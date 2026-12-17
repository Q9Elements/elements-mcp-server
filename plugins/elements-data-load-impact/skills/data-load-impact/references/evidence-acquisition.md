# Evidence acquisition

Elements supplies configuration evidence. Customer files remain on the customer's machine. In a
verified rehearsal sandbox, the playbook may create temporary load-user logging records, run the
ratified small test batch through the customer's Salesforce command-line interface (sf CLI), and
remove its own logging records. It does not change Salesforce metadata or Elements content.

## Result-file host reachability

Use the Elements Model Context Protocol (MCP) connector's application programming interface (API)
host when known. Otherwise, ask the owner which Elements instance they use and use its app host.
From the environment that downloads the files, run
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_result_host.py" --instance-host <host>`.

Exit 0 prints the reachable host. An ordinary Hypertext Transfer Protocol (HTTP) 403 from an unsigned Amazon Simple Storage Service (S3) request counts as reachable; a 403 identifying the host as not allowed does not. Exit 2 for an unknown instance
means ask Elements support for the result-file host. Use `--url-file -`, sending its `https://<host>/` address on standard input
once support provides it.

Before downloading a result file, treat the host in its returned Uniform Resource Locator (URL) as authoritative. If it differs from the checked host, probe it with `--url-file -`, sending the link on standard input. Exit 3 means a blocked host. At kickoff, a blocked check records the host in `open_items` and takes the TR-06 self-loop on `ready` if no earlier outcome applies: "This evidence is only available as a download from <host>." Ask the owner's information technology team to allow that host. During acquisition, a blocked host for a ZIP bundle or metadata source stops on the current card with the same reason; retry the probe and resume with a fresh link when reachable. An unknown host goes in `open_items`; ask Elements support for it.

## Text result fallback

Download text results first. When pages must be read with `read_result_file` and your client can start a subagent and has a file system, give those reads to one running on the lowest-cost model your client offers: it calls `read_result_file` until `hasMore` is false, saves each full reply in its listed `pagesDir` (or, when none is listed, in a separate file in the run's working folder), and returns only the saved paths, `readBytes`, `totalBytes`, and any error code. Otherwise read the pages yourself as described below. Read parts only after the producing call reports `status: "complete"`. For criteria and component results and order-of-execution narratives, when a download is blocked or a text-result script exits 3 with `status: "read_pages"`, call `read_result_file` for each needed `fileId`, passing the original call's `teamId`. Follow `nextCursor` as `cursor` until `hasMore` is false. Use the default page size; copy each client-saved complete reply into the script's listed `pagesDir`, or save each full JSON reply there. If the client cuts replies short, read again with `maxChars: 30000`. Rerun the same command; it joins and verifies the pages. An agent reading a result directly uses the page text and reports that size and checksum were not checked; retain only the first CSV header. If a file has no `fileId`, stop and name its host because it has no read fallback.

For `result_not_ready`, delete the saved error reply, then call the original tool again with identical arguments. When it reports `status: "complete"`, read the fileIds that reply lists; when it reports `status: "failed"`, follow its instruction. For `result_file_not_found`, repeat the original call once with the same `teamId`, then report a repeated failure. For `invalid_cursor`, restart that file without a cursor. For `result_changed`, discard its pages and repeat the original call. An expired link (`AccessDenied` or `Request has expired`) makes `part_files.py` and `source_files.py` exit 6; repeat the identical original call once for fresh links. The bundle downloader reports an expired link on exit 1. ZIP bundles and metadata source used by the bypass audit remain download-only; never page through source contents.
## Complete analysis bundles

Each `run_data_load_impact` call contains one target and runs serially. Poll a `running` response
with identical arguments after `retryAfterSeconds`. For `fire_chain_analyses_at_capacity` or
`server_busy` refusals, wait `retryAfter` and retry within the poll cap; refusal replies use
`retryAfter`, while running or retryable failed replies use `retryAfterSeconds`. Retry a failed
reply with `retryAfterSeconds` using the identical arguments. If transport fails without a tool
reply, wait 60 seconds and retry the identical call within the poll cap. A `complete` response
provides a URL valid for the returned `expiresInSeconds` and a 256-bit Secure Hash Algorithm (SHA-256) digest. Download
immediately, verify the digest, save the response envelope without the URL, and unpack all files.
On expiry, repeat the identical call for a fresh URL. If the host is blocked, stop: "This evidence is only available as a download from <host>." A partial or digest-mismatched bundle is not
evidence. Do not retry `bundle_too_large`; record an internal open item and take the card's default
outcome.

## Customer-side evidence

`load_input_prep.py` reads local CSV or SOQL-result files and emits aggregate-only JavaScript Object
Notation (JSON). Its `slice` command also writes the first 200 source rows to a local rehearsal
batch file; only the header names, written row count, and output line ending reach the model.
`rehearsal_fired.py` reads local debug logs and same-job success and error CSV files,
compares their row counts with the loaded batch count, and emits only automation names, types, fire
counts, processed-log count, completeness, and aggregate result counts.
Card 06 checks local parameter fidelity before asking for an alias. It selects the sf CLI path only
after confirming the alias is a sandbox and its Bulk API 2.0
command matches the ratified API, operation, server-managed batch size, and parallel concurrency.
Parent grouping sorts the sliced batch and works on either path. Before each load it names the checklist actions and the authenticated CLI user
every load-user bypass must cover, then waits for the customer's `applied` reply. It stores fetched
same-job results and load-user logs under `work/rehearsal/`, then removes only the trace flag and
debug level it created. A failed removal reports the leftover record identifier. On the manual path,
the customer supplies those same-job files. The orchestrator reads paths and aggregate script output,
never raw logs or result
files. The success file lists created identifiers for the customer's test-record cleanup.
Card 02 makes one `list_metadata_by_criteria` Field call per target object, with one
`parent_object eq` filter, and joins the saved replies with `part_files.py join`. The exporter reads
those files. Card 03 calls `list_metadata_by_criteria` with `metadataList: ["Duplicate Rule"]`,
joins its saved replies with `part_files.py join`, and retains active rules on target objects by
`parentObject` and `nodeDetails.active`. While either criteria call is `running`, poll after
`retryAfterSeconds`. A refusal uses `retryAfter`, not `retryAfterSeconds`; wait that returned
duration and retry within `poll_cap`. This includes `at_capacity`, `rate_limited`,
`too_many_concurrent_requests`, and server-level `server_busy` refusals. Run all analysis and
criteria calls serially. Save each reply as
`{"savedAt": "<International Organization for Standardization (ISO) 8601 date and time in Coordinated Universal Time (UTC)>", "tool": "<original tool name>", "reply": <tool reply>}`. Follow `nextPartsFrom` until the result
has no more parts. For managed-trigger receipts, card 03 calls `search_metadata` by trigger name
and Apex Trigger type, then records each managed namespace from the result path under its target
object. The orchestrator never opens source files.
