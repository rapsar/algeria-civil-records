import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from algeria_civil_records import utils


class PortabilityTests(unittest.TestCase):
    def test_relative_metadata_survives_moving_checkout(self):
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            original=Path(a);moved=Path(b);record=original/'records/example/page.json'
            with patch.object(utils,'ROOT',original):
                utils.write_json(record,{'path':str(original/'workspace/scan.jpg'),'source_url':'https://example.invalid/scan','text':'OCR unchanged'})
                self.assertEqual(json.loads(record.read_text())['path'],'workspace/scan.jpg')
            destination=moved/'records/example/page.json';destination.parent.mkdir(parents=True);destination.write_bytes(record.read_bytes())
            with patch.object(utils,'ROOT',moved):
                result=utils.read_json(destination)
                self.assertEqual(result['path'],str(moved/'workspace/scan.jpg'))
                self.assertEqual(result['text'],'OCR unchanged')
                self.assertEqual(result['source_url'],'https://example.invalid/scan')
