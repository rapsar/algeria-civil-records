import copy
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from scan_fixture import scan_image
from PIL import Image
from algeria_civil_records.benchmark import metrics
from algeria_civil_records.compare import quality_flags
from algeria_civil_records.discover import manifest_images
from algeria_civil_records.download import Client, AccessBlocked
from algeria_civil_records.extract import extract
from algeria_civil_records.preprocess import preprocess
from algeria_civil_records.search import build_database, query_database
from algeria_civil_records.utils import digest, settings, write_json, write_jsonl, read_jsonl

def response(body=b'', status=200, headers=None):
    value = requests.Response()
    value.status_code = status
    value.headers.update(headers or {})
    value._content = body
    value.raw = io.BytesIO(body)
    value._content_consumed = True
    return value

class FakeSession:
    def __init__(self, values):
        self.values = iter(values)
        self.headers = {}
        self.calls = []
    def get(self, url, **kwargs):
        self.calls.append((url,kwargs))
        return next(self.values)

class DownloaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'scan.jpg'
        buf = io.BytesIO()
        scan_image((1200,1200)).save(buf,format='JPEG')
        self.body = buf.getvalue()
        self.url = 'https://recherche-bases-anom.culture.gouv.fr/iiif/example/full/max/0/default.jpg'

    def client(self, values):
        session = FakeSession(values)
        client = Client(session=session)
        client.check_robots = lambda url: None
        return client

    @patch('algeria_civil_records.download.time.sleep')
    def test_download_cache_and_tampering(self, _):
        client = self.client([response(self.body, headers={'Content-Length':str(len(self.body))})])
        first = client.image(self.url,self.path)
        self.assertEqual(first['width'],1200)
        self.assertTrue(client.image(self.url,self.path)['cached'])
        self.assertEqual(len(client.session.calls),1)
        self.path.write_bytes(b'corrupt')
        with self.assertRaises(ValueError):
            client.image(self.url,self.path)

    @patch('algeria_civil_records.download.time.sleep')
    def test_resumed_bytes_and_ignored_range(self, _):
        for range_supported in (True,False):
            with self.subTest(range_supported=range_supported):
                self.path.unlink(missing_ok=True)
                self.path.with_suffix('.jpg.json').unlink(missing_ok=True)
                self.path.with_suffix('.jpg.part').write_bytes(self.body[:100])
                write_json(self.path.with_suffix('.jpg.validator.json'),{'source_url':self.url,'validator':'"test"'})
                headers = {'Content-Range':f'bytes 100-{len(self.body)-1}/{len(self.body)}'} if range_supported else {}
                client = self.client([response(self.body[100:] if range_supported else self.body,206 if range_supported else 200,headers)])
                result = client.image(self.url,self.path)
                self.assertEqual(result['resumed'],range_supported)
                self.assertEqual(self.path.read_bytes(),self.body)
                self.assertEqual(client.session.calls[0][1]['headers']['If-Range'],'"test"')

    @patch('algeria_civil_records.download.time.sleep')
    def test_restrictions_redirects_and_invalid_images(self, _):
        for code in (401,403,429,302):
            with self.assertRaises(AccessBlocked):
                self.client([response(status=code)]).image(self.url,self.path)
        for url in ('http://recherche-bases-anom.culture.gouv.fr/a','https://www.geneanet.org/a'):
            with self.assertRaises(AccessBlocked):
                self.client([]).image(url,self.path)
        with self.assertRaises(Exception):
            self.client([response(b'<html>login</html>')]).image(self.url,self.path)
        self.assertFalse(self.path.exists())

    @patch('algeria_civil_records.download.time.sleep')
    def test_bad_range_does_not_append(self, _):
        self.path.with_suffix('.jpg.part').write_bytes(self.body[:100])
        write_json(self.path.with_suffix('.jpg.validator.json'),{'source_url':self.url,'validator':'"test"'})
        with self.assertRaises(ValueError):
            self.client([response(self.body[100:],206,{'Content-Range':f'bytes 99-{len(self.body)-1}/{len(self.body)}'})]).image(self.url,self.path)
        self.assertEqual(self.path.with_suffix('.jpg.part').read_bytes(),self.body[:100])

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = settings()
        self.cfg['data'] = self.tmp.name
        self.cfg['records'] = str(Path(self.tmp.name)/'registers')
        self.folder = Path(self.tmp.name)/'registers'/self.cfg['register']['register_id']
        self.folder.mkdir(parents=True)

    def prepare(self):
        image = Path(self.tmp.name)/'original.jpg'
        scan_image((2400,1600)).save(image)
        row = {'image_id':'original','path':str(image),'sha256':digest(image),
               'manifest_url':'https://example.org/manifest','source_url':'https://example.org/image','canvas_id':'canvas1'}
        write_jsonl(self.folder/'acquired.jsonl',[row])
        return preprocess(self.cfg)

    def review(self):
        pages = self.prepare()
        fragments=[]
        texts = ['Le père Élie Ben Soussan, âgé de trente ans.', 'Le témoin Élie Ben Soussan demeure à Tlemcen.']
        for page,text in zip(pages,texts):
            path = self.folder/'transcriptions'/'qwen'/f'{page["page_id"]}-test.json'
            result = dict(page_id=page['page_id'],image_sha256=page['crop_sha256'],text=text,
                          model_id='test-only',revision='fixture',prompt='',max_tokens=100,temperature=0,run_id='fixture')
            write_json(path,result)
            fragments.append({'page_id':page['page_id'],'transcription_file':str(path),'start':0,'end':len(text)})
        path = self.folder/'review-acts.json'
        write_json(path,{'acts':[{'local_id':'act-1','complete':True,'fragments':fragments,
                                 'people':[{'original_name':'Élie Ben Soussan','role':'father','supporting_text':texts[0]},
                                           {'original_name':'Élie Ben Soussan','role':'witness','supporting_text':texts[1],
                                            'birthplace':'Tlemcen','residence':'Oran','occupation':'tailleur'}],
                                 'event_date':{'value':'1837-01-01','basis':'estimated','supporting_text':texts[0]}}]})
        return path

    def test_page_geometry_and_resume(self):
        first = self.prepare()
        second = preprocess(self.cfg)
        self.assertEqual(first,second)
        self.assertEqual(first[0]['crop_box'],[0,0,1280,1600])
        self.assertEqual(first[1]['crop_box'],[1120,0,2400,1600])
        self.assertTrue(Path(first[0]['original_path']).exists())

    def test_cross_page_extraction_idempotent_search_and_occurrences(self):
        path = self.review()
        acts,people = extract(self.cfg,path)
        self.assertEqual(len(acts[0]['source_images']),2)
        self.assertNotEqual(people[0]['occurrence_id'],people[1]['occurrence_id'])
        for _ in range(2):
            self.assertEqual(build_database(self.cfg),(1,2))
        database = Path(self.tmp.name)/'archives.sqlite'
        self.assertEqual(len(query_database(database,'elie ben soussan')),2)
        self.assertEqual(len(query_database(database,'Bensoussan')),2)
        self.assertEqual(len(query_database(database,'Sous',role='father')),1)
        self.assertEqual(len(query_database(database,'Soussan',fuzzy=True)),2)
        self.assertEqual(len(query_database(database,birthplace='Tlemcen',occupation='tailleur')),1)
        self.assertEqual(len(query_database(database,date_from='1838-01-01')),0)
        self.assertEqual(len(query_database(database,'Tlemcen',fts=True)),2)
        self.assertTrue(query_database(database,'elie')[0]['source_reference'])
        with sqlite3.connect(database) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM people').fetchone()[0],2)

    def test_missing_evidence_and_incomplete_acts_rejected(self):
        path = self.review()
        content = json.loads(path.read_text())
        content['acts'][0]['people'][0]['supporting_text']='Invented person'
        write_json(path,content)
        with self.assertRaises(ValueError):
            extract(self.cfg,path)
        self.assertFalse((self.folder/'acts.jsonl').exists())

    def test_metrics_require_gold(self):
        self.assertIsNone(metrics('anything',{})['character_error_rate'])
        self.assertAlmostEqual(metrics('abX',{'text':'abc'})['character_error_rate'],1/3)

    def test_repetitive_and_token_limited_readings_are_flagged(self):
        self.assertEqual(quality_flags({'text':'Un acte bref lisible.'}), [])
        flags = quality_flags({'text':'la femme parle de la femme ' * 100, 'possibly_truncated':True})
        self.assertEqual(len(flags),2)

if __name__ == '__main__':
    unittest.main()
