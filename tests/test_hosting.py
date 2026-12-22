import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import hosting


class CatalogTest(unittest.TestCase):
    def test_domain_boundaries(self):
        for url in ('http://www.youtube.com/watch', 'https://notyoutube.com/a',
                    'https://youtube.com.example.org/', 'https://user@youtube.com/',
                    'https://youtube.com/#section', 'https://youtube.com/?token=secret', ''):
            with self.subTest(url=url), self.assertRaises(ValueError):
                hosting.check_url(url, ['*.youtube.com'], 'youtube')
        hosting.check_url('https://www.youtube.com/watch?v=YE7VzlLtp-4', ['*.youtube.com'], 'youtube')

    def test_catalog(self):
        hosts = {h['id']: h for h in hosting.load_hosts()}
        self.assertEqual({'vkvideo', 'rutube'}, {k for k, v in hosts.items() if v['group'] == 'regional'})
        for domain in ('vkvideo.ru', 'vk.com'):
            hosting.check_url(f'https://{domain}/video-123_456', hosts['vkvideo']['domains'].split(', '), 'vkvideo')
        self.assertEqual(hosts['mux']['kind'], 'hls')
        self.assertEqual(hosts['vrcdn']['kind'], 'live')
        trusted = {h['name']: h['domains'] for h in hosts.values() if h['group'] == 'trusted'}
        self.assertEqual(trusted['Twitch.TV'], '*.twitch.tv, *.ttvnw.net, *.twitchcdn.net')
        self.assertEqual(trusted['VRCDN'], '*.vrcdn.live, *.vrcdn.video, *.vrcdn.cloud')

    def test_experimental_ids_must_reference_unique_hosts(self):
        data = json.loads(hosting.CATALOG.read_text(encoding='utf-8'))
        for ids in ('drive', [None], ['unknown'], ['manual'], ['h264-aac-mp4'], ['drive', 'drive']):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                hosting.validate(dict(data, experimental=ids))

    def test_bad_rows(self):
        for field, value in [('kind', 'stream'), ('group', 'personal'), ('id', 'manual'),
                             ('id', 'h264-aac-mp4'), ('id', 'youtube'), ('id', 'test 1'), ('url', None)]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                data = json.loads(hosting.CATALOG.read_text(encoding='utf-8'))
                data['hosts'][0][field] = value
                hosting.validate(data)
