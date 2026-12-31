import json
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'website/langmetry'


class Release(unittest.TestCase):
    def test_research_fields(self):
        from scripts.langmetry import projection, load
        from collections import defaultdict
        data = projection([])
        names = {x['id']:x for x in data['languages']}
        self.assertEqual(names['python'].get('year'), 1991)
        self.assertIsNone(names['c']['year'])  # The discovery slug c belongs to C--.
        self.assertEqual(names['c-minus-minus']['citation'],'https://pldb.io/concepts/c--.html')
        self.assertEqual(names['octave']['year'],1988)
        self.assertIsNone(names['labview']['citation'])
        self.assertIsNone(names['assembly']['citation'])
        with self.assertRaises(ValueError):
            projection([dict(id='other',name='py',source='https://example.org')])
        self.assertEqual(names['hy']['family'], 'Lisp')
        self.assertEqual(names['jscript']['lineage'], 'javascript')
        self.assertTrue((ROOT/'implementations/python'/names['python']['sourceFile']).is_file())
        raw = defaultdict(list)
        for x in load('raw_samples'):
            raw[x['metric'],x['language']].append(x['value'])
        for (metric, lang), samples in raw.items():
            self.assertEqual(data['samples'][metric][lang],sorted(samples))
            self.assertEqual(len(samples),data['rows'][metric][lang]['n'])

    def test_privacy_guard(self):
        from scripts import langmetry
        self.assertTrue(hasattr(langmetry, 'private_content'))
        self.assertFalse(langmetry.private_content(b'http://www.w3.org/2000/svg'))
        for value in (b'D:/local',b'C:\\Users\\person',b'/home/person',b'MAGPIE_LOCAL_KEY',b'work/v351/private'):
            self.assertTrue(langmetry.private_content(value))

    def test_projection(self):
        self.assertTrue((SITE / 'data.js').is_file())
        data = json.loads((SITE / 'data.js').read_text('utf8').removeprefix('window.LANGMETRY='))
        self.assertEqual(len(data['languages']), 147)
        self.assertEqual(sum(x['tests'] or 0 for x in data['languages']), 118223)
        self.assertEqual(data['catalog'], [])
        self.assertEqual(sum(map(len, data['rows'].values())), 1326)
        for line in (ROOT / 'datasets/v0.2-beta/jsonl/validation.jsonl').read_text('utf8').splitlines():
            x = json.loads(line)
            row = data['rows'][x['metric']][x['language']]
            self.assertEqual(row, {k: x[k] for k in ('status','median','minimum','maximum','n','sessions','p95','reasons','warnings')})
            self.assertEqual(data['metrics'][x['metric']], [x['user_group'], x['unit']])

    def test_discovery_boundary(self):
        self.assertTrue((ROOT / 'scripts/langmetry.py').exists())
        from scripts.langmetry import catalog
        items = [dict(id=f'id{i}', name=f'Fixture {i}', source='https://example.org/spec') for i in range(2100)]
        self.assertEqual(len(catalog(items, {'python'})), 2100)
        for bad in ([items[0]] * 2, [dict(items[0], id='python')], [dict(items[0], status='Stable')],
                    [dict(items[0], source='javascript:void(0)')], [dict(items[0], name='<script>')]):
            with self.assertRaises(ValueError):
                catalog(bad, {'python'})

    def test_archive(self):
        path = ROOT / 'work/v351/langmetry-beta.zip'
        self.assertTrue(path.is_file())
        with ZipFile(path) as z:
            self.assertEqual(sorted(z.namelist()), sorted('index.html app.js style.css logo.svg banner.svg coverage.svg data.js instrument.js plots.js observatory.css space.woff2 plex.woff2 Space-OFL.txt Plex-OFL.txt'.split()))
            for name in z.namelist():
                self.assertEqual(z.read(name), (SITE / name).read_bytes())
