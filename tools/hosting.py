"""Offline catalog checks shared by the Unity builder, reports and Pages."""

import json
import re
import sys
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import generate

CATALOG = generate.ROOT / 'catalog/hosting.json'
MATRIX = generate.OUTPUT / 'matrix'
DOMAIN = re.compile(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}')


def check_url(url, domains, host_id):
    uri = urlsplit(url)
    host = uri.hostname or ''
    if (uri.scheme != 'https' or uri.netloc.lower() != host or not DOMAIN.fullmatch(host)
            or '#' in url or '\\' in url or re.search(r'[\x00-\x20\x7f]', url)
            or ('?' in url and not (host_id == 'youtube' and re.fullmatch(r'v=[\w-]{11}', uri.query, re.ASCII)))):
        raise ValueError(f'{host_id}: use a public HTTPS URL without credentials, signatures or fragments')
    if domains and not any(host == d.removeprefix('*.') or (d.startswith('*.') and host.endswith(d[1:]))
                           for d in domains):
        raise ValueError(f'{host_id}: unexpected domain')
    if host_id == 'vkvideo' and not re.fullmatch(r'/video-?\d+_\d+/?', uri.path):
        raise ValueError('vkvideo: expected a public video page')


def validate(data):
    if set(data) != {'hosts', 'revision', 'whitelist', 'experimental'} or not isinstance(data['hosts'], list):
        raise ValueError('Invalid hosting catalog')
    date.fromisoformat(data['revision'])
    check_url(data['whitelist'], ['creators.vrchat.com'], 'whitelist')
    seen = {case.id for case in generate.load_cases('matrix')} | {'manual'}
    for row in data['hosts']:
        if (not isinstance(row, dict) or set(row) != {'id', 'name', 'group', 'domains', 'kind', 'url', 'source'}
                or not all(isinstance(s, str) for s in row.values())):
            raise ValueError('Invalid host fields')
        key = row['id']
        if key in seen or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', key) or not row['name'].strip():
            raise ValueError('Invalid or duplicate ID or missing name')
        seen.add(key)
        domains = [d.strip() for d in row['domains'].split(',')]
        if not all(DOMAIN.fullmatch(d.removeprefix('*.')) for d in domains):
            raise ValueError(f'{key}: invalid domains')
        if row['kind'] not in ('vod', 'file', 'audio', 'live', 'hls'):
            raise ValueError(f'{key}: invalid kind')
        if row['url']:
            check_url(row['url'], domains, key)
        if row['source']:
            check_url(row['source'], [], 'source')
    generate.expect('hosting groups', Counter(h['group'] for h in data['hosts']),
                    {'trusted': 13, 'regional': 2, 'community': 13})
    experimental = data['experimental']
    host_ids = {row['id'] for row in data['hosts']}
    if (not isinstance(experimental, list) or not all(isinstance(k, str) and k in host_ids for k in experimental)
            or len(experimental) != len(set(experimental))):
        raise ValueError('Experimental entries must be unique hosting IDs')
    return data['hosts']


def load_hosts():
    return validate(json.loads(CATALOG.read_text(encoding='utf-8')))


def check_matrix():
    generate.check_target(MATRIX, True)
    manifest = json.loads((MATRIX / 'manifest.json').read_text(encoding='utf-8'))
    cases = generate.load_cases('matrix')
    generate.expect('matrix (regenerate if stale)', [t['id'] for t in manifest['tests']], [c.id for c in cases])
    for test in manifest['tests']:
        generate.expect(test['path'], (MATRIX / test['path']).stat().st_size, test['bytes'])
    return [i for i, case in enumerate(cases) if case.smoke]


def editor():
    # The window passes its exact snapshot; reject stale edits rather than overwriting a changed catalog.
    draft = json.load(sys.stdin)
    data = json.loads(CATALOG.read_text(encoding='utf-8'))
    if sys.argv[1:] == ['save']:
        edits = {row['id']: row['url'] for row in validate(draft)}
        for host in data['hosts']:
            host['url'] = edits[host['id']]
    elif sys.argv[1:] != ['build']:
        raise ValueError('Expected save or build')
    if data != draft:
        raise ValueError('Catalog changed or unsaved. Reopen Configure or save URLs first.')
    validate(data)
    indices = check_matrix()
    if sys.argv[1] == 'save':
        with tempfile.TemporaryDirectory(dir=CATALOG.parent) as tmp:
            output = Path(tmp) / CATALOG.name
            output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            output.replace(CATALOG)
    print(*indices)


if __name__ == '__main__':
    try:
        editor()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        sys.exit(str(exc))
