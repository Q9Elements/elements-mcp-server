---
name: analyze-change-impact
description: "Produce an impact report and draft delivery backlog for a proposed Salesforce automation or schema change. Use when a requester asks to assess, compare approaches for, or resume an in-progress change-impact assessment. Do NOT use to implement the change, remove an unnamed Apex class, or uninstall a managed package."
---

# Analyze Change Impact

## What this delivers

Not saved to Elements unless you ask. The impact report is a branded five-tab page. An engagement produces `impact-report.html`, `backlog.md` and `backlog.json`. The assessment describes a proposed change; the customer implements it. Every complete run drafts the backlog. A finding is blocking only when no backlog story resolves it and it makes the change unsafe as planned. A blocking finding leads the report and appears as a flag at the top of the backlog files with its text. The backlog contains change, defect, grouped review and regression stories. Each change story's acceptance criteria define its tests, including boundary cases for the change's own condition.

## How this playbook runs

1. The playbook needs a model that follows a long procedure across a hundred or more tool calls without substituting its own judgement or narrowing the input; copies long opaque strings exactly, including signed download links, result `fileId` values, Secure Hash Algorithm, 256-bit (SHA-256) digests and node identifiers; and keeps going through several read-and-download rounds. Probe the required Elements Model Context Protocol (MCP) tools and authentication before starting. If a required tool is unavailable, stop before creating an engagement, except for `explain_metadata_components`; card 01 handles its absence as an automation-summary prerequisite stop.

   - `get_space_context` and `list_reference_models`: identify the available Elements space and org models.
   - `search_metadata`, `get_metadata_component`, `get_metadata_source`, and `list_metadata_by_criteria`: resolve targets and read model details, definitions, fields, and values.
   - `get_dependencies`: read component relationships and dependency evidence.
   - `explain_metadata_components`: check automation summaries and provide automation evidence; card 01 handles its absence as an automation-summary prerequisite stop.
   - `run_code_search`: search for possible source references outside available Apex bodies.
   - `run_data_load_impact`: assess save-driven effects of a change.

   Optional, read at delivery to find an earlier saved requirement: `list_stories_by_criteria`.

Optional, only when you ask to save: `describe_story_schema`, `create_proposed_node`, `create_stories`, `manage_story_links`.

2. Locate the engagement's `execution-state.json`. Its directory holds all run files. For a new engagement, create the directory, copy `templates/execution-state.json` and put the requester's whole input verbatim in `change_request.sentence`.
3. Read `current_state`, open its card in the dispatch table and follow it. The orchestrator alone writes the state file. Write `current_state` and `current_step` together at each transition and report where the engagement stands.

## State dispatch

| `current_state` | Card |
|---|---|
| `change-requested` | `steps/01-understand-change.md` |
| `delete-loss-open` | `steps/02-choose-approach.md` |
| `approach-open` | `steps/02-choose-approach.md` |
| `change-set-fixed` | `steps/03-trace-impact.md` |
| `impact-traced` | `steps/04-deliver.md` |
| `blocked` | `steps/05-recover.md` |
| `delivered` | Terminal: report the deliverables and stop. |

The card's final outcome applies when no earlier condition holds. Record the reason in `decisions_log` and tell the requester. An unrecognized state stops with "this state file does not match this playbook". On a later reply after delivery that accepts the save offer, run card 04 step 6; dispatch any other later reply to card 01. A reply that repeats the recorded pick or confirmation without changing it restores `delivered` and points to the existing deliverables. A reply to card 02's pending pick or `delete-loss-open` question stays on card 02.

## Shipped surfaces

- `steps/` owns procedures, requester stops and transitions.
- `data/` owns relation dispositions, order-of-execution rules and blocked causes.
- `references/method-notes.md` owns stated limits.
- `templates/` owns engagement state.
- `../../scripts/` owns bulk evidence processing, assertions and backlog files, including `existing_jobs.py` for existing-automation fit and delete-loss checks. Scripts keep bundle rows out of the main context; there are no evidence agents, and the only agent is the optional page reader in the `read_result_file` fallback.
- Most JavaScript Object Notation (JSON) card scripts take `--in <json> --out <json>`. `existing_jobs.py` uses `shortlist`, `must-judge` and `check` with named file arguments: `--change-set`, `--dependents` and `--out`; `shortlist` also accepts `--objects` and held `--definitions`, and `check` takes `--shortlist`, `--summaries` and `--judgements`. Command forms and input fields are listed in `../../scripts/README.md`.

## Human moments

- Card 01 confirms the requester's understanding and resolves applicable ambiguity in one message.
- Card 02 asks one delete-loss question for lost jobs and uncovered parts of partial jobs. The pending answer stays in `delete-loss-open`; re-entry uses saved evidence. A plain delete with nothing to ask or a `delete_anyway` answer advances to tracing. A `move` answer feeds the uncovered jobs into the normal option pick.
- Card 02 presents option evidence and asks the requester to pick when an approach needs choosing.
- Card 02 includes save-driven fire-chain evidence for each automation option before the requester picks.

Generated automation summaries are required for automation checks. Card 01 confirms the summary read for one automation on the target object; a prerequisite failure keeps the run on card 01 until the automation summaries finish. The requester says retry to re-enter card 01; the stop produces no report or backlog.

## Session contract

For the kickoff access check, use the Elements connector's application programming interface
(API) host when known. Otherwise, ask which Elements instance the requester uses and use its app
host. From the environment that downloads the files, run
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_result_host.py" --instance-host <host>`.
Exit 0 prints the reachable host. An unsigned Amazon Simple Storage Service (S3) request can return a Hypertext Transfer Protocol (HTTP) error even when reachable; a 403 with `x-deny-reason: host_not_allowed` means the host is blocked. Exit 2 means the instance is unknown; ask Elements support for the result-file host and use `--url-file -` with its `https://<host>/` address on standard input once provided. On exit 3, continue target resolution and confirmation on card 01 using text reads through the connector, which uses more context. After confirmation, if every target is a field or automation delete, continue; otherwise apply TR-01H on card 01 before any card 02 read. Tell the requester the exact host to allow because fire-chain evidence for this change is only available as a ZIP download from that host, which this assistant cannot reach. Record the host in `open_items`; on retry, probe it again, clear the access item when reachable and continue the confirmed request. If a fire-chain bundle is needed later and its host is blocked, stop on the current card and say "this evidence is only available as a download from <host>"; record the host in `open_items` and on retry probe it, clear the access item when reachable and resume with a fresh link if needed.

Use the returned link's host as authoritative. If it differs from the checked host, probe it with `--url-file -`, sending the link on standard input before downloading. Probe result-file links, excluding change-log snapshot links. An unknown host does not prevent text reads; the fire-chain bundle requires a reachable host.

Download text results first. When pages must be read with `read_result_file` and your client can start a subagent and has a file system, give those reads to one running on the lowest-cost model your client offers: it calls `read_result_file` until `hasMore` is false, saves each full reply in its listed `pagesDir` (or, when none is listed, in a separate file in the run's working folder), and returns only the saved paths, `readBytes`, `totalBytes`, and any error code. Otherwise read the pages yourself as described below. Read parts only after the producing call reports `status: "complete"`. When a text-result script exits 3 with `status:"read_pages"`, for each listed file call `read_result_file` with its `fileId` and the `teamId` of the original call, then pass `nextCursor` as `cursor` until `hasMore` is false. Use the default page size; copy each client-saved full reply into that file's `pagesDir`, or write each full reply JSON to a separate file there. If the client truncates replies, read again with `maxChars:30000`. Rerun the same command unchanged; the script joins pages and checks available byte counts and checksums. Apply this to every needed part and `failedFile`; retain `fileId` and available `bytes` and `sha256` in saved replies and manifests. If a client cannot run scripts, use rows from page text, keep the CSV header only from the first page, and state that size and checksum were not checked. A file without `fileId` has no read fallback. A 403 with `AccessDenied` or `Request has expired` means an expired link: repeat the original call once for fresh links. For `result_not_ready`, delete the saved error reply, then call the original tool again with identical arguments. When it reports `status: "complete"`, read the fileIds that reply lists; when it reports `status: "failed"`, follow its instruction. On `result_file_not_found`, repeat the original call once with the same `teamId`, then report if still missing. On `invalid_cursor`, restart that file without a cursor. On `result_changed`, discard its pages and repeat the original call. The ZIP fire-chain bundle has no `fileId` and no read fallback.

Use customer language in chat, report and backlog. Each `reads` entry records its `tool` for citations. Record every requester choice and orchestrator default in `decisions_log` with `who`, `what`, `evidence` and `date`. Copy node identifiers from tool rows; never retype them. Pass `teamId` from `get_space_context` on every later Elements call and use the chosen completed-sync model's `refModelId`; do not switch the active space. Read every `authorized` page. Batch set reads to each tool's input maximum: `get_dependencies` 1,000 node ids, `get_metadata_source` 5,000, `get_metadata_component` 50 and `search_metadata` 20 queries.

For set reads, request one batch, acquire and checksum it using the procedure above, then request the next, polling `running` and waiting `retryAfterSeconds` before polling again. A scripted check that cannot run on its full input is recorded in `analysis.checks_not_run` as `{check, card, reason, tab}` with its reason, never replaced by the session’s own reading; the backlog still drafts. On `complete`, download each part before its `expiresInSeconds` expires with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/fetch_bundle.py" --raw --url-file - --file-id <fileId> --team-id <teamId> --sha256 <digest> --out <parts dir>/part-<index>.<format>`, send the link on standard input, omit `--team-id` when the original call omitted it, check its `sha256` checksum and confirm the downloaded row count matches `totalRows`. Save each reply as `{"_call":{"nodeIds":[...]},"response":<reply>}` for calls with `nodeIds`, or `{"_call":{"nodeId":"..."},"response":<reply>}` for a single-node call. The session may instead save a minimal manifest: `{"_call":{<original arguments>},"resultId":"<resultId>","totalRows":<count>,"parts":[{"index":0,"fileId":"<fileId>","url":"<url>","format":"ndjson","sha256":"<digest>","rows":<count>,"expiresInSeconds":<seconds>}]}`. Keep every part with its original index and format; retain `failed`, `failedTotal`, `failedFile`, `partsTotal` and `nextPartsFrom` when supplied. The normalizer infers `partsTotal` from the complete part list when omitted. Then pass the reply and parts list to `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/normalize_reads.py" <tool> <reply.json> [...] --work <work dir> --parts-dir <parts dir>`. Use the printed folder containing the normalized tool files (`dependents.csv`, `rows.ndjson`, `nodes.ndjson`, `index.csv` and `definitions/`) and `manifest.json`. Continue with `partsFrom: nextPartsFrom`. If a part link is stale, make one identical re-call to refresh it. If `resultId` changes between replies, discard held parts and restart with the new result. Never pass `limit`, `skip`, `format:"json"` or `delivery` to a files-only call. A refusal has `isError:true` and a JSON `error` code; read the code first. A failed job has `status:"failed"` and its code at `error.code`. When `error.code` is `result_changed`, discard that attempt's parts, wait `retryAfterSeconds`, and call again with identical arguments, at most 3 attempts in total; after the third, stop and report that the data kept changing. Re-read `failed[]` nodes marked `retryable` using only their ids. Read totals from `totalRows` and the synthesized `manifest.json`; read fire-chain coverage from `coverage.json` and other failed-node coverage from `failed[]`. Retry a transient failed read once; `data/blocked-causes.csv` controls recovery. When a card resumes from card 05 and its required read succeeds, clear `blocked` before advancing; if it fails, preserve `blocked.retried=true` so recovery delivers incomplete. Every card 03 entry reruns that whole card. A script assertion failure is repaired before advancing.
