# Exhaustive object corpus

Use this procedure when the user requests every object. Give each area and acquisition attempt its own directory under the cache root. Work on hydrated `items`, applying the file-delivery and continuation rules linked in workflow step 3.

1. Request each ranked area with `understand_org_health({refModelId,teamId,area,skip:0,limit:200,delivery:"file"})`.
2. Follow continuation for each accessible analysis until the stopping condition. If a page fails to resolve or its cursor stalls, retry the same page once, following the tool's retry instructions. For a refused analysis or a page still unavailable after retry, record a coverage gap. Retain verified rows for that analysis and continue with the other analysis.
3. Save each page's verified rows in acquisition order as `page-00.ndjson`, `page-01.ndjson`, and so on, using newline-delimited JavaScript Object Notation (JSON), abbreviated NDJSON. Write one item object per line. Retain `key`, `label`, `total`, `detail`, and `breakdown`. Reconcile the acquired row count with the reported `pagination.totalItems` when available.
4. Run the bundled merger separately for each area with acquired pages, substituting that area's attempt directory and returned total:

```sh
python3 "{skill-dir}/scripts/merge_ndjson.py" "{attempt-dir}" \
  "{attempt-dir}/master.ndjson" --expected {pagination.totalItems} --key key
```

For a partial acquisition or an unavailable total, omit `--expected` to validate the acquired rows. Keep the server's reported total in the saved evidence when available.
The merger orders inputs by their final numeric filename index, checks row objects and keys, rejects `$$__tp__` leakage, and reports duplicates. It verifies the expected count when supplied. Exit 0 means local checks pass. Reconcile duplicate keys and acquisition gaps before claiming exhaustive coverage. On exit 1, repair local inputs or output and rerun if possible. On exit 2, use `--help` to correct arguments. Report any validation gap that remains.

If the runtime cannot execute scripts, manually join pages in numeric order with row boundaries intact. Validate every row as a JSON object, compare the count with the returned total when available, check required keys and `$$__tp__` leakage, and reconcile duplicates. Report any checks the runtime cannot complete.
Aggregate only the needed counts and rankings from validated rows. After processing both analyses, continue to step 7 with the validated results and each coverage gap.
