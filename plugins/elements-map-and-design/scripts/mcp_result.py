"""Acquire saved Model Context Protocol (MCP) results without losing coverage.

hydrate restores manifest parts under their original list key. acquire_native collects one
native job page, retaining its result identity and indexed parts across cursors.
Callers poll running jobs and request nextPartsFrom before using the rows.
"""
from datetime import datetime, timezone
import hashlib
from functools import wraps
from http.client import HTTPException
import json
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import urlopen
from urllib.parse import parse_qs, urlsplit

from result_pages import RESULT_NOT_READY_RECOVERY, PagesError, join_pages


class AcquisitionError(ValueError):
    pass


class DownloadError(AcquisitionError):
    pass


class ExpiredLink(DownloadError):
    pass


class ReadPages(Exception):
    def __init__(self, files, problems=()):
        super().__init__('saved result pages are needed')
        self.files = list(files)
        self.problems = list(problems)

    @classmethod
    def raise_pending(cls, requests):
        files = []
        problems = []
        for request in requests:
            files.extend(file for file in request.files if file not in files)
            problems.extend(problem for problem in request.problems if problem not in problems)
        if files:
            raise cls(files, problems)

    def report(self):
        for problem in self.problems:
            print(problem, file=sys.stderr)
        print(json.dumps({
            'status': 'read_pages',
            'files': self.files,
            'next': 'Read each file with read_result_file, save every page reply into its pagesDir, '
                    'then rerun this command unchanged.',
        }))
        return 3


def report_read_pages(command):
    @wraps(command)
    def run(*args, **kwargs):
        try:
            return command(*args, **kwargs)
        except ReadPages as exc:
            return exc.report()
    return run


_BLOCKED_BODY = re.compile(
    rb'host_not_allowed|not allowed by|host .{0,253} is not allowed|blocked by (network )?policy|proxy',
    re.IGNORECASE,
)


def _signature_expired(link):
    query = {key.lower(): values[0] for key, values in parse_qs(link.query).items()}
    try:
        if 'x-amz-expires' in query:
            signed_at = datetime.strptime(query['x-amz-date'], '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
            deadline = signed_at.timestamp() + int(query['x-amz-expires'])
        else:
            deadline = int(query['expires'])
    except (KeyError, ValueError, OverflowError):
        return False
    return time.time() >= deadline


def classify_http_error(response, link):
    """Classify an HTTP error and close its response without exposing its URL."""
    with response:
        reason = next((value.lower() for key, value in (response.headers or {}).items()
                       if key.lower() == 'x-deny-reason'), '')
        if response.code == 407 or 'host_not_allowed' in reason:
            return 'blocked'
        try:
            body = response.read().lower() if response.fp is not None else b''
        except (OSError, HTTPException):
            body = b''
        if _BLOCKED_BODY.search(body):
            return 'blocked'
        if b'request has expired' in body or (b'accessdenied' in body and _signature_expired(link)):
            return 'expired'
        return 'failed'


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _page_problem(error, pages):
    discard = f'Discard the saved pages in {pages}'
    if error.code in ('result_changed', 'result_file_not_found'):
        raise DownloadError(f'{error.code}: {discard} and call the original tool again once '
                            'with the same arguments, including its teamId when known.') from None
    if error.code == 'result_not_ready':
        raise DownloadError(f'{error.code}: {RESULT_NOT_READY_RECOVERY} Pages folder: {pages}') from None
    if error.code in ('invalid_reply', 'inconsistent_total', 'conflicting_duplicate', 'overlap',
                      'premature_end', 'invalid_end', 'incomplete', 'gap'):
        message = re.sub(r'https?://\S+', '[result link]', str(error))
        return f'{pages}: {message}'
    return f'{pages}: could not join saved result pages'


def _read_saved_pages(descriptor, cache_dir, team_id):
    file_id = descriptor['fileId']
    digest = descriptor.get('sha256')
    key = digest if digest and len(digest) == 64 and all(c in '0123456789abcdef' for c in digest) else _hash(file_id.encode())[:16]
    pages = Path(cache_dir or '.') / 'pages' / key
    pending = dict(fileId=file_id, bytes=descriptor.get('bytes'), sha256=digest, pagesDir=str(pages))
    team_id = descriptor.get('teamId') or team_id
    if team_id and not file_id.startswith('rf1.r.user-'):
        pending['teamId'] = team_id
    problems = []
    if pages.exists():
        try:
            raw = join_pages(pages)
            _verify_bytes(raw, descriptor)
            return raw, None
        except PagesError as exc:
            if exc.code == 'invalid_cursor':
                problem = f'invalid_cursor: Discard the saved pages in {pages} and restart this file without a cursor.'
                raise ReadPages([pending], [problem]) from None
            problems.append(_page_problem(exc, pages))
        except AcquisitionError as exc:
            problems.append(f'{pages}: {exc}')
    return None, ReadPages([pending], problems)


def _verify_bytes(raw, descriptor):
    if descriptor.get('bytes') is not None and len(raw) != descriptor['bytes']:
        raise AcquisitionError('download byte count differs from descriptor')
    if descriptor.get('sha256') and _hash(raw) != descriptor['sha256'].lower():
        raise AcquisitionError('download SHA-256 differs from descriptor')


def _verified_part_data(raw, descriptor):
    if not isinstance(raw, str) or not descriptor.get('sha256'):
        return False
    try:
        _verify_bytes(raw.encode('utf-8'), descriptor)
    except AcquisitionError:
        return False
    return True


def _write_verified(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(raw)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def download(descriptor, *, cache_dir=None, team_id=None, encoding='utf-8-sig', pages_ready=True):
    link = urlsplit(descriptor['url'])
    if link.scheme != 'https':
        raise AcquisitionError('part URL must use https')
    digest = descriptor.get('sha256')
    cached = None
    if cache_dir is not None and digest and re.fullmatch(r'[a-fA-F0-9]{64}', digest):
        cached = Path(cache_dir) / 'verified' / digest.lower()
        try:
            raw = cached.read_bytes()
            _verify_bytes(raw, descriptor)
        except (FileNotFoundError, AcquisitionError):
            pass
        else:
            return raw.decode(encoding)
    pending = None
    if pages_ready and descriptor.get('fileId'):
        raw, pending = _read_saved_pages(descriptor, cache_dir, team_id)
        if raw is not None:
            return raw.decode(encoding)
    try:
        with urlopen(descriptor['url'], timeout=30) as response:
            raw = response.read()
    except HTTPError as exc:
        if classify_http_error(exc, link) == 'expired':
            raise ExpiredLink(f'part link expired for {link.hostname}. Request fresh links for the same operation.') from None
    except (HTTPException, OSError):
        pass
    else:
        _verify_bytes(raw, descriptor)
        if cached is not None:
            _write_verified(cached, raw)
        return raw.decode(encoding)
    if pending is not None:
        raise pending
    raise DownloadError(f'download failed for {link.hostname}: there is no read fallback for this file')


class _Downloads:
    def __init__(self, cache_dir):
        self.cache_dir = cache_dir
        self.files = []
        self.problems = []
        self.errors = []

    def fetch(self, descriptor, team_id, *, encoding='utf-8-sig', pages_ready=True):
        try:
            return download(descriptor, cache_dir=self.cache_dir, team_id=team_id, encoding=encoding,
                            pages_ready=pages_ready)
        except ReadPages as exc:
            self.files.extend(file for file in exc.files if file not in self.files)
            self.problems.extend(exc.problems)
        except DownloadError as exc:
            self.errors.append(exc)
        return None

    def finish(self):
        if self.errors:
            raise self.errors[0]
        if self.files:
            raise ReadPages(self.files, self.problems)


RESULT_CHANGED_RULE = ("When a reply has status:\"failed\" and error.code:\"result_changed\", discard that attempt's "
                       'parts, wait retryAfterSeconds, call again with identical arguments, at most 3 attempts '
                       'in total; after the third, stop and report that the data kept changing.')


def hydrate(value, list_key='items', *, cache_dir=None, team_id=None):
    """Restore manifest parts; list_key names the original list omitted by the server."""
    downloads = _Downloads(cache_dir)
    result = _hydrate(value, list_key, downloads, team_id)
    downloads.finish()
    return result


def _hydrate(value, list_key, downloads, team_id):
    if isinstance(value, list):
        return [_hydrate(item, list_key, downloads, team_id) for item in value]
    if not isinstance(value, dict):
        return value
    team_id = team_id or value.get('teamId')
    oversize = value.get('_oversize')
    if isinstance(oversize, dict) and oversize.get('refusedInline'):
        raise AcquisitionError('inline result refused; repeat with delivery:file')
    if value.get('status') == 'failed' and value.get('resultId'):
        raise AcquisitionError('result failed: ' + str(value.get('error')) + ' ' + RESULT_CHANGED_RULE)
    if 'partRows' in value:
        return value
    cached_data = value.get('partData') or {}
    if (isinstance(value.get('parts'), list)
            and all(isinstance(part, dict) and (part.get('url') or str(part.get('index')) in cached_data)
                    for part in value['parts'])):
        parts = value['parts']
        total = value.get('partsTotal')
        if (not isinstance(parts, list) or type(total) is not int or total < 0
                or type(value.get('totalRows')) is not int or value['totalRows'] < 0):
            raise AcquisitionError('manifest final counts are missing or invalid')
        indices = [part.get('index') for part in parts]
        if (any(type(index) is not int or not 0 <= index < total for index in indices)
                or len(indices) != len(set(indices))):
            raise AcquisitionError('manifest part indexes are invalid or duplicated')
        covered = set(indices) == set(range(total))
        if not covered and value.get('nextPartsFrom') is None and value.get('status') != 'running':
            raise AcquisitionError('manifest does not account for every part index')
        if value.get('status') != 'complete':
            return dict(value)
        result = dict(value)
        data = dict(cached_data)
        for part in parts:
            index = str(part['index'])
            if not _verified_part_data(data.get(index), part):
                if not part.get('url'):
                    raise AcquisitionError('cached part could not be verified; restart acquisition')
                data[index] = downloads.fetch(part, team_id, encoding='utf-8')
        failed_file = value.get('failedFile')
        failed_rows = None
        if failed_file and failed_file.get('url') and value.get('failedTotal', 0) > len(value.get('failed') or []):
            failed_raw = downloads.fetch(failed_file, team_id)
            if failed_raw is None:
                return result
            failed_rows = [json.loads(line) for line in failed_raw.split('\n') if line.strip()]
        if any(raw is None for raw in data.values()):
            return result
        rows = []
        count = 0
        for part in sorted(parts, key=lambda p: p['index']):
            raw = data[str(part['index'])].removeprefix('\ufeff')
            if part.get('format', 'ndjson') == 'json':
                if total != 1:
                    raise AcquisitionError('whole-result JSON requires one part')
                full = json.loads(raw)
                size = whole_rows(full)
                if isinstance(full, dict):
                    result.update(full)
                    # The envelope owns acquisition status, totals and continuations.
                    for key in ('status', 'parts', 'partsTotal', 'totalRows', 'resultId',
                                'nextPartsFrom', 'failedTotal', 'hasMore', 'skip', 'nextSkip', '_truncated'):
                        if key in value:
                            result[key] = value[key]
                else:
                    result[list_key] = full
            elif part.get('format', 'ndjson') == 'ndjson':
                entries = [json.loads(line) for line in raw.split('\n') if line.strip()]
                size = len(entries)
                rows.extend(entries)
            else:
                raise AcquisitionError('this collector requires ndjson or json parts')
            if part.get('rows') != size:
                raise AcquisitionError('part row count differs from descriptor')
            count += size
        if any(p.get('format', 'ndjson') == 'ndjson' for p in parts):
            result[list_key] = rows
        if failed_rows is not None:
            result['failed'] = failed_rows
        if result.get('failedFile'):
            result['failedFile'] = without_link(result['failedFile'])
        if covered and value.get('nextPartsFrom') is None:
            if count != value['totalRows']:
                raise AcquisitionError('manifest row total differs from acquired rows')
            if result.get('failedTotal', 0) != len(result.get('failed') or []):
                raise AcquisitionError('manifest failure coverage is incomplete')
            result.pop('parts', None)
            result.pop('partData', None)
        else:
            result['parts'] = [without_link(part) for part in parts]
            result['partData'] = data
        return result
    return {key: _hydrate(item, list_key, downloads, team_id) for key, item in value.items()}


def without_link(part):
    return {key: value for key, value in part.items() if key != 'url'}


def whole_rows(document):
    """Server row count for one whole-result document, including an empty list."""
    if isinstance(document, list):
        return len(document) or 1
    if isinstance(document, dict):
        # Keep this priority in sync with responseBudget.nodi.js's findListKey.
        for key in ('items', 'objects', 'list', 'rows', 'nodes', 'deps', 'chains',
                    'workUnits', 'deleteOrder', 'risks', 'automations', 'schemaNodes'):
            if isinstance(document.get(key), list):
                return len(document[key]) or 1
        # JavaScript measures compact JSON in UTF-16 code units.
        lists = (value for value in document.values() if isinstance(value, list))
        largest = max(lists, default=[], key=lambda value: len(
            json.dumps(value, ensure_ascii=False, separators=(',', ':'))
            .encode('utf-16-le', errors='surrogatepass')))
        return len(largest) or 1
    return 1


def native_errors(reply):
    errors = []
    if reply.get('status') != 'complete':
        errors.append('native job is not complete: ' + str(reply.get('status')))
    if not reply.get('resultId'):
        errors.append('native job has no resultId')
    if not isinstance(reply.get('partsTotal'), int) or reply['partsTotal'] < 0 or not isinstance(reply.get('totalRows'), int) or reply['totalRows'] < 0:
        errors.append('native job final counts are missing or invalid')
    parts = reply.get('parts') or []
    indices = [part['index'] for part in parts]
    if len(indices) != len(set(indices)) or set(indices) != set(range(reply.get('partsTotal', -1))):
        errors.append('native job does not account for every part index')
    if reply.get('nextPartsFrom') is not None:
        errors.append('native job has another part cursor')
    if reply.get('failedTotal', len(reply.get('failed') or [])) != len(reply.get('failed') or []):
        errors.append('native job failure coverage is incomplete')
    if reply.get('batchesDone') is not None and reply.get('batchesTotal') != reply['batchesDone']:
        errors.append('native job batches are incomplete')
    return errors


def acquire_native(reply, previous=None, *, cache_dir=None, team_id=None):
    """Download indexed newline-delimited JSON parts, joining only the same job."""
    if reply.get('status') == 'failed':
        raise AcquisitionError('result failed: ' + str(reply.get('error')) + ' ' + RESULT_CHANGED_RULE)
    result = dict(reply)
    previous = previous or {}
    running = reply.get('status') == 'running'
    pages_ready = reply.get('status') == 'complete'
    if running and previous.get('status') == 'complete':
        previous = {}
    if (previous.get('computedAt') and reply.get('computedAt')
            and previous['computedAt'] != reply['computedAt']):
        raise AcquisitionError('computedAt changed. Restart acquisition for this attempt')
    if previous and previous.get('resultId') != reply.get('resultId'):
        first_identity = (not previous.get('resultId') and reply.get('resultId')
                          and previous.get('status') == 'running'
                          and not any(previous.get(key) for key in ('parts', 'partRows', 'partData', 'rows')))
        if not first_identity:
            raise AcquisitionError('resultId changed; restart acquisition for this attempt')
    parts = {part['index']: dict(part) for part in previous.get('parts', [])}
    records, raw_parts = {}, {}
    prior_data = previous.get('partData') or {}
    downloads = _Downloads(cache_dir)
    team_id = team_id or reply.get('teamId') or previous.get('teamId')
    for part in reply.get('parts') or []:
        parts[part['index']] = dict(part)
    for index, part in parts.items():
        key = str(index)
        if _verified_part_data(prior_data.get(key), part):
            raw_parts[key] = prior_data[key]
        elif part.get('url'):
            raw = downloads.fetch(part, team_id, encoding='utf-8', pages_ready=pages_ready)
            if raw is not None:
                raw_parts[key] = raw
        else:
            downloads.errors.append(DownloadError('cached part could not be verified; restart acquisition'))
    if not running and (downloads.files or downloads.errors):
        if reply.get('failedTotal', 0) > len(reply.get('failed') or []) and reply.get('failedFile'):
            downloads.fetch(reply['failedFile'], team_id)
        downloads.finish()
    document_failures = None
    counted_rows = 0
    for index, part in sorted(parts.items()):
        if str(index) not in raw_parts:
            continue
        raw = raw_parts[str(index)]
        if raw.startswith('\ufeff'):
            raw = raw[1:]
        if part.get('format', 'ndjson') == 'json':
            if reply.get('partsTotal') != 1:
                raise AcquisitionError('whole-result JSON requires one part')
            whole = json.loads(raw)
            size = whole_rows(whole)
            if isinstance(whole, list):
                rows = whole
            elif isinstance(whole, dict):
                lists = [v for k, v in whole.items() if isinstance(v, list) and k != 'failed']
                if len(lists) > 1:
                    raise AcquisitionError('whole-result JSON has multiple lists; use generic mode with the original list key')
                rows = lists[0] if lists else [whole]
                result.update(whole)
                result.update(reply)
                document_failures = whole.get('failed')
            else:
                rows = [whole]
        elif part.get('format', 'ndjson') == 'ndjson':
            rows = [json.loads(line) for line in raw.split('\n') if line.strip()]
            size = len(rows)
        else:
            raise AcquisitionError('this collector requires ndjson or json parts')
        if part.get('rows') is not None and size != part['rows']:
            raise AcquisitionError('part row count differs from descriptor')
        counted_rows += size
        records[str(index)] = rows
    result['parts'] = [without_link(parts[index]) for index in sorted(parts) if str(index) in records]
    if team_id:
        result['teamId'] = team_id
    result['partRows'] = records
    result['partData'] = raw_parts
    result['rows'] = [row for rows in records.values() for row in rows]
    failures = list(document_failures if document_failures is not None else (reply.get('failed') or []))
    if reply.get('failedTotal', len(failures)) > len(failures) and reply.get('failedFile'):
        raw = downloads.fetch(reply['failedFile'], team_id, pages_ready=pages_ready)
        if not running:
            downloads.finish()
        if raw is not None:
            failures = [json.loads(line) for line in raw.split('\n') if line.strip()]
    if result.get('failedFile'):
        result['failedFile'] = without_link(result['failedFile'])
    if running and downloads.errors:
        result.pop('nextPartsFrom', None)
    result['failed'] = failures
    errors = native_errors(result)
    if not errors and counted_rows != result.get('totalRows'):
        raise AcquisitionError('native job row total differs from acquired rows')
    return result


def load(path, list_key='items', *, cache_dir=None, team_id=None):
    path = Path(path)
    return hydrate(json.loads(path.read_text(encoding='utf-8')), list_key,
                   cache_dir=cache_dir if cache_dir is not None else path.parent, team_id=team_id)


def owner_api(component):
    """Canonical field owner, independently of its display label."""
    identity = component.get('identity') or ''
    if '.fields.' in identity:
        return identity.split('.fields.', 1)[0].split('.')[-1]
    full = (component.get('sf') or {}).get('fullApiName') or component.get('full_api_name') or ''
    if '/' in full:
        return full.split('/', 1)[0]
    path = component.get('parentPath') or []
    if isinstance(path, str):
        parts = path.split('.')
        if len(parts) >= 2 and parts[-1].casefold() in ('fields', 'recordtypes', 'recordtype'):
            return parts[-2]
        return None
    for parent in reversed(path):
        if isinstance(parent, dict):
            sf = parent.get('sf') or {}
            api = sf.get('apiName') or parent.get('apiName')
            if api:
                return api
    return None


def map_name(value):
    value = str(value).strip()
    if not 2 <= len(value) <= 80:
        raise ValueError('map name must contain 2-80 characters after trimming')
    return value


def write_complete(result):
    if result.get('status') == 'running' or result.get('error'):
        return False
    if result.get('saved') is True:
        return result.get('version') is not None and isinstance(result.get('idMap'), dict)
    issues = result.get('issues') or result.get('warnings') or []
    return (result.get('saved') is False and result.get('version') is not None
            and any((item.get('code') if isinstance(item, dict) else item) == 'unchanged' for item in issues))


def bind_step(function):
    """Carry a drawing's selected server and space into every emitted call."""
    from functools import wraps
    @wraps(function)
    def bound(workdir, *args, **kwargs):
        step = function(workdir, *args, **kwargs)
        path = Path(workdir) / 'connection.json'
        if path.exists():
            connection = json.loads(path.read_text())
            if not connection.get('teamId') or not connection.get('server'):
                raise AcquisitionError('connection.json requires server and teamId')
            def bind(value):
                if not isinstance(value, dict):
                    return
                if isinstance(value.get('arguments'), dict):
                    value['arguments']['teamId'] = connection['teamId']
                if value.get('diagramId') and value.get('saveTo'):
                    value['teamId'] = connection['teamId']
                for nested in value.values():
                    if isinstance(nested, list):
                        for item in nested:
                            bind(item)
                    elif isinstance(nested, dict):
                        bind(nested)
            bind(step)
            step['server'] = connection['server']
        return step
    return bound


def has_continuation(value):
    if isinstance(value, list):
        return any(has_continuation(item) for item in value)
    if isinstance(value, dict):
        if value.get('_truncated') or value.get('hasMore') or value.get('nextSkip') is not None or value.get('nextPartsFrom') is not None:
            return True
        return any(has_continuation(item) for item in value.values())
    return False


def require_complete(value):
    if isinstance(value, dict):
        if value.get('status') == 'running':
            raise AcquisitionError('result is running; poll the same operation using its retry instruction')
        if 'parts' in value:
            raise AcquisitionError('manifest acquisition is incomplete; follow nextPartsFrom as partsFrom')
        if value.get('status') == 'failed' or value.get('error'):
            raise AcquisitionError('result failed: ' + str(value.get('error') or value.get('message')) + ' ' + RESULT_CHANGED_RULE)
    if has_continuation(value):
        raise AcquisitionError('result has another page; hydrate and merge every page with acquire_result.py generic')
    return value


def verify_rows(path):
    path = Path(path)
    register = path.with_name(path.name + '.acquisition.json')
    if not register.exists():
        raise AcquisitionError(f'{path}: native rows need terminal acquisition evidence in {register.name}')
    reply = json.loads(register.read_text())
    errors = native_errors(reply)
    if errors:
        raise AcquisitionError(f'{path}: ' + '; '.join(errors))
    raw = path.read_bytes()
    if reply.get('savedSha256') != hashlib.sha256(raw).hexdigest():
        raise AcquisitionError(f'{path}: acquired row file digest differs from its evidence')
    count = sum(bool(line.strip()) for line in raw.decode('utf-8-sig').split('\n'))
    expected = sum(len(rows) for rows in reply['partRows'].values()) if 'partRows' in reply else reply['totalRows']
    if count != expected:
        raise AcquisitionError(f'{path}: acquired row count differs from final totalRows')
    return reply


def write_recovery(result):
    if result.get('status') == 'running':
        return {'action': 'copy-running', 'mapId': result.get('mapId'),
                'how': 'Poll this map outline to complete, then read the current level before repeating the original write.'}
    error = result.get('error')
    code = error.get('code') if isinstance(error, dict) else error
    if code in ('save_failed', 'partial_save'):
        return {'action': 'reconcile-write', 'error': code,
                'how': 'Read the level and outline, reconcile resource, attachment, child and header side effects, and recover genuine saved refs before replay.'}
    return None
