# Reading results and identifiers

Preserve list item errors and each reader window’s root `failed` and `failedTotal` across truncation and retries. Reconcile failures by node before deriving a combined count.

Model Context Protocol (MCP) replies contain text in `content`. Parse successful JavaScript Object Notation (JSON) between `[TOOL DATA START]` and `[TOOL DATA END]`. Outer refusals have `isError:true` and unframed JSON. Read `error` first, then `message`, `flag`, `hint` and `details` when present; `missing_required_scope` and `missing_required_inputs` have no `message`.

## Files and pages

Request `delivery:"file"` for eligible reads when a file is wanted. Finished replies use a manifest regardless of size. Omit `delivery` on `get_dependencies`, `get_access` and `list_metadata_by_criteria`; their row streams use native files.

A manifest carries `status`, `resultId`, `computedAt`, `totalRows`, `partsTotal`, `parts`, `failed`, `failedTotal`, `instruction` and the page's other fields inline. Each part carries `url`, `format`, `rows`, `bytes`, `sha256`, `expiresInSeconds` and `expiresAt`. Download each part while valid for the returned `expiresInSeconds`, verify its bytes, rows and Secure Hash Algorithm 256-bit (SHA-256) digest, and follow `nextPartsFrom` as `partsFrom` until all links are acquired. Newline-delimited JavaScript Object Notation (NDJSON) lines hold the omitted list's rows; a `format:"json"` part holds the whole result. Repeat the same read once for fresh links after expiry; use the fallback below for a blocked host.

On `fileError`, consume usable inline evidence, follow supported continuation and report gaps. `_oversize.refusedInline:true` means unavailable coverage. Continue tool pages using `_truncated.nextSkip`, tool `hasMore`/`nextSkip`, and nested block cursors; a manifest covers only its call's page.

```text
- [ ] Parse success or refusal, reading error first.
- [ ] Hydrate and verify all returned parts.
- [ ] Consume each value once and follow every supported continuation.
- [ ] State remaining coverage gaps.
```

Outer refusals use `retryAfter` in seconds, including `at_capacity`, `server_busy`, `rate_limited` and `too_many_concurrent_requests`. Successful running/failed jobs use `retryAfterSeconds` when present, also in seconds. When a reply has `status:"failed"` and `error.code:"result_changed"`, discard that attempt's parts, wait `retryAfterSeconds`, call again with identical arguments, at most 3 attempts in total; after the third, stop and report that the data kept changing. Otherwise `status:"failed"` ends that attempt; report its `error`, `message` and recovery instruction, retaining a wait for any permitted later retry. Native file failures carry nested `error` objects; explanation failures carry string `error` values.

## Identifiers

Carry `teamId` for the space, `refModelId` for the reference model and `nodeId` for its node from parsed replies. Reference model and node identifiers have 24 hexadecimal characters; shape alone establishes no membership. A native file `resultId` is a separate 64-character SHA-256 computation identifier. Poll computations by repeating their producer call.

Download first. When pages must be read with `read_result_file` and your client can start a subagent and has a file system, give those reads to one running on the lowest-cost model your client offers: it calls `read_result_file` until `hasMore` is false, saves each full reply in its listed `pagesDir` (or, when none is listed, in a separate file in the run's working folder), and returns only the saved paths, `readBytes`, `totalBytes`, and any error code. Otherwise read the pages yourself as described below. Read parts only after the producing call reports `status: "complete"`. On a blocked host (connection, DNS, timeout, proxy refusal, or HTTP 403 identifying a disallowed host), when the script returns `status:"read_pages"`, read each needed `fileId` with `read_result_file`, passing the producing call’s `teamId` when supplied; use the original space’s `teamId` even after a switch. Follow `nextCursor` as `cursor` until `hasMore:false`. Use the default page size; copy a client-saved reply file or save each full JSON reply in the indicated `pagesDir`, then rerun the same command unchanged. If the client truncates a reply, reread with `maxChars:30000`. Without scripts, use page text directly, retain only the first CSV header, and state that size and checksum were not verified. An expired-link 403 (`AccessDenied` or `Request has expired`) instead calls the original tool once for fresh links. For `result_not_ready`, delete the saved error reply, then call the original tool again with identical arguments. When it reports `status: "complete"`, read the fileIds that reply lists; when it reports `status: "failed"`, follow its instruction. On `result_file_not_found`, repeat the original call once with the same `teamId`, then report failure; on `invalid_cursor`, restart the file without a cursor; on `result_changed`, discard pages and repeat the original call. For downloads without a script, use the same reads and save or consume the pages directly.
