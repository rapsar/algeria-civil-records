import contextlib,copy,io,json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import requests
from algeria_civil_records import pipeline as runner
from algeria_civil_records.discover import manifest_images
from algeria_civil_records.incremental import IncrementalDiscovery
from algeria_civil_records.individual_404 import Client,MissingImage,check_network,log_failure,_missing_urls
from algeria_civil_records.image_quality import ImageRejected
from algeria_civil_records.utils import settings,write_json,write_jsonl,read_json,digest,stable_id


class IncrementalTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.cfg=settings();self.cfg['data']=str(Path(self.temp.name)/'workspace');self.cfg['records']=str(Path(self.temp.name)/'records')
  self.folder=Path(self.cfg['records'])/self.cfg['register']['register_id'];self.events=[];self.pages=[];runner.manifest_images=manifest_images
  self.base='https://recherche-bases-anom.culture.gouv.fr'
  write_jsonl(self.folder/'catalogue-entries.jsonl',[{'ark':str(i),'manifest_url':self.base+'/entry/'+str(i)} for i in range(1,5)])
 def client_class(self):
  owner=self
  class Fake:
   def __init__(self,*a,**kw):pass
   def json(self,url,cache):
    if url.endswith('/info.json'):
     if '/B/' in url:raise MissingImage(url)
     return {'type':'ImageService3','width':4000,'height':3000}
    name=url.rsplit('/',1)[-1];owner.events.append('link '+name);scan={'1':'A','2':'B','3':'A','4':'C'}[name]
    return {'@id':url,'metadata':[{'label':k,'value':v} for k,v in [('Commune','ORAN'),('Territoire','ALGERIE'),('Date du registre','1837'),("Type d'acte",'Décès')]],'sequences':[{'canvases':[{'@id':name,'width':4000,'height':3000,'images':[{'resource':{'service':{'@id':owner.base+'/iiif/'+scan}}}]}]}]}
   def image(self,url,target,**kw):
    owner.events.append('download');target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(url.encode());return {'sha256':digest(target)}
  return Fake
 def prepare(self,cfg,rows,manifest_name):
  row=rows[0];pages=[]
  for side in ['left','right']:
   pid=row['image_id']+side;path=Path(cfg['data'])/'temporary/crops'/cfg['register']['register_id']/(pid+'.png');path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(pid.encode())
   pages.append(dict(row,page_id=pid,crop_sha256=digest(path),path=str(path)))
  self.pages=pages;return pages
 def worker(self,cmd,**kw):
  self.events.append('OCR')
  self.assertEqual(cmd[1:3],['-m','algeria_civil_records.transcribe'])
  model=cmd[cmd.index('--model')+1]
  spec=self.cfg['models'][model]
  outputs={}
  for page in self.pages:
   target=self.folder/'transcriptions'/model/(page['page_id']+'-fixture.json')
   system_prompt='Prompt loaded from the model snapshot' if spec.get('system_prompt_file') else spec['system_prompt']
   write_json(target,{'page_id':page['page_id'],'image_sha256':page['crop_sha256'],'model_id':spec['repo'],
                      'requested_revision':spec['revision'],'max_tokens':spec['max_tokens'],
                      'system_prompt':system_prompt,'conversion':{'bits':spec['quantize_bits']}})
   target.with_suffix('.txt').write_text('OCR fixture')
   outputs[page['page_id']]=str(target)
  write_json(Path(cmd[cmd.index('--result-manifest')+1]),outputs)
 def run_stream(self,worker=None,model='churro-8bit'):
  with patch.object(runner,'Client',self.client_class()),patch.object(runner,'repeated_images',return_value=[]),patch('algeria_civil_records.preprocess.preprocess',self.prepare),patch('algeria_civil_records.compare.compare'),patch.object(runner.subprocess,'run',side_effect=worker or self.worker),contextlib.redirect_stdout(io.StringIO()):
   discovery=IncrementalDiscovery(self.cfg,runner)
   runner._stream(self.cfg,Path('fixture.yaml'),model,discovery=discovery)
   return discovery
 def test_transcribes_before_next_link_skips_missing_and_duplicates_then_resumes(self):
  found=self.run_stream()
  self.assertLess(self.events.index('OCR'),self.events.index('link 2'))
  self.assertEqual(self.events.count('OCR'),2);self.assertEqual(len(found.images),3)
  self.assertTrue(read_json(self.folder/'metadata.json')['catalogue_manifest_discovery_complete'])
  cps=[read_json(p) for p in (self.folder/'checkpoints').glob('*/*.json')]
  self.assertEqual(sum(c['status']=='completed_unverified' for c in cps),2)
  self.assertEqual(sum(c['status']=='acquisition_failed' for c in cps),1)
  self.assertFalse(list(Path(self.cfg['data']).rglob('*.png')));self.assertFalse(list(Path(self.cfg['data']).rglob('*.jpg')))
  self.assertEqual(len(list((self.folder/'transcriptions/churro-8bit').glob('*.json'))),4)
  self.events.clear();self.run_stream(worker=lambda *a,**k:self.fail('Retranscribed checkpointed scan'))
  self.assertNotIn('OCR',self.events)
 def test_worker_interruption_retains_current_inputs(self):
  import subprocess
  with self.assertRaises(subprocess.CalledProcessError):self.run_stream(worker=lambda *a,**k:(_ for _ in ()).throw(subprocess.CalledProcessError(1,['fixture'])))
  self.assertEqual(len(list(Path(self.cfg['data']).rglob('*.jpg'))),1)
  self.assertEqual(len(list(Path(self.cfg['data']).rglob('*.png'))),2)

 def test_checkpoints_worker_results_with_prompt_loaded_from_model_file(self):
  self.run_stream(model='ocria-4bit')
  checkpoints=[read_json(p) for p in (self.folder/'checkpoints').glob('*/*.json')]
  completed=[item for item in checkpoints if item['status']=='completed_unverified']
  self.assertEqual(len(completed),2)
  for item in completed:
   self.assertTrue(runner.valid_checkpoint(item,item['signature']))
   results=[read_json(a['path']) for a in item['artifacts'] if a['path'].endswith('.json')]
   self.assertEqual(len(results),2)
   self.assertTrue(all(r['system_prompt']=='Prompt loaded from the model snapshot' for r in results))


class MissingResourceTests(unittest.TestCase):
 def test_missing_resource_does_not_block_next_url_but_error_image_and_rate_limit_do(self):
  _missing_urls.clear()
  class Session:
   def __init__(self):self.headers={};self.calls=[]
   def get(self,url,**kw):
    self.calls.append(url);r=requests.Response();r.url=url;r.status_code=404 if 'missing' in url else 200;r._content=b'{}';r._content_consumed=True;return r
  with tempfile.TemporaryDirectory() as td,patch('algeria_civil_records.download.time.sleep'):
   health=Path(td)/'acquisition-health.json';legacy={'http_status':404,'retry_not_before_epoch':time.time()+86400};write_json(health,legacy)
   session=Session();client=Client(data=td,session=session);bad='https://recherche-bases-anom.culture.gouv.fr/iiif/missing/info.json';good=bad.replace('missing','available')
   for _ in range(2):
    with self.assertRaises(MissingImage):client.request(bad)
   self.assertEqual(client.request(good).status_code,200);self.assertEqual(session.calls,[bad,good]);self.assertEqual(read_json(health),legacy)
   with self.assertRaises(RuntimeError):check_network(td,local_only=True)
   log_failure(td,good,ImageRejected({'issues':['server_error_image'],'status':'rejected'}))
   with self.assertRaises(RuntimeError):check_network(td)
   write_json(health,{'http_status':429,'retry_not_before_epoch':time.time()+86400})
   with self.assertRaises(RuntimeError):check_network(td)
  _missing_urls.clear()
