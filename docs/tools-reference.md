# Tools reference

The Elements Model Context Protocol (MCP) server exposes 64 tools. Which tools you see depends on the Spaces you authorize. Role requirements, such as Space admin or Author, and access to a named reference model, diagram, or view are checked when you call a tool; a call without required access is refused with `access_denied`.

In tables with a required inputs column, it names the required selection or the required fields. Other optional fields are described by the tool schema. All data tools accept a Space override, and read tools accept `delivery` where supported. Read `delivery` behavior in [Large results](#large-results).

The Metadata table lists the add-on required by a tool. Roles and access to a named resource are checked when you call a tool.

These labels describe the Model Context Protocol (MCP) annotation each tool sends. **Read-only** means `readOnlyHint: true`; **Writes to Elements** means `readOnlyHint: false` and `destructiveHint: false`; **Destructive in Elements** means `readOnlyHint: false` and `destructiveHint: true`. Whatever its label, every tool reads and changes only data stored in Elements, the Elements database: diagrams, MetaFields, saved views, proposed nodes, Spaces, stories and requirements and their links to metadata, and this connection's authorization. No tool writes to, deploys to, or deletes anything in a Salesforce org.

- `import_diagram` replaces the DRAFT levels of one diagram that match levels in an imported ZIP file. Without `confirm: true`, it changes nothing and returns a preview of the levels it would replace. It updates the DRAFT only; publishing remains a person's action in the Elements user interface.
- `manage_diagram` can remove activities, lines, notes, and text boxes from one diagram level. Removing an activity also removes its attachments and links. Removing more than 5 elements or 30% of a level requires `confirm: true`. Removing an activity with a child level requires `confirmDrilldownRemoval: true` and sends the child level to the recycle bin. Each agent session leaves a history entry of the level before its first change.
- `update_metafield`: narrowing which metadata types a MetaField applies to, or removing options, irreversibly deletes those values from every node that holds them across every reference model in the implementation. The tool first returns a preview of affected nodes and applies the change only when repeated with `confirm: true`.
- `set_story_fields` overwrites the listed fields on stories or requirements. Without `confirm: true`, it changes nothing and returns a preview.
- `remove_story_links` removes links between stories or requirements and Salesforce metadata nodes, including each link's note, outcome, status and groups. Without `confirm: true`, it changes nothing and returns a preview.
- `revoke_access` revokes this MCP client's authorization to Elements. The next request starts the authorization flow again. It deletes no data and requires `confirm: true`.

## Spaces

| Tool | What it does | Required inputs | Required scope | Access requirements |
|---|---|---|---|---|
| `read_result_file` (Read-only) | Reads a stored text result page by page when its link cannot be downloaded. | fileId; optional cursor, maxChars, teamId. | `mcp:spaces:read` | MCP enabled; no add-on required. |
| `get_space_context` (Read-only) | Shows the active Space and pages Spaces authorized for this connection. | No required inputs. Optional: teamId, skip, pageSize. | `mcp:spaces:read` |  |
| `set_active_space` (Writes to Elements) | Selects the Space for following calls. | teamId. | `mcp:spaces:read` |  |
| `create_space` (Writes to Elements) | Creates a Space; consulting is the default type. Success returns teamId, name, type and nextStep. If MCP is enabled at creation, the Space is added to the connection; otherwise, enable MCP if needed and reconnect to use it. Without a consulting license, creation returns access_denied. | name and nonblank description (trimmed); optional prefix and type (free or consulting). | `mcp:spaces:create` | Consulting license. |
| `connect_salesforce_org` (Writes to Elements) | Returns a connection link and attempt identifier, or `needs_selection` with matching implementations. | orgType (`production` or `sandbox`); optional implementationId, newImplementation, manualSyncOnly. | `mcp:spaces:create` | Space admin; Space must not be suspended. |
| `get_salesforce_connection_status` (Read-only) | Returns `pending`, `connected`, `failed` with a reason, or `expired` for a connection attempt. | attemptId. | `mcp:spaces:read` | Only the user who started the attempt, in the same Space; Space must not be suspended. Status is available for one hour. |
| `revoke_access` (Destructive in Elements) | Revokes this client connection after confirmation. | confirm: true. | None | At least one consented Space must have an active membership and not be suspended; otherwise revoke the connection from the Connected apps tab in Elements. Confirmation required. |

## Metadata

| Tool | What it does | Required inputs | Required scope | Required add-on* | Access requirements |
|---|---|---|---|---|---|
| `list_reference_models` (Read-only) | Lists Salesforce reference models available in a Space, including whether each is a sandbox, production, or unknown, and its sync recency. | No required inputs. Optional: teamId, search. | `mcp:spaces:read` |  |  |
| `get_dependencies` (Read-only) | Returns dependency counts and relationships for selected metadata nodes, with coverage and failures for each node. Available nodes include links to their pages in Elements. Counts can include relationships whose related node is unavailable. | refModelId, nodeIds or nodeId; direction and metadata selection options. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `get_metadata_component` (Read-only) | Returns metadata component details, fields or relationships, including links to available components and item failures. | refModelId and exactly one of nodeId or nodeIds; optional page.list for single-component paging. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `explain_metadata_components` (Read-only) | Explains metadata behavior in plain language. Generation failures are remembered for about 32 minutes per reference model, component and aspect; immediate retries return the same failure. Stored success or running generation takes precedence. A `rate_limited` refusal starts no generation; retry after `retryAfterSeconds`. | aspect and metadata node selection; refModelId when identifying a node. | `mcp:metadata:read` | Automation & Execution Intelligence* |  |
| `run_data_load_impact` (Read-only) | Analyzes automation and record-lock impact for a planned data load, including Workflow Rules and Process Builders. Immediate writes propagate through the fire chain; time-triggered Workflow Field Update runs occur outside the transaction. Each direct automation carries `timeTriggeredWrites`: unique `Object.Field` strings in JavaScript Object Notation (JSON), joined with spaces in the comma-separated value (CSV) automation file. A listed field also propagates when the same Field Update runs immediately. | refModelId and one or more target definitions. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `search_metadata` (Read-only) | Finds reference-model metadata by search terms; inline results prioritize case-insensitive exact application programming interface (API) name matches, including object-qualified terms such as Account.Name. | refModelId, search terms. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `get_component_change_history` (Read-only) | Lists change history for a metadata component; use `as:"xml"` for snapshots without downloading. | refModelId, nodeId. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `get_component_usage` (Read-only) | Returns usage and telemetry for an object. | refModelId, nodeId. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `get_metadata_source` (Read-only) | Returns source for selected metadata nodes. | refModelId, nodeIds. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `get_access` (Read-only) | Audits access granted to selected metadata nodes. | refModelId and nodeId or nodeIds. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `describe_metadata_schema` (Read-only) | Describes available metadata types and query columns. `parent_manage_package` supports namespace-prefix `eq`/`neq` filters; `tags` and `optimization_status` are display-only. | refModelId; optional metadataList or allNodes. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `list_metadata_by_criteria` (Read-only) | Lists metadata matching criteria or a saved cleanup view. `parent_manage_package` works as a filter without being one of the requested columns and takes a namespace prefix (case-insensitive): `eq` includes its namespace components and `neq` excludes them. Fields and buttons on standard objects require a separate `api_name startswith "SBQQ__"` query. Only one parent filter per operator across `parent_object` and `parent_manage_package` is allowed, counting view filters. | refModelId; criteria or a view id. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `save_metadata_view` (Writes to Elements) | Saves a metadata criteria view. | refModelId, name, viewSpec. | `mcp:metadata:write` |  | edit access to the reference model |
| `create_proposed_node` (Writes to Elements) | Adds a proposed metadata node to a reference model. | refModelId, metadataType, label, apiName, parentId identifying the parent container. | `mcp:metadata:write` |  | edit access to the reference model. |
| `list_managed_packages` (Read-only) | Lists installed managed packages, their namespaces, labels and component counts. | refModelId. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `plan_package_uninstall` (Read-only) | Plans a managed package removal and identifies dependencies. Each blocker counts the package components it references by node id and gives each sampled component its node id. | refModelId, package selection. | `mcp:metadata:read` |  | view access to the reference model where required. |
| `get_metafields` (Read-only) | Lists MetaField definitions and dependencies. | No required inputs; optional implementationId and filters. | `mcp:metadata:read` |  |  |
| `create_metafield` (Writes to Elements) | Creates a MetaField definition. | implementation, title, type, appliesTo; list and multi-picklist types also require 1–500 options. | `mcp:metadata:write` |  | Space admin role. |
| `update_metafield` (Destructive in Elements) | Updates a MetaField definition. | metafieldId and at least one definition field; list and multi-picklist options are limited to 500. | `mcp:metadata:write` |  | Space admin role. |
| `set_metafield_values` (Writes to Elements) | Sets MetaField values on selected nodes. A call whose filter depends on a value it also writes is refused before any write. | refModelId and assignments: [{metafieldId, values: [...]}]; each value selects nodes with nodeIds or nodeFilter. | `mcp:metadata:write` |  | edit access to the reference model. |
| `set_metafield_dependency` (Writes to Elements) | Creates or replaces the dependency between two MetaFields; values already on nodes are never deleted. A dependency holds at most 40,000 option combinations (controller options times dependent options). Can preview the change, including how many nodes would hold a newly forbidden value, before applying it. | controllerId, dependentId, relationMap; optional dryRun (default false). | `mcp:metadata:write` |  | Space admin role. |
| `list_metadata_changes` (Read-only) | Lists metadata change records in a date range. | refModelId; optional fromDate, toDate, metadataTypes, status. | `mcp:metadata:read` |  | view access to the reference model where required. |

\* Advanced Metadata Management includes every add-on. On Core Metadata Management, this add-on is required in addition to Agentic Org Management, which the MCP server itself requires.

## Org health

| Tool | What it does | Required inputs | Required scope | Access requirements |
|---|---|---|---|---|
| `understand_org_health` (Read-only) | Returns a selected org-health dimension. | refModelId, area. | `mcp:metadata:read` | view access to the reference model. |
| `get_org_health_detail` (Read-only) | Returns detail rows for an org-health chart or item. | refModelId, chartType; chart-specific detail inputs. | `mcp:metadata:read` | view access to the reference model. |

## Agent opportunities

| Tool | What it does | Required inputs | Required scope | Access requirements |
|---|---|---|---|---|
| `scan_agentic_opportunities` (Read-only) | Ranks objects for agentic opportunities using usage signals. | refModelId. | `mcp:metadata:read` | view access to the reference model where required. |

## Diagrams

| Tool | What it does | Read/Write | Required scope | Per-resource check |
|---|---|---|---|---|
| `list_process_maps` (Read-only) | Lists process maps by name fragment or folder and reports your role, edit rights, creation and update dates, and creator for each map. | Read | `mcp:diagrams:read` |  |
| `get_process_map_outline` (Read-only) | Lists every level of one process map: titles, how levels nest, activity counts, and publish and edit status, including a map still being copied from a template. | Read | `mcp:diagrams:read` | View access to that map |
| `get_diagram` (Read-only) | Reads one level of a process map or architecture diagram: activities, resources and RASCI (Responsible, Accountable, Support, Consulted, Informed), lines, notes and text boxes, with optional layout and attachments. Each activity resource includes its library type, or null when the library has none. | Read | `mcp:diagrams:read` | View access to that map |
| `describe_diagram_schema` (Read-only) | Returns JSON Schema for `get_diagram` and `manage_diagram`, including diagram fields and issue codes for sizes, containers, connection points and attachments | Read | `mcp:diagrams:read` |  |
| `manage_diagram` (Destructive in Elements) | Changes one level of a diagram in place: adds, updates, moves or removes activities, resources, lines, notes and text boxes, adds typed child levels and attachments by `nodeId`. Line ends accept `fromPoint` and `toPoint` with a side; architecture cards accept size and container settings. Ambiguous metadata names and invalid positions are refused. Previews the change first; large removals and removing a child level need your confirmation. | Write | `mcp:diagrams:create` | Diagram edit access, including level edit rights where applicable; manage role on the map to change the top level's title or description; edit or manage role on the reference model to attach its metadata |
| `create_map` (Writes to Elements) | Creates a new, empty map with one blank top-level diagram. | Write | `mcp:diagrams:create` | Author role ("You don't have permission to create maps in this space.");  |
| `list_map_templates` (Read-only) | Lists the diagram templates you can start a map from. | Read | `mcp:diagrams:read` |  |
| `create_map_from_template` (Writes to Elements) | Starts a new map as a copy of a template; the copy runs in the background. | Write | `mcp:diagrams:create` | Author role ("You don't have permission to create maps in this space."); View access and Can copy on the template |
| `get_process_map` (Read-only) | Polls for completion after process-map generation and returns running, complete (including empty), failed or unknown; a returned file carries a stopped generation with a complete, unknown or empty outcome, while running and failed replies arrive inline. Each activity resource includes its library type, or null when the library has none. To read a diagram, use `get_diagram` | Read | `mcp:diagrams:read` | View access to that diagram |
| `generate_process_map` (Writes to Elements) | Generates a process map from text or images, or from a Salesforce lifecycle object; for org objects, active record types are started by default; `includeInactiveRecordTypes` includes inactive types. Poll `get_process_map` for completion. | Write | `mcp:diagrams:create` | Author role; edit access to the reference model for `org_object` source |
| `upload_process_map_image` (Writes to Elements) | Uploads an image for use as input to process-map generation | Write | `mcp:diagrams:create` | Author role. |
| `export_diagram` (Read-only) | Exports a diagram as a ZIP (map plus per-level JSON) with presigned download and upload URLs, for editing and re-import | Read | `mcp:diagrams:read` | Manage access to that diagram |
| `import_diagram` (Destructive in Elements) | Imports an edited diagram ZIP back into Elements, replacing matching DRAFT levels; releasing an approved version stays a human step in the Elements UI | Write | `mcp:diagrams:create` | Author role; Edit access to that diagram |

## Stories

| Tool | What it does | Required inputs | Required scope | Access requirements |
|---|---|---|---|---|
| `list_stories_by_criteria` (Read-only) | Lists stories or requirements in `items`; user stories filtered by diagram include generation progress. | type (`user_story` or `requirement`); optional diagramId, filters, limit (default 50, max 200), skip, mode (page or manifest), format. | `mcp:stories:read` |  |
| `describe_story_schema` (Read-only) | Describes standard and custom fields, allowed values, workflow statuses and releases. | type (`user_story` or `requirement`). | `mcp:stories:read` |  |
| `create_stories` (Writes to Elements) | Saves stories and requirements in bulk with links, including selected backlog draft items using `draftKey`. | items, each with clientRef, type and summary; optional draftKey. | `mcp:stories:create` | requirements manager role. |
| `set_story_fields` (Destructive in Elements) | Updates story and requirement fields per item or in bulk; preview then confirm. | type (`user_story` or `requirement`); updates or bulk; confirm: true to write. | `mcp:stories:write` | requirements manager role. |
| `manage_story_links` (Writes to Elements) | Links stories and requirements to Salesforce metadata. | action (`add`); links, each with storyId and nodeIds. | `mcp:stories:create` | edit access to the reference model that holds each node. |
| `remove_story_links` (Destructive in Elements) | Removes links; preview then confirm. | links, each with storyId and nodeIds; confirm: true to remove. | `mcp:stories:create` | edit access to the reference model that holds each node. |
| `generate_stories_from_diagram` (Writes to Elements) | Generates draft stories from diagram activities. | mapId; optional diagramId to generate on a child level (top level when omitted); optional activityMxKeys to select activities. | `mcp:stories:create` | requirements manager role; edit access to the level generated on. |

## Decision Engine

| Tool | What it does | Required inputs | Required scope | Access requirements |
|---|---|---|---|---|
| `run_automation_inventory` (Read-only) | Inventories automation relevant to a proposed change, including object writes from synced Workflow Field Updates, which can include scheduled actions. | refModelId, request. | `mcp:decisionEngine:read` | edit access to the reference model. |
| `run_automation_recommendation` (Read-only) | Recommends automation implementation options. | refModelId, missionId. | `mcp:decisionEngine:read` | edit access to the reference model. |
| `run_dependency_scan` (Read-only) | Scans direct dependencies for a proposed change. | refModelId; missionId or standalone target. | `mcp:decisionEngine:read` | edit access to the reference model. |
| `run_change_impact_analysis` (Read-only) | Analyzes the impact of a proposed change and reports work, investigations, coverage gaps and recorded failures. | refModelId, missionId, change description. | `mcp:decisionEngine:read` | edit access to the reference model. |
| `run_architecture_risk_analysis` (Read-only) | Analyzes architecture risks in a proposed change. | refModelId and missionId or standalone target. | `mcp:decisionEngine:read` | edit access to the reference model. |
| `run_backlog_draft` (Read-only) | Drafts requirements and stories for delivery. | refModelId, missionId. | `mcp:decisionEngine:read` | edit access to the reference model. |
| `run_schema_inventory` (Writes to Elements) | Inventories schema related to a proposed change. | refModelId, request. | `mcp:decisionEngine:read` | edit access to the reference model. |
| `run_schema_recommendation` (Read-only) | Recommends schema implementation options. | refModelId, missionId. | `mcp:decisionEngine:read` | edit access to the reference model. |
| `get_analysis_result` (Read-only) | Retrieves a Decision Engine mission result. | refModelId, missionId. | `mcp:decisionEngine:read` | edit access to the reference model. |

## Playbook tools

| Tool | What it does | Required inputs | Required scope | Access requirements |
|---|---|---|---|---|
| `has_event_monitoring` (Read-only) | Checks whether Apex event monitoring data is available for a reference model. | refModelId. | `mcp:metadata:read` | view access to the reference model. |
| `get_unused_apex_candidates` (Read-only) | Ranks potentially unused Apex using synced metadata and telemetry. | refModelId. | `mcp:metadata:read` | view access to the reference model. |
| `run_code_search` (Read-only) | Searches indexed source for literal text. | refModelId, query. | `mcp:metadata:read` | view access to the reference model. |

## Large results

`search_metadata` answers one page inline; with `delivery:"file"` it returns every match as newline-delimited JavaScript Object Notation (NDJSON) part files.

Eleven tools or modes return rows as downloadable part files: `get_dependencies`, `get_access`, `run_code_search`, `list_metadata_changes`, `list_metadata_by_criteria`, `get_metadata_source`, `list_managed_packages` page mode, `get_org_health_detail`, `get_component_change_history` change logs, `plan_package_uninstall` blockers and permissions modes, and dependency scan results from `get_analysis_result`. They return newline-delimited JavaScript Object Notation (NDJSON) or comma-separated values (CSV) where supported. Manifest mode can return counts without row files. Part-file links expire.

`list_managed_packages`, `get_org_health_detail`, `get_component_change_history`, and `list_metadata_changes` do not accept `delivery`. The blockers and permissions modes of `plan_package_uninstall` refuse `limit`, `skip`, and JSON format.

The dispatcher has a 30,000-character response budget. Where supported, `delivery:"file"` returns a finished result as part files whatever its size. Replies that are still running, asking for input, or failing stay inline. An oversized resumable page may be shortened with a continuation hint; other oversized results are filed. File-only results stop at 2,000,000 rows or 2 GiB total. A read that takes longer than 60 seconds for a batch can fail with a timeout. A file's availability is separate from the outcome of the underlying operation: a delivered file can hold a failed, unknown or empty result.

Download result links first: reading pages through `read_result_file` is slower and uses the assistant's context. A file reply lists `bytes` and, when available, `fileId` for each part or `failedFile`. `totalBytes` covers the whole result; `readCalls` estimates calls at the default page size, and `readTokens` estimates tokens for a full read. For a running result these totals cover parts written so far, and exclude `failedFile`.

If a download is blocked or fails, call `read_result_file` with the file's `fileId`. Omit `cursor` for the first page, then pass `nextCursor` as `cursor` until `hasMore` is false. Join the raw `text` pages in order to reconstruct the file. Newline-delimited JSON and CSV pages end at a line break when possible; a long line can be split. Each CSV part has a header, so keep only the first header when joining parts. JSON bodies inside rows stay escaped.

`maxChars` defaults to 300,000 characters, with a minimum of 1,000 and a maximum of 400,000. It counts text as it travels in the reply: a quote, backslash or line break counts as two characters. `chars` counts raw file characters. A page also reports `format`, `totalBytes` for that file, `readBytes`, `resultBytes` for the whole result and `readsLeft` and `tokensLeft`, estimates for the remainder of that file. For a complete result above one page, the file instruction and the first page's `cost` state bytes, calls, tokens per page (about 75,000 at the default size), and total tokens. A model keeping every page in context pays for earlier pages again; consider a subagent on a low-cost model.

Stored text results of any size can be read. Download links work while a job runs; read parts only after the producing call reports `status: "complete"`. File links last 30 minutes; stored text files remain readable for about a day. If a link expires, call the original tool again for fresh links.

One-file results are readable only by the user who stored them, who must also retain any required reference model view access. Parts and failed files are readable by anyone who can view the reference model. Pass the original call's `teamId` when it supplied one, especially after switching Spaces. For files stored for the user, such as map templates or calls without a Space, omit `teamId`.

If `result_file_not_found` occurs, pass the original `teamId` if appropriate or call the original tool again. For `invalid_cursor`, restart the file without a cursor. For `result_changed`, discard the pages and call the original tool again. For `result_not_ready`, call the original tool again with identical arguments. When it reports `status: "complete"`, read the parts by the fileIds that reply lists; when it reports `status: "failed"`, follow its instruction.

Binary links have no `fileId` or page-reading fallback. ZIP bundles from `export_diagram`, `run_data_load_impact` and `get_unused_apex_candidates` require access to their download host. Change-history `url` and `bodyUrl` links also have no `fileId`: call `get_component_change_history` with `as:"xml"` and `historyType:"audit_log"` instead. Each file is cut at 200,000 characters; label a comparison of a cut file as partial.

## Writes

Tools that write change Elements content or connection state. They do not change Salesforce. `revoke_access` ends the connection. Diagram changes affect working drafts; publishing remains a human action in Elements.
