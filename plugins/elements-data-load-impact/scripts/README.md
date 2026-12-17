# Story generation

`stories.py` renders the ratified package as five ordered Markdown stories and, when
named duplicate rules apply, one duplicate-review story. Its existing inputs and
ratification checks apply to both outputs.

Pass `--backlog-out work/backlog/backlog.json` alongside `--out-dir stories/` to
write a JavaScript Object Notation (JSON) sidecar after the Markdown stories.
Parent directories are created. Omitting the option preserves the Markdown-only
output and command-line output.

Pass `--audit-set work/bypass/audit-set.json` to add audited automation node
identifiers to backlog link resolution. Audit entries match by `apiName` and
metadata `type`, including automation shared across load targets. Missing or
conflicting identifiers remain under `unlinked` with a reason.

The sidecar contains:

- `requirement`: `summary` names the target objects and operations from bundle
  `targets.json`, plus `org-context.orgName` or `org-context.name` when supplied;
  `link_node_ids` lists the resolved target object nodes.
- `stories`: one item per written Markdown story, in the same order, with
  `file` relative to the output directory's parent, `sequence` starting at 1,
  `title`, `purpose`, `acceptance_criteria`, `link_node_ids`, and `unlinked`.
  Story text shares the Markdown renderer's in-memory data. Criteria omit the
  Markdown checkbox markers. Metadata identifiers become readable names;
  Salesforce record identifiers are omitted from prose in sidecar mode.
- `unlinked`: items with `target` and a plain-language `reason` for components
  whose inputs do not identify a unique metadata node.

Metadata node identifiers come from these supplied fields:

| Input | Fields |
| --- | --- |
| Bundle `targets.json` | `object`, optional `nodeId` |
| Bundle `automations.csv` | `apiName`, `nodeId`, `type`, `target` |
| Bundle `fire-chain-digest.csv` | `entityApiName` / `entityNodeId`, `firingAutomation` / `firingAutomationNodeId`, `relationshipField` / `relationshipFieldNodeId` |
| Bundle `alternatives.csv` | `alternativeTargetApiName` / `alternativeTargetNodeId` |
| Audit set (`--audit-set`) | `apiName`, `type`, `nodeId` |
| Checklist rows | `automation_api_name`, optional `nodeId`, `automation_type`, `target` |
| Organization context | `objects[object].nodeId`, `objects[object].relationshipFields[].apiName` / `nodeId` |

The standard checklist columns and organization-context export can omit node
identifiers. The renderer resolves their named components against the bundle
inventory and supplied audit set. It accepts explicit node identifiers when supplied, reconciles names
that themselves carry a known node identifier, and records ambiguous or missing
matches under `unlinked`. It does not derive node identifiers from Salesforce
record identifiers, key prefixes, or the Reference Model identifier.

Target objects link to setup, load, reconciliation, and rollback stories.
Checklist automations link to setup and to restoration when their controls were
applied, or when restoration explicitly verifies the whole automation set.
Bypass switches link to setup and restoration. Lock review components link to
the load story; named duplicate rules and their objects link to duplicate review.
Identifiers are de-duplicated in first-use order. This script writes local files;
the caller uses the sidecar when saving the backlog to Elements.

Invalid packages return exit status 1 with an `error:` message and write neither
stories nor a sidecar. File-write failures return exit status 1; Markdown stories
may already have been written when the sidecar write fails.

# Lock incident classification

`checklist.py` marks detected lock contention controlled when the package has
an executable control: serial concurrency; parent grouping with a verified
relationship field; or a positive batch size configurable in the chosen loader and
application programming interface (API), as recorded in `tool-matrix.csv`.
Parent grouping requires `groupByParentId: true`. A global `parentSortField`
must be a relationship field on every target represented in the relationship
evidence. A load `ownerSteps` entry `Sort <target> by <field>` or
`Sort <target>-<operation>.csv by <field>` must name a relationship field on
that target, with the operation in `targetOperations`. Target names match
without regard to case; field names match their metadata spelling. Unknown file
names and fields leave grouping unverified. Sorting by `Name` supplies no parent
grouping control.

The checklist uses target-scoped `lockRiskReviewEvidence[].relationshipField`
and `lockRelationshipFields`, a target-to-field-list mapping derived from bundle
`lock-rows.csv` when building a package. These metadata inputs carry relationship
evidence through finalization without an owner question. A valid parent grouping
control counts with parallel or serial concurrency.

Parallel concurrency and server-managed or vendor-managed batch sizes do not
supply lock controls. Without an executable control, detected contention has
status `uncontrolled`; an existing owner ruling can classify it as
`measured-in-rehearsal` or `not-applicable`. The existing owner risk and
rehearsal flow applies.
