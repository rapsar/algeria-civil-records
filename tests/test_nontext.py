import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from algeria_civil_records.image_quality import validate_scan,ImageRejected
from algeria_civil_records.transcribe import ensure_text_artifact, worker
from algeria_civil_records.utils import digest,write_json,write_jsonl,read_json


class NontextReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.image=self.root/'blank.png'
        Image.new('RGB',(1400,1100),'black').save(self.image)
        self.review=self.root/'image-reviews.json'
        write_json(self.review,{'reviews':[{'sha256':digest(self.image),'disposition':'reviewed_nontext','note':'Fixture visual review'}]})

    def test_exact_review_waives_only_sparse_layout(self):
        with self.assertRaises(ImageRejected):validate_scan(self.image,use_ocr=False)
        report=validate_scan(self.image,use_ocr=False,review_file=self.review)
        self.assertTrue(report['reviewed_nontext'])
        self.assertIn('sparse_or_error_card_layout',report['warnings'])
        with self.assertRaises(ImageRejected):validate_scan(self.image,expected=(2000,2000),use_ocr=False,review_file=self.review)

    def test_changed_bytes_are_not_covered_by_review(self):
        Image.new('RGB',(1400,1100),'white').save(self.image)
        with self.assertRaises(ImageRejected):validate_scan(self.image,use_ocr=False,review_file=self.review)

    def test_review_cannot_waive_recognized_server_error(self):
        with patch('algeria_civil_records.image_quality.quick_ocr',return_value={'status':'checked','text':"can't create /pool2"}):
            with self.assertRaises(ImageRejected):validate_scan(self.image,review_file=self.review)

    def test_blank_only_worker_records_skip_without_loading_model(self):
        page={'path':str(self.image),'page_id':'blank-page','image_id':'blank-scan','crop_sha256':digest(self.image)}
        manifest=self.root/'pages.jsonl';write_jsonl(manifest,[page])
        cfg={'data':str(self.root),'register':{'register_id':'register'},'models':{'churro8':{'repo':'example/churro','revision':'abc'}}}
        with patch.dict('os.environ'),patch('algeria_civil_records.transcribe.download_space_check') as space_check:
            worker(cfg,'churro8',page_manifest=manifest,offline=True)
            space_check.assert_not_called()
        outputs=list((self.root/'registers/register/transcriptions/churro8').glob('*.json'))
        self.assertEqual(len(outputs),1)
        result=read_json(outputs[0]);self.assertEqual(result['text'],'')
        self.assertFalse(result['inference_performed']);self.assertIsNone(result['model_id'])
        self.assertEqual(result['transcription_status'],'reviewed_nontext')

    def test_blank_worker_recovers_after_interrupted_text_write(self):
        page={'path':str(self.image),'page_id':'blank-page','image_id':'blank-scan','crop_sha256':digest(self.image)}
        manifest=self.root/'pages.jsonl';write_jsonl(manifest,[page])
        cfg={'data':str(self.root),'register':{'register_id':'register'},
             'models':{'churro-8bit':{'repo':'example/churro','revision':'abc'}}}
        with patch.dict('os.environ'):
            with patch('algeria_civil_records.transcribe.atomic_text',side_effect=OSError('interrupted write')):
                with self.assertRaises(OSError):
                    worker(cfg,'churro-8bit',page_manifest=manifest,offline=True)
            outputs=worker(cfg,'churro-8bit',page_manifest=manifest,offline=True)
        self.assertEqual(Path(outputs['blank-page']).with_suffix('.txt').read_bytes(),b'')

    def test_text_artifact_reuses_saved_reading(self):
        result=self.root/'reading.json'
        write_json(result,{'text':'Lecture sauvegardée  '})
        ensure_text_artifact(result)
        self.assertEqual(result.with_suffix('.txt').read_text(),'Lecture sauvegardée  \n')
