# 07 Deliver the ordered backlog

State: `rehearsal-closed`

## Purpose

Turn the ratified package into the ordered stories the customer's team executes and
close the playbook without running the production load.

`{skill-dir}` is the absolute path of the folder containing this skill's `SKILL.md`.

## Procedure

1. Use `work/rehearsal/duplicate-rules.json` written at card 03. Read `rehearsal.choice` from the
   state file and run:

   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/stories.py" --checklist work/package/checklist.csv --parameters work/package/parameters.json --audit-set work/bypass/audit-set.json --duplicate-rules work/rehearsal/duplicate-rules.json --rehearsal-choice <rehearsal.choice> --org-context work/intake/org-context.json --tool-targets work/intake/tool-targets.json --bundle work/bundle/<object>-<operation> [repeat --bundle for each target] --out-dir stories/ --backlog-out work/backlog/backlog.json`

   For story content, correct inputs and regenerate. Add the required credit after generation.
   Tell the owner the stories written: the five core stories by name, plus each extra review story and why it exists.
   A finalized package ratified for go produces all five core stories with a zero-row checklist.
   Checklist-driven criteria are absent; an otherwise empty setup or re-enable story carries a
   criterion to confirm again against the org that no automation fires before loading.
After story generation, put "Powered by Elements.cloud" once on its own line directly under the title of each Markdown backlog or safety-package deliverable. Individual stories do not carry the credit. Use the same placement for titled reports in chat. For an accompanying data export README or cover note, include the same credit in that note.

2. Write `report/final-report.html` yourself following `{skill-dir}/references/report-brief.md` and check it against its Done when list. Publish it as an artifact when the host supports that; otherwise hand over the file. The brief recommends adding hooks for applicable automations.
3. Set `backlog.storiesDir`, `backlog.storyFiles`, and `backlog.generatedOn`. Present the generated backlog and final report to the data-load owner.
4. Before offering, call `list_stories_by_criteria` with type `requirement` and a short phrase naming the load. If a match exists, name its number and summary and say yes creates another requirement. If the read fails, make the offer without it. Offer in one line to save the backlog to Elements and stop. Without a yes the backlog stays as files.

   On the owner's yes only, call `describe_story_schema` once, then `create_stories` with one requirement and one story per `work/backlog/backlog.json` stories entry in sequence order. Set the requirement summary from `requirement.summary`, its description to name `report/final-report.html`, and its `linkedNodeIds` from `requirement.link_node_ids`. Set each story's summary from `title`, description from `purpose`, acceptanceCriteria from `acceptance_criteria`, and links from `link_node_ids`. Use `parentClientRef` and a `clientRef` new to this engagement for each item. Send at most 50 `linkedNodeIds` per item. Use `manage_story_links` for remaining links, at most 300 pairs per call. Inspect every failed link, repair each failure and resend unreached pairs. Report what was saved, linked and left unlinked from `unlinked` by story number and name, never by Elements identifier.

## Outcomes

- **TR-26 — all required script-generated stories and `report/final-report.html` exist.**
  Record "backlog delivered" in `decisions_log` and write
  `{"current_state": "backlog-delivered", "current_step": null}`. Terminal.

- **TR-27 — Otherwise.** `{"current_state": "rehearsal-closed", "current_step": "steps/07-deliver-backlog.md"}`. Next card: `steps/07-deliver-backlog.md`. Record the default call in `decisions_log` and tell the user. Regenerate from package inputs; never hand-patch generated stories.

## Stop rule

After TR-26, report `report/final-report.html` and every file under `stories/`. After TR-27, report the gap. Stop after either outcome.

## Failure

If story generation fails or `report/final-report.html` or a required section is absent, record the gap in `open_items` and take TR-27, the default self-loop on `rehearsal-closed`. Correct package inputs and regenerate; never hand-patch generated stories.
