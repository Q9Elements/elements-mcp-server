# Access, results, and search continuation

Use this reference on a refusal, oversized response, incomplete schema read, or search page.
The requirements table in [SKILL.md](../SKILL.md#requirements-and-results) owns scopes and roles.
Reference model reads require `refModelId`, including a type-only `describe_metadata_schema` call.

## Refusals and Space selection

Model Context Protocol (MCP) successes contain JavaScript Object Notation (JSON) between
`[TOOL DATA START]` and `[TOOL DATA END]`. Outer refusals have `isError:true` and unframed JSON.
Read the refusal code before quoting any returned message; `missing_required_scope` and
`missing_required_inputs` have no `message`. An accepted job with `status:"failed"` is a separate
failure shape. When a reply has `status:"failed"` and `error.code:"result_changed"`, discard that attempt's parts, wait `retryAfterSeconds`, call again with identical arguments, at most 3 attempts in total; after the third, stop and report that the data kept changing. Otherwise stop that attempt and report its nested `error`, `message`, and conditional retry hint.

| Condition | Code and returned message or action |
|---|---|
| Missing MCP flag | `feature_not_enabled`: `Elements MCP is not enabled for this space` |
| `feature_not_enabled`, `Requires a Pro Plus space` | The Space needs a Core or Advanced Metadata Management plan or must be a consulting Space; an expired trial does not qualify. |
| Definition or dependency write without Space admin | `access_denied`: `Requires space admin rights in this space.` |
| Missing or invisible reference model | `not_found`; quote the returned message unchanged |
| Visible reference model without edit access for values | `access_denied`; quote the returned message unchanged |
| Space unresolved for a multi-space token | `active_space_required`; resolve the intended authorized Space |
| Unauthorized explicit `teamId` | `unauthorized_space`: `The requested teamId is not authorized for this OAuth token.` |

Open Authorization (OAuth) tokens can cover several Spaces. Pass the intended `teamId`, or on
`active_space_required` use [elements-spaces](../../elements-spaces/SKILL.md) to resolve it.
Preserve `error`, `flag`, `message`, and any `hint`. A switch hint can accompany any missing required
flag when another granted Space satisfies all flags for that tool and mode. Follow it only for
the user's intended environment: resolve with `get_space_context`, announce a session change,
then use `set_active_space` and retry. Space selection does not grant resource permission.

For `filter_depends_on_written_value`, preserve `operationIndex`, `writtenByOperationIndex`,
and `metafieldId`. The message is `Operation <operationIndex> filters on MetaField <metafieldId>, which operation <writtenByOperationIndex> writes in this call; filters resolve before any write, so nothing was written. Send the filtered operation in a separate call after this one.` Split and send the earlier writes before the filtered operation.

For `package_not_found`, preserve `allowedValues` and the requested namespace. Preserve the returned message and sorted prefixes; choose the canonical namespace from `allowedValues` or `list_managed_packages`.

## Hydration and ordinary delivery

A `delivery:"file"` reply and a non-resumable over-budget reply use a manifest with
`status`, `resultId`, `computedAt`, `totalRows`, `partsTotal`, `parts`, `failed`, `failedTotal`,
`instruction`, and other page fields inline. Each part carries `url`, `format`, `rows`, `bytes`,
`sha256`, `expiresInSeconds`, and `expiresAt`. The list key is absent inline; newline-delimited
JSON (NDJSON) lines hold its rows. A `format:"json"` part holds the whole result. A manifest
covers only its page. Follow `nextPartsFrom` as `partsFrom` to acquire all links.

Download parts while valid for the returned `expiresInSeconds`; verify bytes, rows and Secure
Hash Algorithm 256-bit (SHA-256) digest. Repeat the same read once for fresh links after expiry; for a blocked host use the fallback below. Unavailable evidence is not a zero-node result.
On `fileError`, consume usable inline evidence, follow supported continuation and report gaps.
`_oversize.refusedInline:true` leaves coverage incomplete.

For definitions or dependencies still incomplete after hydration, repeat `get_metafields` narrowed
with returned `implementationId` and `metafieldId`. For native criteria parts, use the
[criteria file loop](bulk-writes.md#criteria-file-loop).

## Search limits and continuation

Use `search_metadata` for individual judgement cohorts. Pass required `refModelId` and 1–20
`queries`. Trim generated terms and discard or replace variants outside 2–256 characters.
A short term refuses the whole request with `invalid_input` and
`Input does not satisfy the tool schema: queries.<index>: Search for at least 2 characters.`
The detail identifies the failing array position. If no usable term remains, ask for a keyword.

Optional `sfType` is at most 64 characters. With inline delivery, `limit` is 1–200 (default 50); integer `skip` is
0–100000 (default 0). Results merge and deduplicate all query variants. Returned `nodes` include
`nodeId`, `name`, `apiName`, `sfType`, and `path`; paging fields are `count`, `totalItems`,
`pageSize`, `numPages`, `skip`, and `hasMore`. `totalItems` counts all matches.

With inline delivery, follow an actual `_truncated.nextSkip` when returned; otherwise, while
`hasMore` is true, advance `skip` by hydrated `nodes.length`. Keep the query arguments fixed.

With `delivery:"file"`, omit both `skip` and `limit`: either supplied parameter is refused.
The result covers every match and can first return `status:"running"`; wait `retryAfterSeconds`
and repeat identical arguments until complete. Hydrate every part, following `nextPartsFrom`
as `partsFrom`, including after completion. Use `totalRows` for full-result accounting and
deduplicate by `nodeId`. Follow the failed-job and `result_changed` recovery above.

## Identifier domains

Carry identifiers from parsed responses: `teamId` selects a Space, `implementationId` selects
the shared MetaField schema, `refModelId` selects a reference model, and `nodeId` selects a node.
Definition and option `id` values select fields and values. Criteria `resultId` identifies a file
result and stays in local acquisition accounting, rather than becoming an input selector.

Download first. When pages must be read with `read_result_file` and your client can start a subagent and has a file system, give those reads to one running on the lowest-cost model your client offers: it calls `read_result_file` until `hasMore` is false, saves each full reply to one file per page in the run's working folder, and returns only the saved paths, `readBytes`, `totalBytes`, and any error code. Otherwise read the pages yourself as described below. Read parts only after the producing call reports `status: "complete"`. On a blocked host (connection, DNS, timeout, proxy refusal, or HTTP 403 identifying a disallowed host), when the download fails, read each needed `fileId` with `read_result_file`, passing the producing call’s `teamId` when supplied; use the original space’s `teamId` even after a switch. Follow `nextCursor` as `cursor` until `hasMore:false`. Use the default page size; copy a client-saved reply file or save each full JSON reply as separate files, or use the page text directly. If the client truncates a reply, reread with `maxChars:30000`. With a shell, join the text and verify bytes and checksum against the descriptor; otherwise use page text directly, retain only the first CSV header, and state that size and checksum were not verified. An expired-link 403 (`AccessDenied` or `Request has expired`) instead calls the original tool once for fresh links. For `result_not_ready`, delete the saved error reply, then call the original tool again with identical arguments. When it reports `status: "complete"`, read the fileIds that reply lists; when it reports `status: "failed"`, follow its instruction. On `result_file_not_found`, repeat the original call once with the same `teamId`, then report failure; on `invalid_cursor`, restart the file without a cursor; on `result_changed`, discard pages and repeat the original call.
