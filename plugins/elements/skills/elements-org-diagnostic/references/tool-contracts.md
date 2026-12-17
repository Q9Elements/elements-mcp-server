# Diagnostic tool contracts

Model Context Protocol (MCP) success text encloses JavaScript Object Notation (JSON) between `[TOOL DATA START]` and `[TOOL DATA END]`. Parse that payload, then resolve file delivery before interpreting it.

## Ownership and identifiers

| Owner | Responsibility |
|---|---|
| Caller | Select space and reference model, preserve returned identifiers and arguments, acquire files and pages, report gaps. |
| Dispatcher | Authorize space and scope, frame replies, apply file delivery and response budgeting. |
| Health tools | Enforce area/chart permissions, compute counts, rows, and pagination. |
| Local merger | Validate acquired row objects and expected counts; report duplicate keys. |

A summary's `detail.nodeId` identifies its drillable object; a drill row's `nodeId` identifies the returned component. A fallback summary `key` with `detail:null` is a display key. Select drill targets from returned detail.

## Authorization and refusal handling

Refusals use `isError:true` and unframed JSON. Read `error`, then optional `message`, `flag`, `hint`, and relevant `reason`/`details`. Preserve exact returned text. `missing_required_scope` carries `requiredScope`; `missing_required_inputs` carries `missingInputs` and `inputDescriptions`; both omit `message`.
When a hint directs a space switch, resolve the user's intended authorized space through `get_space_context`, announce the switch, call `set_active_space`, and retry there. The reference model permission remains a separate check.

| Condition | Code, message, and action |
|---|---|
| `feature_not_enabled`, `Elements MCP is not enabled for this space` | select a granted eligible space. |
| `feature_not_enabled`, `Requires a Pro Plus space` | It means the Space needs a Core or Advanced Metadata Management plan or must be a consulting Space; an expired trial does not qualify. |
| `feature_not_enabled`, other returned message | Quote the returned message verbatim and suggest the user contact their Elements representative. |
| Ambiguous space | `active_space_required`, `This OAuth token is authorized for multiple Elements spaces. Call get_space_context, choose one, and pass its teamId into the next tool call.` Resolve the returned authorized space. OAuth means Open Authorization. |
| Unauthorized space | `unauthorized_space`, `The requested teamId is not authorized for this OAuth token.` Read authorized spaces. |
| Missing/invisible reference model | `not_found`; confirm the identifier and caller's reference model view access. |

`tools/list` checks flags across granted spaces/modes. A listed tool can refuse the selected space or reference model. For outer `rate_limited`, `server_busy`, or `at_capacity`, wait returned `retryAfter` seconds and retry the same call sequentially. Without a delay, report incomplete evidence. Tools absent from the list also leave evidence unavailable.

## Calls and response fields

| Tool | Contract used here |
|---|---|
| `get_space_context` | `{}` initially. Authorized-space pages use `skip` 0–100000, `pageSize` 1–100 (default 50). Read `active`, `isSet`, `authorized[].{teamId,name,role,state,isDefault,isActive}`, `pagination.{skip,pageSize,totalItems,numPages,hasMore}`. Consume all pages before claiming an exhaustive list, advancing by actual acquired spaces. `isSet` identifies explicit session selection; `active` can be an automatic fallback. |
| `set_active_space` | Required authorized `teamId`; returns `activeTeamId`, `name`, `role`. |
| `list_reference_models` | Optional `teamId` selects an authorized space; omission uses the active/default space. Requires `mcp:spaces:read` and an unsuspended space. Returns `activeSpace.{teamId,name}`, `referenceModels[].{refModelId,name,status,role,syncRecency}`, `count`; the list is unpaged. |
| `understand_org_health` | Only governance accepts `fromDate`/`toDate`. Only ranked object areas accept `skip` 0–100000 and `limit` 1–200 (default 50), returning nested `pagination.{totalItems,pageSize,numPages,skip,hasMore}`. `cacheAge` is seconds since assembly; `dataAsOf` is the last successful sync. `syncRecency` describes the latest sync; flag `metadataSyncStatus:"failed"`. With `delivery:"file"`, `items` are in a newline-delimited JSON (NDJSON) part while `area`, `cacheAge`, and `dataAsOf` remain inline. For flows, `flows_by_type.total` plus `unclassified` reconciles with the Flow count in `automation_by_type` when supplied. |
| `get_org_health_detail` | Required `refModelId`, `chartType`; optional `teamId`, `detail:"summary"|"full"` and slice arguments. Returns slice metadata and native part files containing lean rows `{nodeId,name,apiName,sfType,status}`; full detail expands node data. Field rows add `percentFilled`. Acquire every part, following `nextPartsFrom` as `partsFrom`; `totalRows` counts rows. Omit `limit`, `skip`, and `delivery`. |

## Object analytics

`field_population` ranks objects by adoption gap: returned `zero + below25` band values. Its `total` sums field-band counts. For example, 12 zero-filled plus 8 below-25-percent fields gives a gap of 20. Labels such as `Case . Standard` combine the object name and field category; display them readably as `Case (Standard fields)`. Preserve both parts and the original label in saved evidence. Bands and object node arguments are in the drill recipes.
`object_dependencies` ranks objects by summed dependency touchpoints. Each breakdown has `{key,value,nodes}`: `value` counts references, `nodes` counts distinct components for that type. Summary counts can exceed drill component counts. Read the returned drill total as its list size.
Default example of a parsed summary item: `{"key":"bbbbbbbbbbbbbbbbbbbb0320","label":"Example__c","total":20,"detail":{"chartType":"field_population","nodeId":"bbbbbbbbbbbbbbbbbbbb0320"},"breakdown":[{"key":"zero","value":12},{"key":"below25","value":8},{"key":"below50","value":0},{"key":"below75","value":0},{"key":"above75","value":0}]}`. Identifiers are fabricated.

## File delivery and row paging

Download first. When pages must be read with `read_result_file` and your client can start a subagent and has a file system, give those reads to one running on the lowest-cost model your client offers: it calls `read_result_file` until `hasMore` is false, saves each full reply in its listed `pagesDir` (or, when none is listed, in a separate file in the run's working folder), and returns only the saved paths, `readBytes`, `totalBytes`, and any error code. Otherwise read the pages yourself as described below. Read parts only after the producing call reports `status: "complete"`. For a blocked host, connection or proxy failure, an unavailable network tool, or when the fetch script returns `status:"read_pages"` (exit 3), read each needed part and `failedFile` by `fileId` with `read_result_file`, passing the producing call's `teamId` when it had one (use its resolved space otherwise; omit it for user-scoped files). Follow `nextCursor` as `cursor` until `hasMore:false`. For scripts, save each full JSON reply, or copy the client's saved tool-result file, into the listed `pagesDir`, then rerun the same command unchanged. Use the default page size; if the client truncates replies, reread with `maxChars:30000`. Without a fetch script, join page text in order as Unicode Transformation Format 8-bit (UTF-8) without added bytes and verify the descriptor's byte count, checksum and rows. A client without scripts can use page text directly, retain only the first comma-separated values (CSV) header, and disclose that size and checksum were not checked. An expired link (`AccessDenied` or `Request has expired`) calls for one fresh original call. For `result_not_ready`, delete the saved error reply, then call the original tool again with identical arguments. When it reports `status: "complete"`, read the fileIds that reply lists; when it reports `status: "failed"`, follow its instruction. On `result_file_not_found`, repeat the original call once with the same `teamId`, then report; on `invalid_cursor`, restart the file without a cursor; on `result_changed`, discard pages and repeat the original call.

A `delivery:"file"` reply, including a fitting reply, and any over-budget reply that is not a resumable page is a manifest with `status`, `resultId`, `computedAt`, `totalRows`, `partsTotal`, `parts`, `failed`, `failedTotal`, `instruction`, and other page fields inline. Each part has `url`, `format`, `rows`, `bytes`, `sha256`, `expiresInSeconds`, and `expiresAt`. The list key is absent inline: read its rows from the newline-delimited JavaScript Object Notation (NDJSON) part. A `format:"json"` part contains the whole result as one JSON document. Download links while valid for the returned `expiresInSeconds`, verify bytes, checksum and rows, and repeat the call once for fresh links after expiry. Follow `nextPartsFrom` as `partsFrom` to hydrate the page. Each reply lists at most 25 links.

For native drills, acquire all parts and reconcile `totalRows`.

Failed reacquisition leaves coverage incomplete.
On `fileError`, consume usable parts and inline evidence; report remaining gaps. If `_oversize.refusedInline:true`, retry once with `delivery:"file"`; if it repeats, narrow the request and report incomplete evidence.

For a default object analysis, acquire only the first ranked page. Report the acquired row count and the returned `pagination.totalItems` when available.

For an exhaustive run, advance with the returned `nextSkip` or `_truncated.nextSkip` when present. Otherwise advance from the returned `skip` by the number of fully acquired rows. Continue while `hasMore:true` and acquired rows are below `totalItems`. Stop at `hasMore:false` or the total, then reconcile coverage. With 201 objects and 200 acquired at `skip:0`, continue at `skip:200`. Handle a stalled cursor or missing page using the [Exhaustive corpus](exhaustive-corpus.md) procedure.
