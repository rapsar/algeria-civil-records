import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
import requests
from scan_fixture import scan_image
from algeria_civil_records.download import Client
from algeria_civil_records.image_quality import inspect_image,ImageRejected,repeated_images,validate_scan
from algeria_civil_records.acquisition_health import ServiceUnavailable,log_failure
from algeria_civil_records.audit_images import audit_register
from algeria_civil_records.utils import write_json,write_jsonl,read_json,digest


def response(body,status=200):
    r=requests.Response();r.status_code=status;r._content=body;r._content_consumed=True;r.raw=io.BytesIO(body)
    r.headers['Content-Length']=str(len(body));return r


class Session:
    def __init__(self,values):self.values=iter(values);self.calls=[];self.headers={}
    def get(self,url,**kw):self.calls.append(url);return next(self.values)


class ScanHealthTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.url='https://recherche-bases-anom.culture.gouv.fr/iiif/example/full/max/0/default.jpg'

    def client(self,session,**kwargs):
        c=Client(session=session,data=self.root,**kwargs);c.check_robots=lambda url:None
        return c

    def error_card(self,size):
        im=Image.new('RGB',size,'white');ImageDraw.Draw(im).text((0,0),"can't create : /pool2/anom-rediffusion",fill='black')
        out=io.BytesIO();im.save(out,format='JPEG');return out.getvalue()

    @patch('algeria_civil_records.download.time.sleep')
    def test_http_200_valid_jpeg_error_card_is_preserved_and_never_promoted(self,_):
        session=Session([response(self.error_card((256,256)))])
        target=self.root/'scan.jpg';c=self.client(session)
        with self.assertRaises(ImageRejected):c.image(self.url,target)
        self.assertFalse(target.exists());self.assertTrue(list(self.root.glob('*.rejected-*')))
        health=read_json(self.root/'acquisition-health.json')
        self.assertIn('suspiciously_small_dimensions',health['image_validation']['issues'])
        with self.assertRaises(ServiceUnavailable):c.image(self.url,self.root/'second.jpg')
        self.assertEqual(len(session.calls),1)
        self.assertEqual(read_json(self.root/'acquisition-health.json')['retry_not_before_epoch'],health['retry_not_before_epoch'])

    def test_full_resolution_error_card_and_metadata_mismatch(self):
        p=self.root/'card.jpg';p.write_bytes(self.error_card((2000,1400)))
        self.assertIn('sparse_or_error_card_layout',inspect_image(p,use_ocr=False)['issues'])
        scan_image((1400,1100)).save(p)
        self.assertIn('unexpected_dimensions',inspect_image(p,(4300,3168),use_ocr=False)['issues'])

    def test_text_detection_when_optional_ocr_is_available(self):
        p=self.root/'scan.jpg';scan_image((1400,1100)).save(p)
        with patch('algeria_civil_records.image_quality.quick_ocr',return_value={'status':'checked','text':"can't create /pool2/file"}):
            self.assertIn('server_error_text',inspect_image(p)['issues'])

    def test_same_decoded_pixels_under_distinct_services_are_flagged(self):
        a=self.root/'a.png';b=self.root/'b.png';im=scan_image((1400,1100))
        im.save(a,compress_level=0);im.save(b,compress_level=9)
        self.assertNotEqual(digest(a),digest(b))
        rows=[{'image_id':str(i),'source_url':self.url+str(i),'image_validation':inspect_image(p,use_ocr=False)} for i,p in enumerate([a,b])]
        self.assertEqual(repeated_images(rows)[0]['reason'],'repeated_pixel_sha256')

    @patch('algeria_civil_records.download.time.sleep')
    def test_info_404_opens_circuit_with_one_attempt(self,_):
        session=Session([response(b'not found',404)]);c=self.client(session)
        with self.assertRaises(requests.HTTPError):c.json(self.url+'/info.json',self.root/'info.json')
        with self.assertRaises(ServiceUnavailable):c.json(self.url+'/info.json',self.root/'info.json')
        self.assertEqual(len(session.calls),1)
        self.assertFalse((self.root/'info.json').exists())
        self.assertEqual(read_json(self.root/'acquisition-health.json')['http_status'],404)

    def test_cached_valid_scan_usable_during_hold_without_network(self):
        p=self.root/'scan.jpg';scan_image((1400,1100)).save(p)
        write_json(p.with_suffix('.jpg.json'),{'sha256':digest(p),'source_url':self.url,'width':1400,'height':1100})
        log_failure(self.root,self.url,RuntimeError('outage'))
        session=Session([]);result=self.client(session,local_only=True).image(self.url,p)
        self.assertTrue(result['cached']);self.assertEqual(session.calls,[])

    def test_missing_bytes_do_not_become_valid_from_legacy_receipt(self):
        folder=self.root/'registers/example';source={'image_id':'a','source_url':self.url,'declared_width':1400,'declared_height':1100}
        write_jsonl(folder/'images.jsonl',[source]);write_json(folder/'metadata.json',{'image_count':1})
        write_jsonl(folder/'acquired.jsonl',[dict(source,path=str(self.root/'gone.jpg'),width=1400,height=1100,sha256='legacy')])
        report=audit_register(folder)
        self.assertEqual(report['status'],'incomplete');self.assertEqual(report['scan_status_counts'],{'unverifiable':1})
        self.assertEqual(report['expected_pages'],2)

    def test_error_transcription_marks_register_failed_without_modifying_outputs(self):
        folder=self.root/'registers/example';p=self.root/'scan.jpg';scan_image((1400,1100)).save(p)
        source={'image_id':'a','source_url':self.url,'declared_width':1400,'declared_height':1100}
        write_jsonl(folder/'images.jsonl',[source]);write_json(folder/'metadata.json',{'image_count':1})
        write_jsonl(folder/'acquired.jsonl',[dict(source,path=str(p),width=1400,height=1100,sha256=digest(p))])
        target=folder/'transcriptions/model/page.json'
        write_json(target,{'page_id':'p','source':source,'text':"can't create : /pool2/anom-rediffusion"})
        before=target.read_bytes();report=audit_register(folder)
        self.assertEqual(report['status'],'failed_acquisition');self.assertFalse(report['models']['model']['complete'])
        self.assertEqual(target.read_bytes(),before);self.assertTrue(p.exists())
