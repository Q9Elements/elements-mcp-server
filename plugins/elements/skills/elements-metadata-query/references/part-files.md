# Part-file acquisition

1. Page mode returns JavaScript Object Notation (JSON) in newline-delimited form (NDJSON) by default,
   or comma-separated values (CSV) with `format: "csv"`. A native envelope carries `status`,
   `resultId`, `totalRows`, `partsTotal`, `parts`, and `failed`; completion adds `computedAt`.
   Part descriptors carry `index`, `url`, `format`, `rows`, `bytes`, `sha256`, and
   `expiresInSeconds`. Verify `sha256` using Secure Hash Algorithm 256-bit (SHA-256).
2. Keep space, `refModelId`, types or saved-view selector, filters, columns, sort, mode, and
   format fixed. Save each `(resultId, index)` once in index order, preventing duplicate rows.
   Use a dedicated output directory per query. If `resultId`, an observed `computedAt`, or an
   acquired checksum changes, discard earlier acquisition before joining; mixing computations
   produces an unsound result. The script records each part's reply provenance. Confirm running parts
   against completed descriptors (format, bytes, digest and rows) before joining. Retained parts must
   share the completed `computedAt`; without it, only descriptors in the current completed reply
   establish coherence. Exit 3 requests the first missing or unconfirmed index.
3. Pass returned `nextPartsFrom` exactly as `partsFrom` (initial cursor zero). While running,
   wait `retryAfterSeconds` (30 seconds if absent) before the next call. A missing cursor while
   running means wait for more parts, preventing premature completion. Even a cursor beyond the
   available parts returns a successful envelope; follow its instruction or request missing indices.
4. When a reply has `status:"failed"` and `error.code:"result_changed"`, discard that attempt's parts, wait `retryAfterSeconds`, call again with identical arguments, at most 3 attempts in total; after the third, stop and report that the data kept changing. Otherwise stop on `status: "failed"`, preserving nested `error`, `message`, and any `retryAfterSeconds`
   for a deliberate later retry. At complete, verify every index through `partsTotal - 1`, each
   descriptor's bytes, digest and rows, then reconcile the row sum with `totalRows`. `totalItems`
   counts matching metadata nodes; running `totalRows` and `partsTotal` cover finished batches.
   Example: `totalItems: 7`, `totalRows: 7`, `partsTotal: 2`, parts of 4 and 3 rows means seven
   matching metadata nodes. Report any discrepancy instead of claiming full coverage.
5. Reconcile inline `failed`, `failedTotal`, and downloaded `failedFile`. If the total exceeds
   inline failures and the file is absent, repeat the read and report incomplete failure details.
   Report accounted failures as partial coverage even when all parts verify. When retrying a
   component with `rowsWritten`, remove its partial rows before merging the reread to avoid
   duplicates.
6. Every CSV part has a header. Join in index order with one header; count parsed records after
   the header, including quoted multiline fields. NDJSON row counts are line counts.

## Run the validator

Check `python3 --version`. Install Python 3 from python.org or the runtime's package manager if
available; the script needs only its standard library. Save each parsed, hydrated native page
as a JSON file. Run the command in workflow step 3 with the newest reply, or supply several
reply files in acquisition order. It caches verified parts and state in the dedicated output
directory and creates `part-INDEX.ndjson` or `part-INDEX.csv`, then `rows.ndjson` or `rows.csv`.
An empty result creates an empty `rows.ndjson`. It also verifies and saves `failed.ndjson` when
provided. Read exit codes and next actions in `python3 scripts/fetch_parts.py --help`.
Only exit 0 establishes complete, verified acquisition; read its failure report before presenting.
Every invocation removes the joined output first, so a failed attempt cannot leave a stale
success. On a nonzero exit, apply the named fix or continuation and rerun with the fresh reply
until it passes.

Download first. When pages must be read with `read_result_file` and your client can start a subagent and has a file system, give those reads to one running on the lowest-cost model your client offers: it calls `read_result_file` until `hasMore` is false, saves each full reply in its listed `pagesDir` (or, when none is listed, in a separate file in the run's working folder), and returns only the saved paths, `readBytes`, `totalBytes`, and any error code. Otherwise read the pages yourself as described below. Read parts only after the producing call reports `status: "complete"`. On a blocked host (connection, DNS, timeout, proxy refusal, or HTTP 403 identifying a disallowed host), when the script returns `status:"read_pages"`, read each needed `fileId` with `read_result_file`, passing the producing call’s `teamId` when supplied; use the original space’s `teamId` even after a switch. Follow `nextCursor` as `cursor` until `hasMore:false`. Use the default page size; copy a client-saved reply file or save each full JSON reply in the indicated `pagesDir`, then rerun the same command unchanged. If the client truncates a reply, reread with `maxChars:30000`. Without scripts, use page text directly, retain only the first CSV header, and state that size and checksum were not verified. An expired-link 403 (`AccessDenied` or `Request has expired`) instead calls the original tool once for fresh links. For `result_not_ready`, delete the saved error reply, then call the original tool again with identical arguments. When it reports `status: "complete"`, read the fileIds that reply lists; when it reports `status: "failed"`, follow its instruction. On `result_file_not_found`, repeat the original call once with the same `teamId`, then report failure; on `invalid_cursor`, restart the file without a cursor; on `result_changed`, discard pages and repeat the original call. For downloads without a script, use the same reads and save or consume the pages directly.
