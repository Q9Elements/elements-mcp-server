# Chart drill recipes

Read before the first `get_org_health_detail` call. For an item drill, use its `detail.chartType` and other detail arguments with one selected breakdown key, preserving labels exactly. A null detail is unavailable for item drilling. For `changed_metadata`, use the selected week's breakdown `detail` as-is. The `tech_debt_severity` chart is directly callable with the labels below, even though no summary item supplies it in its detail.

| Chart | Slice arguments |
|---|---|
| `tech_debt_severity` | `label`: `Extreme`, `Severe`, `High`, `Moderate`, `Acceptable`. |
| `tech_debt_summary` | `label`: returned category key. |
| `flows_fault`, `test_coverage`, `permission_controls`, other label charts | `label`: the chart's own breakdown key. `test_coverage` selects Apex classes/triggers. |
| `complexity` | `label` plus returned `sfType:"Apex Class"|"Flow"`. |
| `outdated_api_version` | Numeric `apiVersion` from item detail and `label` from one nonzero breakdown key. Only this recipe calls once per nonzero key. API means application programming interface. |
| `metadata_by_description` | `label` plus returned `dataType`. |
| `described_metadata`, `changes_by_type`, `metadata_by_type` | `label`, optional `fromDate`/`toDate`. |
| `changed_metadata` | Returned week's `fromDate`/`toDate`; pass only that window and common request arguments. |
| `object_analysis` | Returned `detail.nodeId`; nonempty `dependencies` of selected breakdown keys, each 2–128 characters. |
| `field_population` | Returned `detail.nodeId` for a Standard or Custom object; `label` from `zero`, `below25`, `below50`, `below75`, `above75`. |

Use International Organization for Standardization (ISO) 8601 date strings. Time windows align to whole Coordinated Universal Time (UTC) days. Defaults use a server-selected end and a start 90 days earlier. Obtain caller-selected current dates with `date`.
Missing/incompatible arguments return `invalid_input`. Unknown labels generally return `invalid_input`; `metadata_by_type` can return no rows. Follow returned `invalid`, message, or allowed values to correct the selected slice. Missing/non-object field-population targets return `not_found`/`invalid_node_type`; reselect from returned detail or report the failure.

## Requests and responses

Use the following call patterns with returned `refModelId` and `teamId`:

- Tech debt category, when returned in detail and breakdown: `get_org_health_detail({refModelId,teamId,chartType:"tech_debt_summary",label:"inactiveMetadata"})`.
- Worst tech debt, direct chart: `get_org_health_detail({refModelId,teamId,chartType:"tech_debt_severity",label:"Extreme"})`.
- Flows with poor fault coverage: `get_org_health_detail({refModelId,teamId,chartType:"flows_fault",label:"Below 75%"})`.
- Permission sets: `get_org_health_detail({refModelId,teamId,chartType:"permission_controls",label:"Permission Set"})`.
- Object's Apex dependencies: `get_org_health_detail({refModelId,teamId,chartType:"object_analysis",nodeId,dependencies:["Apex Class"]})`. Pass `detail:"full"` when expanded node data is needed.

Synthetic field-band input, with fabricated identifiers:

```json
{"refModelId":"aaaaaaaaaaaaaaaaaaaa0319","teamId":"cccccccccccccccccccc0321","chartType":"field_population","nodeId":"bbbbbbbbbbbbbbbbbbbb0320","label":"zero"}
```

A synthetic response (descriptor fields abbreviated) is:

```json
{"chartType":"field_population","nodeId":"bbbbbbbbbbbbbbbbbbbb0320","label":"zero","status":"complete","totalRows":1,"partsTotal":1,"parts":[{"index":0,"format":"ndjson","rows":1}]}
```

Download the parts and read their newline-delimited JavaScript Object Notation (NDJSON) rows.

## Acquisition and validation

When a reply has `status:"failed"` and `error.code:"result_changed"`, discard that attempt's parts, wait `retryAfterSeconds`, call again with identical arguments, at most 3 attempts in total; after the third, stop and report that the data kept changing.

Acquire every part, following `nextPartsFrom` as `partsFrom`. When only some parts are acquired, retain and report partial coverage. A drill’s `totalRows` can differ from its summary bucket; use the drill’s own total. Keep slices and attempts in separate directories; save acquired `items` as newline-delimited JavaScript Object Notation (NDJSON) files. Run the merger for each slice:

```sh
python3 {skill-dir}/scripts/merge_ndjson.py {slice-dir} {slice-dir}/master.ndjson --expected {totalRows} --key nodeId
```

For partial coverage, pass the number of acquired rows as `--expected` instead of `totalRows`. Preserve the reported total separately and report acquired rows of the reported total, for example 200 of 283. Do not describe the slice as complete. Apply the merger checks, exit-code actions, and manual fallback from workflow step 6's exhaustive-corpus resource. Fix and re-run until it passes. For an adoption gap, acquire `zero` and `below25` separately and add their drill totals only after each slice validates. Keep summary object rows separate from field rows.
For a cross-object or filtered field list, use `elements-metadata-query`.
