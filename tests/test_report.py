import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
sys.path.insert(0, str(TOOLS))
import report


COMPLETE = dict(id='h264-aac-mp4', engine='AVPro', outcome='Complete', start_ms=235,
                position_ms=14_980, picture='N', sound='?')
BEGIN = '[VideoLab:v1] BEGIN\n'
RESULT = '[VideoLab:v1] RESULT h264-aac-mp4 AVPro Complete 235 14980 N ?\n'


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kinds = report.scenarios()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root / 'user name.log'
        self.prefix = self.root / 'generated/session'

    def test_export_last_session_last_mark_only(self):
        prefix = '2026.12.22 17:05:21 Log        -  [UdonBehaviour] '
        self.log.write_bytes((
            BEGIN + RESULT.replace('AVPro', 'Unity') + prefix + BEGIN +
            'private user name https://private.invalid/video\n' +
            prefix + RESULT.replace('N ?', 'Y Y') + prefix + RESULT +
            RESULT.replace('h264-aac-mp4', 'manual') +
            RESULT.replace('h264-aac-mp4', 'https://private.invalid/video') +
            RESULT.replace('235', '2_35') + RESULT.replace('N ?', 'Y Y private data') +
            RESULT.replace('N ?', 'Y Y').rstrip()
        ).replace('\n', '\r\n').encode())
        subprocess.run([sys.executable, TOOLS / 'report.py', 'export', self.log,
                        '--platform', 'Linux', '--output', self.prefix], check=True)
        data = json.loads(self.prefix.with_suffix('.json').read_text())
        self.assertEqual(data, {'schema': 1, 'platform': 'Linux', 'results': [COMPLETE]})
        with self.prefix.with_suffix('.csv').open(newline='') as stream:
            self.assertEqual(list(csv.reader(stream)), [
                ['platform', 'id', 'engine', 'outcome', 'start_ms', 'position_ms', 'picture', 'sound'],
                ['Linux', 'h264-aac-mp4', 'AVPro', 'Complete', '235', '14980', 'N', '?'],
            ])

    def test_empty_latest_session_never_exports_previous_data(self):
        for content in (RESULT, BEGIN + RESULT + BEGIN, BEGIN + RESULT.rstrip(),
                        BEGIN + RESULT.replace('h264-aac-mp4', 'manual')):
            with self.subTest(content=content):
                self.log.write_text(content)
                with self.assertRaisesRegex(ValueError, 'no complete'):
                    report.export(self.log, 'Android', self.prefix, self.kinds)
                self.assertFalse(self.prefix.with_suffix('.json').exists())
                self.assertFalse(self.prefix.with_suffix('.csv').exists())

    def test_collision_does_not_replace_input_or_leave_partial_export(self):
        log = self.root / 'session.csv'
        log.write_text(BEGIN + RESULT)
        with self.assertRaises(FileExistsError):
            report.export(log, 'iOS', log.with_suffix(''), self.kinds)
        self.assertEqual(log.read_text(), BEGIN + RESULT)
        self.assertFalse(log.with_suffix('.json').exists())
        log.with_suffix('.json').symlink_to(log)
        with self.assertRaises(FileExistsError):
            report.export(log, 'iOS', log.with_suffix(''), self.kinds)
        self.assertEqual(log.read_text(), BEGIN + RESULT)

    def test_reject_invalid_public_reports(self):
        valid = dict(schema=1, platform='Windows', results=[COMPLETE])
        invalid = [None, [], {}, dict(valid, notes='private'), dict(valid, schema=True),
                   dict(valid, schema=1.0), dict(valid, schema=2), dict(valid, platform='PC'),
                   dict(valid, results=[]), dict(valid, results={}),
                   dict(valid, results=[COMPLETE, dict(COMPLETE, sound='Y')])]
        for changes in [dict(url='private'), dict(id='manual'), dict(id='unknown'), dict(id=[]),
                        dict(engine='AVPRO'), dict(outcome='Loaded'), dict(outcome={}),
                        dict(picture='-'), dict(sound='-'), dict(picture=True), dict(sound='Yes'),
                        dict(start_ms='235'), dict(start_ms=False), dict(start_ms=20_001),
                        dict(position_ms=1.5), dict(position_ms=2**31), dict(position_ms=-1),
                        dict(start_ms=-2, position_ms=0, outcome='Stopped'),
                        dict(start_ms=-1, position_ms=0, outcome='EarlyEnd'),
                        dict(outcome='StartTimeout', position_ms=0), dict(position_ms=13_999),
                        dict(id='youtube'), dict(outcome='Sampled'), dict(outcome='LiveStarted'),
                        dict(id='mixcloud', outcome='Sampled'), dict(id='mux', outcome='LiveStarted'),
                        dict(id='youtube', outcome='Sampled', position_ms=9999),
                        dict(id='twitch', outcome='LiveStarted', position_ms=0, engine='Unity'),
                        dict(id='twitch', outcome='Stalled', position_ms=0)]:
            invalid.append(dict(valid, results=[dict(COMPLETE, **changes)]))
        texts = [json.dumps(obj) for obj in invalid]
        texts.append(json.dumps(valid).replace('"schema":', '"schema": 1, "schema":'))
        texts.append(json.dumps(valid).replace('"id":', '"id": "manual", "id":'))
        for text in texts:
            with self.subTest(text=text):
                (self.root / 'bad.json').write_text(text)
                with self.assertRaisesRegex(ValueError, 'bad.json'):
                    report.stats(self.root, self.kinds)

    def test_stats_empty_directory_or_absent(self):
        for directory in (self.root, self.root / 'reports'):
            self.assertEqual(report.stats(directory, self.kinds), {'reports': 0, 'rows': []})

    def test_stats_keep_engines_platforms_and_observations_distinct(self):
        def save(name, platform, *results):
            (self.root / name).write_text(json.dumps(dict(schema=1, platform=platform, results=results)))

        error = dict(COMPLETE, outcome='AccessDenied', start_ms=-1, position_ms=0, picture='?')
        live = dict(COMPLETE, id='twitch', outcome='LiveStarted', position_ms=0, picture='?')
        audio = dict(COMPLETE, id='mixcloud', outcome='Sampled', picture='-', sound='Y')
        hls = dict(COMPLETE, id='mux', outcome='Sampled', engine='Unity', picture='Y', sound='N')
        save('one.json', 'Windows', COMPLETE, dict(error, engine='Unity'), live, audio, hls)
        save('two.json', 'Windows', dict(COMPLETE, picture='Y', sound='N'))
        save('three.json', 'Windows', error)
        save('four.json', 'Windows', dict(COMPLETE, outcome='Stopped', picture='Y', sound='Y'))
        save('five.json', 'Android', COMPLETE)
        stats = report.stats(self.root, self.kinds)
        self.assertEqual(stats['reports'], 5)
        counts = ('attempts', 'success', 'picture_yes', 'picture_known', 'sound_yes', 'sound_known')
        self.assertEqual({(row['platform'], row['engine'], row['id']): tuple(row[k] for k in counts)
                          for row in stats['rows']}, {
            ('Windows', 'AVPro', 'h264-aac-mp4'): (3, 2, 1, 2, 0, 1),
            ('Windows', 'Unity', 'h264-aac-mp4'): (1, 0, 0, 0, 0, 0),
            ('Android', 'AVPro', 'h264-aac-mp4'): (1, 1, 0, 1, 0, 0),
            ('Windows', 'AVPro', 'twitch'): (1, 1, 0, 0, 0, 0),
            ('Windows', 'AVPro', 'mixcloud'): (1, 1, 0, 0, 1, 1),
            ('Windows', 'Unity', 'mux'): (1, 1, 1, 1, 0, 1),
        })
