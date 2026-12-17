#!/usr/bin/env python3
"""Usage: python3 scripts/fetch_parts.py RESPONSE_JSON OUTPUT_DIR

Download and verify newline-delimited JavaScript Object Notation (NDJSON) parts
or whole-result JavaScript Object Notation (JSON) documents.
Exit 0: complete and verified; read saved parts and report accounted failures.
Exit 1: invalid input, verification failure or failed job; fix/re-run or follow its instruction.
Exit 2: fetch failure; repeat the same tool call for fresh links and re-run.
Exit 3: read_pages requests saved read_result_file replies. Other output gives the continuation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen

from result_pages import DownloadError, ReadPages, ResultDownloads, verify_bytes, without_url


def verify(data, descriptor):
    if descriptor['format'] not in ('ndjson', 'json'):
        raise ValueError('select format ndjson in the tool call')
    verify_bytes(data, descriptor)
    rows = (document_rows(json.loads(data)) if descriptor['format'] == 'json' else
            [json.loads(line) for line in data.decode('utf-8').split('\n') if line.strip()])
    if (max(1, len(rows)) if descriptor['format'] == 'json' else len(rows)) != descriptor['rows']:
        raise ValueError('row count mismatch')
    return rows


def download(descriptor, target, downloads, team_id, *, pages_ready):
    if target.exists():
        data = target.read_bytes()
        # A refreshed failure file can change independently of the row parts.
        if hashlib.sha256(data).hexdigest() == descriptor.get('sha256'):
            return verify(data, descriptor)
    data = downloads.fetch(descriptor, team_id, pages_ready=pages_ready,
                           expired=descriptor['expiresInSeconds'] <= 0)
    if data is None:
        return None
    rows = verify(data, descriptor)
    target.write_bytes(data)
    return rows


def nonnegative(value):
    return type(value) is int and value >= 0


def validate(reply):
    if not isinstance(reply, dict) or reply.get('status') not in ('running', 'complete', 'failed'):
        raise ValueError('save the parsed, hydrated native response object')
    if not re.fullmatch(r'[a-fA-F0-9]{64}', reply.get('resultId', '')):
        raise ValueError('resultId must be a 64-hex file identifier')
    if reply['status'] == 'failed':
        return
    for key in ('totalRows', 'partsTotal'):
        if not nonnegative(reply.get(key)):
            raise ValueError(f'{key} must be a nonnegative integer')
    if not isinstance(reply.get('parts'), list) or not isinstance(reply.get('failed'), list):
        raise ValueError('hydrate parts and failed as arrays')
    if any(not isinstance(f, dict) for f in reply['failed']):
        raise ValueError('failed entries must be objects')
    total = reply.get('failedTotal', len(reply['failed']))
    if not nonnegative(total) or total < len(reply['failed']):
        raise ValueError('failedTotal contradicts inline failures')
    if 'nextPartsFrom' in reply and not nonnegative(reply['nextPartsFrom']):
        raise ValueError('nextPartsFrom must be a nonnegative integer')
    for part in reply['parts']:
        if not isinstance(part, dict) or not nonnegative(part.get('index')):
            raise ValueError('part index must be a nonnegative integer')
        if part['index'] >= reply['partsTotal']:
            raise ValueError('part index exceeds partsTotal')
    for part in reply['parts'] + ([reply['failedFile']] if reply.get('failedFile') else []):
        if not isinstance(part, dict) or (not nonnegative(part.get('rows')) or ('bytes' in part and not nonnegative(part['bytes']))):
            raise ValueError('part bytes and rows must be nonnegative integers')
        if not isinstance(part.get('url'), str) or (
                'sha256' in part and not re.fullmatch(r'[a-f0-9]{64}', part['sha256'])):
            raise ValueError('invalid part url or sha256')
        if part.get('format') not in ('ndjson', 'json'):
            raise ValueError('select format ndjson in the tool call')
        if not isinstance(part.get('expiresInSeconds'), (int, float)):
            raise ValueError('part needs its returned expiresInSeconds')


def document_rows(value):
    """Select rows from a whole JavaScript Object Notation (JSON) result."""
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in ('items', 'objects', 'list', 'rows', 'nodes', 'deps', 'chains',
                    'workUnits', 'deleteOrder', 'risks', 'automations', 'schemaNodes'):
            if isinstance(value.get(key), list):
                return value[key]
        arrays = [rows for rows in value.values() if isinstance(rows, list)]
        if arrays:
            return max(arrays, key=lambda rows: len(json.dumps(
                rows, ensure_ascii=False, separators=(',', ':')).encode('utf-16-le')))
    return [value]


def row_continuation(reply, row_count):
    """Keep row pagination separate from acquisition of a page's part links."""
    meta = reply.get('pagination', reply)
    cursor = reply.get('_truncated', {}).get('nextSkip', meta.get('nextSkip'))
    if cursor is None and meta.get('hasMore'):
        cursor = meta.get('skip', 0) + row_count
    if cursor is not None:
        return 'Consume this verified page; repeat the tool selection with skip=%s and rerun' % cursor
    if reply.get('_truncated'):
        raise ValueError('Unresolved truncation; recover omitted evidence and rerun')
    return None


def reply_provenance(reply):
    """Keep the identity of the reply that verified a part's descriptor."""
    return {key: reply.get(key) for key in ('resultId', 'status', 'computedAt')}


def matches_completion(state, key, reply):
    """Require a completed descriptor, with identity for reuse across replies."""
    origin = state.get('provenance', {}).get(key, {})
    if origin.get('status') != 'complete' or origin.get('resultId') != reply.get('resultId'):
        return False
    if reply.get('computedAt'):
        return origin.get('computedAt') == reply['computedAt']
    # Without a completion identity, only this reply can attest its own parts.
    return any(str(part['index']) == key for part in reply['parts'])


def poll(reply):
    print(f"wait {reply.get('retryAfterSeconds', 30)} seconds; repeat the same call and re-run.")
    return 3


def acquire(reply, output):
    validate(reply)
    if reply.get("status") == "failed" and isinstance(reply.get("error"), dict) and reply["error"].get("code") == "result_changed":
        raise ValueError("result_changed: retry the same call up to 3 attempts in total; discard that attempt's parts, wait retryAfterSeconds, call again with identical arguments; after the third attempt stop and report that the data kept changing")
    output.mkdir(parents=True, exist_ok=True)
    if reply['status'] == 'failed':
        print(f"Failed: {reply.get('error')} {reply.get('message', '')}; "
              f"stop this attempt and follow: {reply.get('instruction', 'report the failure')}.")
        return 1
    state_path = output / 'state.json'
    state = json.loads(state_path.read_text()) if state_path.exists() else {'parts': {}}
    if any(not index.isdecimal() for index in state['parts']):
        raise ValueError('invalid saved state; use a fresh output directory')
    changed = state.get('resultId') != reply['resultId'] or (
        state.get('computedAt') and reply.get('computedAt') and
        state['computedAt'] != reply['computedAt'])
    changed = changed or any(
        str(p['index']) in state['parts'] and
        any(state['parts'][str(p['index'])].get(key) != p.get(key)
            for key in ('sha256', 'bytes', 'rows', 'format')) for p in reply['parts'])
    if changed:
        for index in state['parts']:
            (output / f'part-{index}.ndjson').unlink(missing_ok=True)
        (output / 'failed.ndjson').unlink(missing_ok=True)
        state = {'parts': {}}
    state['resultId'] = reply['resultId']
    if reply.get('computedAt'):
        state['computedAt'] = reply['computedAt']
    provenance = state.setdefault('provenance', {})
    downloads = ResultDownloads(output, urlopen)
    team_id = reply.get('teamId')
    pages_ready = reply['status'] == 'complete'
    for part in reply['parts']:
        target = output / f"part-{part['index']}.ndjson"
        if download(part, target, downloads, team_id, pages_ready=pages_ready) is None:
            continue
        state['parts'][str(part['index'])] = without_url(part)
        provenance[str(part['index'])] = reply_provenance(reply)
    state['parts'] = {key: without_url(part) for key, part in state['parts'].items()}
    state_path.write_text(json.dumps(state))
    failed_rows = None
    if reply.get('failedFile'):
        failed_rows = download(reply['failedFile'], output / 'failed.ndjson', downloads, team_id,
                               pages_ready=pages_ready)
    downloads.finish()
    if reply['status'] == 'running' and downloads.deferred:
        return poll(reply)
    failures = reply['failed']
    for index, part in state['parts'].items():
        if part['format'] == 'json':
            whole = json.loads((output / f'part-{index}.ndjson').read_bytes())
            if isinstance(whole, dict) and isinstance(whole.get('failed'), list):
                failures = whole['failed']
                if any(f not in failures for f in reply['failed']):
                    raise ValueError('Whole-result failures disagree with inline failures')
    if failed_rows is not None:
        failures = failed_rows
        if any(f not in failures for f in reply['failed']):
            raise ValueError('failedFile disagrees with inline failures')
    (output / 'failures.json').write_text(json.dumps(failures))
    if len(failures) > reply.get('failedTotal', len(failures)):
        raise ValueError('failedTotal contradicts failedFile')
    if len(failures) != reply.get('failedTotal', len(failures)):
        print('Incomplete failure list; repeat the same call for failedFile and re-run.')
        return 3
    if 'nextPartsFrom' in reply:
        print(f"Repeat the call with partsFrom:{reply['nextPartsFrom']}; re-run.")
        return 3
    if reply['status'] == 'running':
        return poll(reply)
    indices = set(range(reply['partsTotal']))
    held = {int(index) for index in state['parts']}
    if held - indices:
        raise ValueError('unexpected part index; use a fresh output directory')
    unconfirmed = {int(key) for key in state['parts']
                   if not matches_completion(state, key, reply)}
    if (indices - held) | unconfirmed:
        print(f'Repeat the call with partsFrom:{min((indices - held) | unconfirmed)}; '
              'acquire or confirm completed descriptors and re-run.')
        return 3
    rows = 0
    for index, part in state['parts'].items():
        verify((output / f'part-{index}.ndjson').read_bytes(), part)
        rows += part['rows']
    if rows != reply['totalRows']:
        raise ValueError('totalRows mismatch')
    page = dict(reply)
    count = reply['totalRows']
    if len(state['parts']) == 1:
        index, part = next(iter(state['parts'].items()))
        if part['format'] == 'json':
            whole = json.loads((output / f'part-{index}.ndjson').read_bytes())
            if isinstance(whole, dict):
                page = {**whole, **reply}
            count = len(document_rows(whole))
    action = row_continuation(page, count)
    if action:
        print(action)
        return 3
    print(f'Complete and verified; {len(failures)} failed nodes. Read saved parts and report failures.json.')
    return 0


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f'{message}; supply RESPONSE_JSON and OUTPUT_DIR, then re-run.\n')


def main():
    parser = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('response_json', type=Path)
    parser.add_argument('output_dir', type=Path)
    args = parser.parse_args()
    try:
        return acquire(json.loads(args.response_json.read_text()), args.output_dir)
    except ReadPages as request:
        print(request)
        return 3
    except DownloadError as exc:
        print(f'{exc} and re-run.', file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f'{exc}; correct the input and re-run.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
