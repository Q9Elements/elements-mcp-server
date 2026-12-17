# Scopes

The Elements Model Context Protocol (MCP) server uses scopes to limit the kinds of actions a connected assistant can request.

## What scopes control

Tool calls are checked against their required scope, except `revoke_access`, which requires no scope. Clients are offered the same full set of scopes by default, though a client may request fewer; you never pick scopes. The choice you make at consent is which Space(s) the connection can use (see [authentication](authentication.md)). A scope only ever opens the *possibility* of calling a class of tool; it never exceeds your Elements permissions, and every call is still checked in real time against your actual Elements role, plan, license, and per-resource rights before anything runs. See [security](security.md) for how those layers fit together.

## Scope families

Each scope has the shape `mcp:<family>:<action>`. The elevated action (`create`/`write`) implies the `read` action for the same family; you don't need to request both.

| Family | Read action | Elevated action | Covers |
|---|---|---|---|
| `mcp:spaces` | `mcp:spaces:read` | `mcp:spaces:create` | Listing and switching Spaces; listing a Space's reference models; creating a new Space; starting and checking Salesforce org connections |
| `mcp:metadata` | `mcp:metadata:read` | `mcp:metadata:write` | Searching, exploring, and analyzing Salesforce metadata, including object usage, data lineage, order of execution, and agentic-opportunity scans; saving a metadata view, managing MetaFields, and creating proposed metadata nodes |
| `mcp:diagrams` | `mcp:diagrams:read` | `mcp:diagrams:create` | Listing, reading and exporting process-map diagrams; generating new maps and importing diagram drafts (releasing an approved version stays a human step in the Elements UI) |
| `mcp:stories` | `mcp:stories:read` | `mcp:stories:create`, `mcp:stories:write` | Listing and changing stories and requirements |
| `mcp:decisionEngine` | `mcp:decisionEngine:read` | None | Running the Decision Engine's automation and schema analyses and reading their results |

See [tools-reference](tools-reference.md) for each individual tool’s required scope.

## Consent is the envelope, not a per-call prompt

At consent you see the client and a plain-language description for each scope family. For example, the metadata family is described as "View and get metadata, save views, manage MetaFields, and propose changes". You choose the Space(s) it can use; clients are offered the full scope set by default, though a client may request fewer, and you never pick scopes. That grant becomes the envelope every later tool call is checked against, apart from `revoke_access`; there's no separate scope prompt on each individual call after that.

The default scope offer includes the same scope families for every connection; clients may request fewer, and administrators don't tune scopes per connection. What actually narrows a connection is everything else in the grant and the live checks on every call: the Spaces you select at consent and eligible Spaces created by the connection, per-Space MCP enablement, and your own current Elements role, plan, and licenses. A connection can never do more than you could do yourself in the Elements web application. See [security](security.md).

## Tools by scope

The server exposes 64 registered tools across these scope families. See [tools-reference](tools-reference.md) for each tool and its access requirements.
