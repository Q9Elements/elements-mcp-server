# Acquiring Elements results

Model Context Protocol (MCP) replies contain JavaScript Object Notation (JSON) data between `[TOOL DATA START]` and `[TOOL DATA END]`. Save that parsed data. Keep the selected server, space `teamId` and reference model `refModelId` through every call and drawing hand-off.

## Result-file access check

At kickoff, when the route reads Elements evidence that can return result files, give the
requester this access check. A directly invoked skill runs it before the first such read.

> **Access check.** Elements puts large results in files on Amazon Simple Storage Service (S3)
> so your assistant can work with them without loading every row into the conversation. Your
> assistant checks the download host now. If it cannot reach the host, ask your information
> technology team to allow it. Elements can also provide files through `read_result_file`, more slowly.

Use the selected Elements connector's application programming interface (API) host when known.
Otherwise, ask which Elements instance the requester uses and use its app host. From the plugin
root in the environment that downloads the files, run
`python3 scripts/check_result_host.py --instance-host <host>`.
Exit 0 prints the reachable host. A 403 with `x-deny-reason: host_not_allowed`, an HTTP 407,
or a response body saying the host is not allowed counts as blocked (exit 3). Other HTTP statuses,
including a 403 from an unsigned request, count as reachable. Exit 2 for an unknown instance means ask Elements
support for the result-file host. Use `--url` with its `https://<host>/` address once support
provides it.

Before any result-file download, including a download by an acquisition script, use the
returned link's host as authoritative. If it differs from the checked host, or the run has
no successful check, run the script with `--url https://<host>/`, using the host from the returned
link, before downloading. Never pass the full signed link in process arguments.
Probe result-file links, excluding change-log snapshot links.
On exit 3, give the requester the exact host for their information technology team to allow.
Record it in the run's `open_items` or evidence gaps. If the run has no state or evidence file
yet, record it in the kickoff conversation. Record an unknown host the same way. Continue with
the acquisition command and use the read-through route below when the host is blocked. On a
later successful probe, clear the access open item.

## When a link cannot be downloaded

Download first. For files other than user-scoped files created by the orchestrating session, when pages must be read with `read_result_file` and your client can start a subagent and has a file system, give those reads to one running on the lowest-cost model your client offers: it calls `read_result_file` until `hasMore` is false, saves each full reply in its listed `pagesDir` (or, when none is listed, in a separate file in the run's working folder), and returns only the saved paths, `readBytes`, `totalBytes`, and any error code. Otherwise read the pages yourself as described below. Read parts only after the producing call reports `status: "complete"`. When an acquisition command exits 3 with `status: "read_pages"`, read every entry in `files` with `read_result_file`, using its `fileId` and the `teamId` of the original call (use the listed `teamId` when present). Always pass the original `teamId` when that call supplied one, including after a space switch; omit it for user-scoped files such as map templates and no-space calls. The orchestrating session reads user-scoped files it created. Follow `nextCursor` as `cursor` until `hasMore` is false. Use the default page size; if the client truncates replies, read again with `maxChars: 30000`.

Save each complete reply as a separate file in its listed `pagesDir`: copy the client-saved tool result when available, otherwise write the full reply JSON. File names do not matter. Rerun the same acquisition command unchanged; it joins and verifies the pages against available bytes and Secure Hash Algorithm with 256-bit output (SHA-256) values. A client unable to run scripts uses rows directly from page text, keeps only the first CSV header and reports that size and checksum were not checked.

A blocked host includes connection refusal or reset, DNS failure, timeout, proxy refusal, or HTTP 403 identifying a disallowed host. An expired-link 403 (`AccessDenied` or `Request has expired`) instead calls the original tool once for fresh links. For `result_not_ready`, delete the saved error reply, then call the original tool again with identical arguments. When it reports `status: "complete"`, read the fileIds that reply lists; when it reports `status: "failed"`, follow its instruction. On `result_file_not_found`, call the original tool again once with the same `teamId`, then report if still unavailable. On `invalid_cursor`, restart that file without a cursor. On `result_changed`, discard its pages and call the original tool again. Use per-object fields and smaller node ID batches for dependencies, source or access; the route instructions specify the relevant batches. A file without `fileId` has no read fallback; report the download host and the gap. For change-history snapshot links, request `as: "xml"` and `historyType: "audit_log"`; label a diff partial when a file is cut at 200,000 characters.

## Generic reads

Send `delivery: "file"` on eligible full reads. Accept small intact inline replies. A file-delivered reply or non-resumable over-budget reply is a manifest with `status`, `resultId`, `computedAt`, `totalRows`, `totalBytes`, `readCalls`, `partsTotal`, `parts` descriptors (`fileId`, `url`, `format`, `rows`, `bytes`, `sha256`, `expiresInSeconds`, `expiresAt`), `failed`, `failedTotal`, `instruction` and other result fields inline. The list key is absent inline; its rows are newline-delimited JSON (NDJSON) in the part. A `format:"json"` part contains the whole result as one JSON document. Acquire all parts and retain inline context; a trimmed resumable page carries `_truncated.nextSkip`. `scripts/acquire_result.py generic --input REPLY.json --out COMPLETE.json` performs that hydration. For a list key other than `items`, pass `--list-key` with the original list key. Use `--append` for each continuation page: it merges nested lists, joins component items by `nodeId`, and uses each current page's cursors. Any nested continuation keeps acquisition incomplete; `--node-ids ID,ID` verifies component coverage. Inspect item errors as gaps. A refusal (`_oversize.refusedInline`) is an acquisition failure; an intact informational `_oversize` marker is usable.

Whole-document row checks use the server's preferred list keys, then the largest list by serialized size. An empty selected list or a document with no list counts as one row.

Follow `hasMore`, `nextSkip` or `_truncated.nextSkip`; ordinary list offsets advance by returned row counts. Component summary inbound paging follows its cursor even after empty or short pages. `get_metadata_component.page` applies to one component's summary, not full component batches. Full component reads use batches of at most 50, `detail: "full"` and `delivery: "file"`; join trimmed batch pages by node ID. History and usage batches hold at most 50 IDs, explanations at most 25. Verify every requested ID and preserve per-item errors. Appending a component-reader reply retains the original batch's `totalItems` and records each attempt in `failureWindows`, including attempts with identical offsets and failures. A running retry clears the node's current failure and retains its earlier failure in that history. Hydrate and collect every authorized-space, reference-model, map and outline page, and acquire every package and health-detail part before making choices or deriving a model. Space-management calls take their own arguments, without generic delivery.

Poll only operations with polling states. Native jobs and explanations use `retryAfterSeconds`; outer throttling uses `retryAfter`. Running polls the same operation; apply the native failure rule below. An explanation failed with `rate_limited` receives one retry after its supplied delay (60 seconds in this contract); another failure ends the attempt and is a gap. A failed process-map generation or template copy also ends the attempt. Successful reads and writes without status are complete for that operation. Template-copy reads and writes can return running; wait on the same map's outline before proceeding. `get_process_map` complete with `empty:true` ends polling and uses the documented local-writer fallback.

## Native row jobs

`get_dependencies`, `list_metadata_by_criteria`, `get_metadata_source`, `get_access`, `run_code_search`, `list_managed_packages`, `get_org_health_detail` and `get_component_change_history` return newline-delimited JSON (NDJSON) part files in row mode. A manifest contains counts, not rows. Keep arguments identical while polling running; follow `nextPartsFrom` using `partsFrom`. Acquire each index once, in index order, under one `resultId`. When a reply has `status:"failed"` and `error.code:"result_changed"`, discard that attempt's parts, wait `retryAfterSeconds`, call again with identical arguments, at most 3 attempts in total; after the third, stop and report that the data kept changing. Other failed replies end the attempt. On `at_capacity`, retry with the same arguments after `retryAfter`. Running totals describe work so far. Completion requires status complete, every part, final row totals, completed batches and all failures. Acquire `failedFile` whenever `failedTotal` exceeds inline `failed`; preserve each failure as an evidence gap, even when that node already produced rows. An empty running acquisition without a resultId accepts its first identified reply. Established result IDs remain fixed; a changed or missing ID requires restarting the attempt. Unidentified acquisitions containing parts or rows cannot adopt a result ID.

Use `scripts/acquire_result.py native --input REPLY.json --out ROWS.ndjson` for each reply. It retains status, result identity, part descriptors and rows, counts and failure records in `ROWS.ndjson.acquisition.json`; exit 1 prints the continuation until coverage is complete. Use this sidecar for saved relationship, status and source rows. For playbook pull registers, retain these same fields plus `tool`, `nodeIds` and verified part descriptors. `skills/compare-design-to-implementation/scripts/save_pull.py ENG PULL TOOL --reply REPLY.json` acquires and updates that register. Other playbooks record the same complete envelope alongside their named parts. Empty success requires terminal completion and settled failure coverage. Source-row status/reason remains separate from job failures. Access rows are `{node,holder,access}` in default holder mode.

Dependency row calls send neither `limit` nor `skip`. Their canonical rows contain `node`, `related`, `relationshipDescription`, read/write and trigger flags; classify by `related.type`. Missing entry conditions require component or source evidence, or an explicit gap.

## Link lifetimes

Follow each descriptor's `expiresInSeconds` and verify bytes and Secure Hash Algorithm with 256-bit output (SHA-256) digest when supplied. Links are valid for the returned `expiresInSeconds`; files remain readable for about a day. Repeat identical requests for expired links; native dependencies retain their native file delivery. Link validity, storage retention and completed-result reuse are separate contracts.

## Writes and names

Every final `create_map.name` is trimmed and must contain 2-80 characters, after overrides and transformations. Every write sends at most 100 changes and at most 10 new library names. A level supports at most 150 activities and 300 lines. Split a larger scope before emitting calls. Already-authorized removals carry `confirm:true` whenever required by more than five removals or more than 30 percent of level elements; resources and attributes count.

For compare write plans with `batches`, run `scripts/manage_batches.py next PLAN.json --result FINAL.saved.json` until done. Send only the printed arguments, preview each batch, save genuine responses and repeat. Receipts are stored under `.batches/<plan-stem>/<plan-hash>/`, bound to the complete plan including its changes and base version. A replacement plan starts with its own receipts. Earlier batch idMap and version resolve later references; final batchResults retain the genuine evidence. Status writes use this same batching seam automatically.

Advance on `saved:true` or a verified unchanged no-op. Running copy, blocking validation, partial_save, save_failed and timeout are separate outcomes. Read the level and outline and reconcile resources, attachments and children before retrying an uncertain save. Recover genuine responses when available; unresolved ref/key associations stop automatic replay. A diagram read does not reconstruct the original batch idMap. `being_edited` is a dry-run warning; `lock_held` refuses the real write.
