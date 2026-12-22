#!/usr/bin/env python3
"""Export local Video Lab snapshots or aggregate reviewed public reports."""

import argparse
import csv
import json
from contextlib import ExitStack
from pathlib import Path

from generate import ROOT, load_cases
from hosting import load_hosts

PLATFORMS = ('Windows', 'Linux', 'Android', 'iOS')
FIELDS = ('id', 'engine', 'outcome', 'start_ms', 'position_ms', 'picture', 'sound')
SUCCESS = {'Complete', 'Sampled', 'LiveStarted'}
PLAYBACK = SUCCESS | {'EarlyEnd', 'EndTimeout', 'Stalled'}
OUTCOMES = PLAYBACK | {
    'Stopped', 'StartTimeout', 'Unknown', 'InvalidURL', 'AccessDenied', 'PlayerError', 'RateLimited',
}
MARKER = '[VideoLab:v1] '


def scenarios():
    kinds = {case.id: 'codec' for case in load_cases('matrix')}
    kinds.update((host['id'], host['kind']) for host in load_hosts())
    return kinds


def validate_result(row, kinds):
    if not isinstance(row, dict) or row.keys() != set(FIELDS):
        raise ValueError('unexpected result fields')
    case = row['id']
    if not isinstance(case, str) or case not in kinds:
        raise ValueError('unknown scenario')
    kind = kinds[case]
    if row['engine'] not in ('AVPro', 'Unity') or (kind == 'live' and row['engine'] != 'AVPro'):
        raise ValueError('invalid engine for scenario')
    if row['picture'] not in (('-',) if kind == 'audio' else ('?', 'Y', 'N')):
        raise ValueError('invalid picture mark')
    if row['sound'] not in ('?', 'Y', 'N'):
        raise ValueError('invalid sound mark')

    start, position = row['start_ms'], row['position_ms']
    if type(start) is not int or not -1 <= start <= 20_000:
        raise ValueError('invalid start_ms')
    if type(position) is not int or not 0 <= position <= 2_147_483_647:
        raise ValueError('invalid position_ms')
    if position and (start == -1 or kind == 'live'):
        raise ValueError('unexpected playhead position')
    outcome = row['outcome']
    if not isinstance(outcome, str) or outcome not in OUTCOMES:
        raise ValueError('unknown outcome')
    if (outcome in PLAYBACK and start == -1) or (outcome == 'StartTimeout' and start != -1):
        raise ValueError('inconsistent start time')
    if kind == 'live' and outcome in ('Stalled', 'EndTimeout'):
        raise ValueError('live streams have no timeline check')
    if outcome == 'Complete' and (kind != 'codec' or position < 14_000):
        raise ValueError('invalid codec completion')
    if outcome == 'Sampled' and (kind in ('codec', 'live') or position < 10_000):
        raise ValueError('invalid sample')
    if outcome == 'LiveStarted' and kind != 'live':
        raise ValueError('expected a live stream')
    return case, row['engine']


def snapshots(log, kinds):
    latest = None
    # Require the newline too: VRChat may still be writing the final record.
    with log.open(encoding='utf-8', errors='replace', newline='') as stream:
        for line in stream:
            _, marker, payload = line.partition(MARKER)
            if not marker:
                continue
            payload = payload.removesuffix('\n').removesuffix('\r')
            if payload == 'BEGIN':
                latest = {}
                continue
            if latest is None or not line.endswith('\n') or not payload.startswith('RESULT '):
                continue
            fields = payload.removeprefix('RESULT ').split(' ')
            if len(fields) != len(FIELDS):
                continue
            row = dict(zip(FIELDS, fields))
            try:
                for key in ('start_ms', 'position_ms'):
                    value = int(row[key])
                    if str(value) != row[key]:
                        raise ValueError('noncanonical integer')
                    row[key] = value
                pair = validate_result(row, kinds)
            except ValueError:
                # Logs can contain arbitrary text. Only copy valid catalog snapshots.
                continue
            latest[pair] = row
    if not latest:
        raise ValueError('no complete Video Lab results after the last BEGIN')
    return list(latest.values())


def export(log, platform, prefix, kinds):
    results = snapshots(log, kinds)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation protects the input even through hard links and symlinks.
    with ExitStack() as cleanup:
        with Path(f'{prefix}.json').open('x', encoding='utf-8') as stream:
            cleanup.callback(Path(stream.name).unlink)
            json.dump({'schema': 1, 'platform': platform, 'results': results}, stream, indent=2)
            stream.write('\n')
        with Path(f'{prefix}.csv').open('x', encoding='utf-8', newline='') as stream:
            cleanup.callback(Path(stream.name).unlink)
            writer = csv.DictWriter(stream, fieldnames=('platform', *FIELDS))
            writer.writeheader()
            for row in results:
                writer.writerow({'platform': platform, **row})
        cleanup.pop_all()


def unique_object(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError('duplicate JSON key')
    return obj


def load_report(path, kinds):
    if path.is_symlink() or not path.is_file():
        raise ValueError('expected a regular report file')
    with path.open(encoding='utf-8') as stream:
        report = json.load(stream, object_pairs_hook=unique_object)
    if not isinstance(report, dict) or report.keys() != {'schema', 'platform', 'results'}:
        raise ValueError('unexpected report fields')
    if type(report['schema']) is not int or report['schema'] != 1:
        raise ValueError('invalid schema')
    if report['platform'] not in PLATFORMS:
        raise ValueError('invalid platform')
    results = report['results']
    if not isinstance(results, list) or not 1 <= len(results) <= len(kinds) * 2:
        raise ValueError('invalid results list')
    seen = set()
    for index, row in enumerate(results, 1):
        try:
            pair = validate_result(row, kinds)
            if pair in seen:
                raise ValueError('duplicate scenario and engine')
            seen.add(pair)
        except ValueError as error:
            raise ValueError(f'result {index}: {error}') from error
    return report


def stats(directory, kinds):
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError('expected a reports directory')
    reports = 0
    rows = {}
    for path in directory.glob('*.json'):
        try:
            report = load_report(path, kinds)
        except ValueError as error:
            raise ValueError(f'{path}: {error}') from error
        reports += 1
        for result in report['results']:
            if result['outcome'] == 'Stopped':
                continue
            platform, engine, case = report['platform'], result['engine'], result['id']
            key = platform, engine, case
            if key not in rows:
                rows[key] = dict(platform=platform, engine=engine, id=case, attempts=0, success=0,
                                 picture_yes=0, picture_known=0, sound_yes=0, sound_known=0)
            row = rows[key]
            row['attempts'] += 1
            row['success'] += result['outcome'] in SUCCESS
            for mark in ('picture', 'sound'):
                row[mark + '_known'] += result[mark] in ('Y', 'N')
                row[mark + '_yes'] += result[mark] == 'Y'
    return {'reports': reports, 'rows': [rows[key] for key in sorted(rows)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    local = commands.add_parser('export', help='save the latest session locally; never upload raw logs')
    local.add_argument('log', type=Path)
    local.add_argument('--platform', required=True, choices=PLATFORMS)
    local.add_argument('--output', type=Path, required=True, help='new file prefix for .json and .csv')
    commands.add_parser('stats', help='print aggregate JSON for reviewed reports/*.json')
    args = parser.parse_args()
    try:
        kinds = scenarios()
        if args.command == 'export':
            export(args.log, args.platform, args.output, kinds)
        else:
            print(json.dumps(stats(ROOT / 'reports', kinds)))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
