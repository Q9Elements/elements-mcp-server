"""Acquire saved Model Context Protocol results and retain continuation evidence.

    python3 acquire_result.py generic --input REPLY.json --out COMPLETE.json [--append] [--node-ids ID,ID] [--list-key items]
    python3 acquire_result.py native --input REPLY.json --out ROWS.ndjson

Generic mode restores manifest parts and merges nested list pages by component
nodeId and path. Reader batch totals cover the merged items and any root-only
failures, retaining reported query totals during pagination. Failure windows
record repeated throttles from targeted retries as retriedNodeIds.
Nested cursors keep acquisition incomplete. Exit 1 prints the
continuation until a terminal page arrives. Native mode saves indexed parts
and failure coverage beside ROWS.ndjson as ROWS.ndjson.acquisition.json. Poll
running and follow nextPartsFrom with identical arguments and the same resultId.
Exit 3 prints the files and folders for saved read_result_file pages. Rerun
the command after saving the pages.
"""
import argparse
import json
import hashlib
from pathlib import Path
from mcp_result import AcquisitionError, acquire_native, hydrate, native_errors, report_read_pages, require_complete


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + '\n')


def retried_throttles(previous, current):
    """Return repeated throttles from a fresh call scoped to outstanding throttles."""
    for page in (previous, current):
        if page.get('_truncated') or page.get('hasMore') or page.get('nextSkip') is not None:
            return []
    if current.get('skip', 0) != 0:
        return []

    def by_node(page):
        return {item['nodeId']: item for key in ('items', 'failed')
                for item in page.get(key) or [] if item.get('nodeId')}

    prior = by_node(previous)
    reply = by_node(current)
    if len(reply) != current.get('totalItems', len(reply)):
        return []
    if any(prior.get(node, {}).get('error') != 'rate_limited' for node in reply):
        return []
    return sorted(node for node, item in reply.items() if item.get('error') == 'rate_limited')


def merge_reader_failures(previous, current):
    """Keep window evidence and reconcile the outstanding failures by node."""
    windows = list(previous.get('failureWindows', []))
    for page in (previous, current):
        if 'failureWindows' in page or not ('failed' in page or 'failedTotal' in page):
            continue
        failed = page.get('failed') or []
        window = {'skip': page.get('skip', 0), 'failed': failed,
                  'failedTotal': page.get('failedTotal', len(failed))}
        if page is current:
            retried = retried_throttles(previous, current)
            if retried:
                window['retriedNodeIds'] = retried
        windows.append(window)
    if not windows:
        return {}

    failures = {}
    for page in (previous, current):
        for item in page.get('items') or []:
            node = item.get('nodeId')
            if not node:
                continue
            if item.get('error'):
                failures[node] = {key: item[key] for key in ('nodeId', 'error', 'message') if key in item}
            elif item.get('status') != 'failed':
                failures.pop(node, None)
        for failure in page.get('failed') or []:
            failures[failure['nodeId']] = failure
    return {'failureWindows': windows, 'failed': list(failures.values()), 'failedTotal': len(failures)}


def merge_pages(previous, current):
    """Join paged lists at their original paths, using the current page's cursors."""
    if isinstance(previous, dict) and isinstance(current, dict):
        if isinstance(previous.get('parts'), list) and isinstance(current.get('parts'), list):
            if previous.get('status') != 'complete' or current.get('status') != 'complete':
                return current
            if previous.get('resultId') != current.get('resultId'):
                raise AcquisitionError('resultId changed; restart acquisition')
            if (previous.get('computedAt') and current.get('computedAt')
                    and previous['computedAt'] != current['computedAt']):
                raise AcquisitionError('computedAt changed. Restart acquisition')
        result = {key: value for key, value in previous.items()
                  if key not in ('_truncated', 'hasMore', 'nextSkip', 'nextPartsFrom')}
        for key, value in current.items():
            if key == 'parts' and isinstance(previous.get(key), list) and isinstance(value, list):
                for page in (previous[key], value):
                    indexes = [part['index'] for part in page]
                    if len(indexes) != len(set(indexes)):
                        raise AcquisitionError('manifest part indexes are duplicated')
                parts = {part['index']: part for part in previous[key]}
                for part in value:
                    index = part['index']
                    prior = parts.get(index, {})
                    comparable = {'rows', 'format', 'bytes', 'sha256', 'fileId'}
                    if any(prior[field] != part[field] for field in comparable & prior.keys() & part.keys()):
                        raise AcquisitionError('part descriptor changed; restart acquisition')
                    parts[index] = {**prior, **part}
                result[key] = [parts[index] for index in sorted(parts)]
            else:
                result[key] = merge_pages(previous.get(key), value)
        if 'parts' not in result and isinstance(result.get('items'), list):
            coverage = merge_reader_failures(previous, current)
            result.update(coverage)
            if coverage and 'totalItems' in result:
                item_nodes = {item.get('nodeId') for item in result['items']}
                failure_only = sum(failure['nodeId'] not in item_nodes for failure in coverage['failed'])
                result['totalItems'] = max(
                    len(result['items']) + failure_only,
                    previous.get('totalItems') or 0,
                    current.get('totalItems') or 0,
                )
        return result
    if isinstance(previous, list) and isinstance(current, list):
        result = list(previous)
        nodes = {item['nodeId']: i for i, item in enumerate(result)
                 if isinstance(item, dict) and item.get('nodeId')}
        for item in current:
            node = item.get('nodeId') if isinstance(item, dict) else None
            if node in nodes:
                old = result[nodes[node]]
                if old.get('error') or item.get('error'):
                    result[nodes[node]] = item
                else:
                    result[nodes[node]] = merge_pages(old, item)
            elif item not in result:
                if node:
                    nodes[node] = len(result)
                result.append(item)
        return result
    return current


@report_read_pages
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('mode', choices=('generic', 'native'))
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--append', action='store_true')
    parser.add_argument('--node-ids')
    parser.add_argument('--team-id')
    parser.add_argument('--list-key', default='items', help='original list key for row parts')
    args = parser.parse_args(argv)
    reply = json.loads(args.input.read_text())
    hydration = dict(list_key=args.list_key, cache_dir=args.out.parent, team_id=args.team_id)
    if args.mode == 'generic':
        if args.append and args.out.exists():
            previous = json.loads(args.out.read_text())
            if 'parts' in previous and 'parts' in reply:
                reply = merge_pages(previous, reply)
            else:
                reply = merge_pages(previous, hydrate(reply, **hydration))
        reply = hydrate(reply, **hydration)
    if args.mode == 'native':
        register = args.out.with_name(args.out.name + '.acquisition.json')
        previous = json.loads(register.read_text()) if register.exists() else None
        result = acquire_native(reply, previous, cache_dir=args.out.parent, team_id=args.team_id)
        save(register, result)
        errors = native_errors(result)
        if errors:
            print('PENDING ' + '; '.join(errors))
            print('CONTINUATION ' + json.dumps({k: result[k] for k in ('nextPartsFrom', 'retryAfterSeconds', 'failedFile') if k in result}))
            return 1
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(''.join(json.dumps(row) + '\n' for row in result['rows']))
        result['savedSha256'] = hashlib.sha256(args.out.read_bytes()).hexdigest()
        save(register, result)
        print(f"COMPLETE {len(result['rows'])} rows; failure gaps: {json.dumps(result['failed'])}")
        return 0
    # A final page clears continuation markers belonging to the earlier page.
    if not isinstance(reply, dict) or reply.get('status') != 'running':
        save(args.out, reply)
    require_complete(reply)
    items = reply.get('items') or []
    gaps = [item for item in items if item.get('error') or item.get('status') == 'failed']
    if args.node_ids:
        seen = {item.get('nodeId') for item in items}
        missing = set(args.node_ids.split(',')) - seen
        if missing:
            raise ValueError('missing requested node IDs: ' + ', '.join(sorted(missing)))
    print('COMPLETE; item gaps: ' + json.dumps(gaps))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError) as exc:
        print('ACQUISITION ' + str(exc))
        raise SystemExit(1)
