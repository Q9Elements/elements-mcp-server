# Evidence acquisition

The customer supplies the Setup Apex Classes banner and states the capacity target. Elements captures the
remaining evidence. The playbook changes nothing in the organization.

## Bundle host reachability

The instance is the Elements host that the Model Context Protocol (MCP) connector points at. Select
the bundle host from this table. The host in the tool's `bundleUrl` is authoritative when card 02
receives it.

| Instance | Elements app or connector host | Bundle host |
|---|---|---|
| European Union (EU) production | `app.q9elements.com` / `api.q9elements.com` | `production-elements-content-668783629007-eu-west-1.s3.eu-west-1.amazonaws.com` |
| United States (US) production | `app.us.elements.cloud` / `api.us.elements.cloud` | `production-elements-content-448905033567-us-east-2.s3.us-east-2.amazonaws.com` |
| Japan production | `app.ja1.elements.cloud` / `api.ja1.elements.cloud` | `jp-elements-content-466414787598-ap-northeast-1.s3.ap-northeast-1.amazonaws.com` |
| Other | Any other instance host | Ask Elements support for the result-file host. |

From the environment that will download the bundle, run:

`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_bundle_host.py" --host <host>`

Exit 0 means reachable, including an ordinary unsigned Hypertext Transfer Protocol (HTTP) 403. Exit 3 means a policy-blocked 403 or connection failure; exit 2 means invalid input or the probe could not run. On exit 3, Print the exact host and say "this evidence is only available as a download from <host>". Ask the customer's information technology (IT) team to allow it, record it in `open_items`, stay on `ready`, and stop until the same probe passes.

This reachability governs the bundle download only, not Model Context Protocol (MCP) calls.

## Capacity figures from Setup

Open **Setup > Apex Classes** and copy the banner text, or capture a screenshot:

> Percent of Apex Used: N%. You are currently using N characters of Apex Code (excluding comments and
> @isTest annotated classes) in your organization, out of an allowed limit of N characters. The amount
> in use includes both Apex Classes and Triggers defined in your organization.

Record the displayed percentage, allowed limit, and capture time under `capacity` in
`execution-state.json`. Record exact characters used when the banner supplies that integer; omit it
when unknown. The limit interprets the percentage, and the optional used figure confirms the
counted-character total. Record the banner read time as `capacity.readAt`, formatted as an
International Organization for Standardization (ISO) 8601 timestamp in Coordinated Universal Time
(UTC), ending in `Z`, such as `2026-01-15T09:30:00Z`.

## Capacity target

Record the customer's wording and normalize it as `free_percent`, `target_percent`, or `characters`.
Use exact banner characters and allocation. A `target_percent` target needs the exact current
character count; when the banner does not show it, card 01 asks the customer once to restate the
target as a percentage to free or a number of characters. Do not add T-1's reconciliation tolerance to the target.
When the target usage is already met, record zero required characters and keep running the evidence
engagement.
