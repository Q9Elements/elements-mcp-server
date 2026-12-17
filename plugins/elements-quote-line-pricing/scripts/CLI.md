# Stored result commands

`check_result_host.py --instance-host HOST` checks the result host. To use the host
from a signed link, send the link on standard input and pass `--url-file -`.
Exit 0 means reachable, including a plain Hypertext Transfer Protocol (HTTP) 403.
A 407, policy denial or blocked connection prints the host and
`fallback: read_result_file` on exit 3.

`quote_line_diagnostics.py save --dir DIR --id ID --batch BATCH [--from FILE]` saves
the matching Elements response from the named file or standard input. The script
downloads stored text results by default and verifies the checksum and byte count when supplied. On rerun it uses verified parts under `DIR/e/.downloads/` or joins complete saved pages before contacting the host. If a download fails and the result can be paged, it prints one JSON object with `status: "read_pages"` and exits 3. A blocked file without a `fileId` exits 2 and names the host and the lack of a read fallback.

Call `read_result_file` with each listed `fileId` and the original `teamId` when
supplied. Save each full reply in the listed `pagesDir` under `DIR/e/pages/`,
follow `nextCursor` until `hasMore` is false, and rerun the save command unchanged.
An expired
link exits 2 and asks for a fresh link from one repeat of the original tool call.

Read parts only after the producing call reports `status: "complete"`. Saved page errors stop with the server code. For `result_not_ready`, delete the saved error reply, then call the original tool again with identical arguments. When it reports `status: "complete"`, read the fileIds that reply lists; when it reports `status: "failed"`, follow its instruction. For `result_file_not_found`, remove the saved error reply and repeat the original tool call once with the same `teamId`. Report a repeated failure. For `invalid_cursor`, clear the saved pages and restart without a cursor. For `result_changed`, clear the pages and repeat the original call. If the joined bytes or checksum disagree with the descriptor, delete the named page files before re-reading.
