#!/usr/bin/env python3
"""Usage: fetch_parts.py REPLY_JSON OUTPUT_DIRECTORY

Exit 0: verified; consume local evidence. Exit 1: incomplete; correct the
reported evidence gap and rerun. Exit 2: usage; correct arguments and rerun.
Exit 3: read_pages requests saved read_result_file replies. Other output gives the continuation.

JSON means JavaScript Object Notation; NDJSON means newline-delimited JSON.
HTTPS means Hypertext Transfer Protocol Secure; URL means uniform resource locator.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import urlparse
from urllib.request import urlopen

from result_pages import DownloadError, ReadPages, ResultDownloads, omit_download_links, verify_bytes, write_atomic


class ActionParser(argparse.ArgumentParser):
    def error(self, message):
        super().error(message + '; correct arguments using --help and rerun')


def page_list(value):
    """Select the page list using the server response budget's field priority."""
    if isinstance(value, list):
        return value
    if not isinstance(value, dict):
        return None
    for key in ('items', 'objects', 'list', 'rows', 'nodes', 'deps', 'chains',
                'workUnits', 'deleteOrder', 'risks', 'automations', 'schemaNodes'):
        if isinstance(value.get(key), list):
            return value[key]
    # The server falls back to the largest serialized array, with ties in key order.
    arrays = [rows for rows in value.values() if isinstance(rows, list)]
    return max(arrays, key=lambda rows: len(json.dumps(
        rows, ensure_ascii=False, separators=(',', ':')).encode('utf-16-le')), default=None)


def download(descriptor, output, downloads, team_id, *, pages_ready):
    if urlparse(descriptor['url']).scheme not in ('https', 'file'):
        raise ValueError('Unsupported URL scheme; obtain an HTTPS link or local file fixture and rerun')
    fmt = descriptor['format']
    digest = descriptor.get('sha256', '')
    body = None
    if fmt in ('ndjson', 'json') and re.fullmatch(r'[a-f0-9]{64}', digest):
        cached = output / f'download-{digest}.{fmt}'
        if cached.is_file():
            data = cached.read_bytes()
            if hashlib.sha256(data).hexdigest() == digest:
                body = data
    if body is None:
        body = downloads.fetch(descriptor, team_id, pages_ready=pages_ready,
                               expired=descriptor.get('expiresInSeconds', 0) <= 0)
    if body is None:
        return None
    verify_bytes(body, descriptor)
    if descriptor['format'] == 'json':
        value = json.loads(body)
        page = page_list(value)
        # Empty/no-list envelopes are serialized as one whole value by the server.
        rows = max(1, len(page)) if page is not None else 1
    elif descriptor['format'] == 'ndjson':
        value = [json.loads(line) for line in body.split(b'\n') if line.strip()]
        rows = len(value)
        if any(not isinstance(row, dict) for row in value):
            raise ValueError('Part rows must be objects; obtain valid NDJSON and rerun')
    else:
        raise ValueError('Unsupported format; request ndjson or a JSON envelope and rerun')
    if 'rows' in descriptor and rows != descriptor['rows']:
        raise ValueError('Row count mismatch; repeat the same selection and rerun')
    # Content hashes provide safe local filenames for untrusted descriptors.
    path = output / ('download-%s.%s' % (hashlib.sha256(body).hexdigest(), descriptor['format']))
    path.write_bytes(body)
    return value, path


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
    return 3, 'Repeat the same selection after returned retryAfterSeconds=%s and rerun' % reply.get('retryAfterSeconds', 'unknown')


def acquire(reply_path, output):
    output.mkdir(parents=True, exist_ok=True)
    reply_output = output / 'reply.json'
    if reply_output.resolve() == reply_path.resolve():
        reply_output = output / 'resolved-reply.json'
    reply_name = reply_output.name

    def publish_reply(payload):
        write_atomic(reply_output, json.dumps(omit_download_links(payload)).encode('utf-8'))

    state_path = output / 'state.json'
    state = json.loads(state_path.read_text()) if state_path.exists() else {'parts': {}}
    state['complete'] = False
    state_path.write_text(json.dumps(state))
    (output / 'rows.ndjson').unlink(missing_ok=True)
    reply = json.loads(reply_path.read_text())
    if not isinstance(reply, dict):
        raise ValueError('Expected a parsed reply object; save the tool payload as JSON and rerun')
    downloads = ResultDownloads(output, urlopen)
    team_id = reply.get('teamId')
    pages_ready = reply.get('status') == 'complete'
    if isinstance(reply.get('failedFile'), dict):
        acquired = download(reply['failedFile'], output, downloads, team_id,
                            pages_ready=reply.get('status') in (None, 'complete'))
        if acquired is not None:
            reply['failedFileRows'], _ = acquired
    publish_reply(reply)
    if reply.get("status") == "failed" and isinstance(reply.get("error"), dict) and reply["error"].get("code") == "result_changed":
        raise ValueError("result_changed: retry the same call up to 3 attempts in total; discard that attempt's parts, wait retryAfterSeconds, call again with identical arguments; after the third attempt stop and report that the data kept changing")
    if reply.get('error') or reply.get('_oversize', {}).get('refusedInline'):
        raise ValueError('Tool refusal %s; read the refusal, correct the selection or access and rerun' % reply.get('error'))
    if 'resultId' not in reply:
        downloads.finish()
        if reply.get('status') in ('running', 'failed'):
            if reply['status'] == 'failed':
                raise ValueError(f'Job failed; read {reply_name}, follow its instruction and rerun')
            return 3, 'Indexing; repeat the same query using returned retryAfterSeconds=%s and rerun' % reply.get('retryAfterSeconds', 'unknown')
        if reply.get('fileError') or reply.get('_oversize', {}).get('fileError'):
            raise ValueError(f'File publication failed; consume {reply_name}, recover missing evidence and rerun')
        meta = reply.get('pagination', reply)
        cursor = reply.get('_truncated', {}).get('nextSkip', meta.get('nextSkip'))
        if cursor is None and meta.get('hasMore'):
            page = page_list(reply)
            if page is not None:
                cursor = meta.get('skip', 0) + len(page)
        if cursor is not None:
            return 3, f'Consume this {reply_name} page, repeat the tool selection with skip={cursor} and rerun'
        if meta.get('hasMore'):
            raise ValueError('Missing row cursor; preserve this page and obtain supported continuation')
        if reply.get('_truncated'):
            raise ValueError('Unresolved truncation; recover omitted evidence and rerun')
        return 0, f'Hydrated; consume {reply_name}'
    parts_dir = output / 'parts'
    parts_dir.mkdir(exist_ok=True)
    if reply.get('status') not in ('running', 'complete', 'failed'):
        raise ValueError('Unknown native status; retrieve a valid tool reply and rerun')
    if (not re.fullmatch(r'[0-9a-fA-F]{64}', str(reply['resultId'])) or
            not isinstance(reply.get('parts'), list) or not isinstance(reply.get('failed'), list) or
            any(type(reply.get(key)) is not int or reply[key] < 0 for key in ('partsTotal', 'totalRows'))):
        raise ValueError('Invalid native job metadata; retrieve a complete tool reply and rerun')
    indexes = [part['index'] for part in reply['parts']]
    if (any(type(index) is not int or index < 0 or index >= reply['partsTotal'] for index in indexes)
            or len(set(indexes)) != len(indexes)):
        raise ValueError('Invalid or duplicate part index; retrieve valid descriptors and rerun')
    reset = (state.get('resultId') != reply['resultId'] or
             (state.get('computedAt') and reply.get('computedAt') and
              state['computedAt'] != reply['computedAt']) or
             len(state['parts']) > reply['partsTotal'] or
             (state.get('batchesDone', 0) > reply.get('batchesDone', 0)) or
             any(str(part['index']) in state['parts'] and
                 any(state['parts'][str(part['index'])].get(key) != part.get(key)
                     for key in ('format', 'sha256', 'bytes', 'rows'))
                 for part in reply['parts']))
    if reset:
        state = {'parts': {}}
        for path in parts_dir.glob('*.ndjson'):
            path.unlink()
    state.update(resultId=reply['resultId'], computedAt=reply.get('computedAt') or state.get('computedAt'),
                 batchesDone=reply.get('batchesDone', 0))
    state['complete'] = False
    state_path.write_text(json.dumps(state))
    (output / 'rows.ndjson').unlink(missing_ok=True)
    parts = state['parts']
    provenance = state.setdefault('provenance', {})
    for descriptor in reply['parts']:
        index = descriptor['index']
        if type(index) is not int or index < 0:
            raise ValueError('Invalid part index; retrieve valid descriptors and rerun')
        acquired = download(descriptor, output, downloads, team_id, pages_ready=pages_ready)
        if acquired is None:
            continue
        _, path = acquired
        shutil.copyfile(path, parts_dir / ('%06d.ndjson' % index))
        parts[str(index)] = {key: descriptor[key] for key in ('format', 'sha256', 'rows', 'bytes') if key in descriptor}
        provenance[str(index)] = reply_provenance(reply)
    publish_reply(reply)
    state_path.write_text(json.dumps(state))
    downloads.finish()
    if reply['status'] == 'running' and downloads.deferred:
        return poll(reply)
    has_whole = any(part['format'] == 'json' for part in parts.values())
    if (reply.get('error') or reply.get('status') == 'failed' or
            ((reply.get('failed') or reply.get('failedTotal')) and not has_whole) or reply.get('fileError') or
            reply.get('_oversize', {}).get('fileError')):
        details = {key: reply[key] for key in ('error', 'failed', 'failedTotal', 'fileError') if key in reply}
        raise ValueError(f'Refusal or partial failure {json.dumps(details)}; read {reply_name}, resolve the failure and rerun')
    if 'nextPartsFrom' in reply:
        return 3, 'Repeat the same tool selection with partsFrom=%s and rerun' % reply['nextPartsFrom']
    if reply['status'] == 'running':
        return poll(reply)
    if set(map(int, parts)) != set(range(reply['partsTotal'])):
        return 3, 'Repeat the same selection with partsFrom=0 to retrieve missing parts and rerun'
    unconfirmed = next((index for index in range(reply['partsTotal'])
                        if not matches_completion(state, str(index), reply)), None)
    if unconfirmed is not None:
        return 3, ('Repeat the same selection with partsFrom=%s to confirm completed descriptors and rerun'
                   % unconfirmed)
    if sum(part['rows'] for part in parts.values()) != reply['totalRows']:
        raise ValueError('Total row count mismatch; retrieve all part cursors and rerun')
    whole = None
    for index, part in parts.items():
        path = parts_dir / ('%06d.ndjson' % int(index))
        body = path.read_bytes()
        if part['format'] == 'json':
            if len(parts) != 1:
                raise ValueError('Whole-result document requires exactly one part')
            whole = json.loads(body)
            page = page_list(whole)
            count = max(1, len(page)) if page is not None else 1
        else:
            count = len([json.loads(line) for line in body.split(b'\n') if line.strip()])
        verify_bytes(body, part)
        if count != part['rows']:
            raise ValueError('Held part changed on disk; retrieve that part again and rerun')
    page = {**whole, **reply} if isinstance(whole, dict) else reply
    count = len(page_list(whole)) if page_list(whole) is not None else reply['totalRows']
    action = row_continuation(page, count)
    if action:
        return 3, action
    if whole is not None:
        if not isinstance(whole, dict):
            raise ValueError('Expected a whole-result reply object')
        failures = whole.get('failed', reply['failed'])
        if (any(f not in failures for f in reply['failed']) or
                len(failures) != reply.get('failedTotal', len(failures))):
            raise ValueError('Whole-result failure count mismatch')
        publish_reply(whole)
        if failures:
            raise ValueError(f'Partial failure; read {reply_name} and reconcile failures')
        state['complete'] = True
        state_path.write_text(json.dumps(state))
        return 0, f'Hydrated; consume {reply_name}'
    with (output / 'rows.ndjson').open('wb') as merged:
        for index in sorted(map(int, parts)):
            with (parts_dir / ('%06d.ndjson' % index)).open('rb') as source:
                shutil.copyfileobj(source, merged)
    state['complete'] = True
    state_path.write_text(json.dumps(state))
    return 0, 'Verified; consume rows.ndjson'


def main():
    parser = ActionParser(description=__doc__)
    parser.add_argument('reply', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        code, message = acquire(args.reply, args.output)
    except ReadPages as request:
        code, message = 3, str(request)
    except DownloadError as error:
        print(f"Incomplete: {error}; rerun.", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print('Incomplete: %s. Correct the reply or repeat the tool selection and rerun.' % error, file=sys.stderr)
        return 1
    print(message)
    return code


if __name__ == '__main__':
    sys.exit(main())
