"""Read-only import of established runs; keep OCR text exactly as generated.

Usage: python tools/import_legacy.py --source /path/to/algeria-archive
Use --review /path/to/algeria-archive-review to retain manual entry cautions.
The importer refuses to replace changed local files on subsequent invocations.
"""
import argparse,hashlib,json,sys,fcntl
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from algeria_civil_records.utils import ROOT,write_json,write_jsonl,stable_id,digest
import yaml


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--review',type=Path);a=p.parse_args()
 source=a.source.resolve();data=source/'data';aliases=json.loads((ROOT/'configs/model-aliases.json').read_text())
 models=yaml.safe_load((ROOT/'configs/models.yaml').read_text());manifest=[];snapshots=[]
 previous_manifest=ROOT/'migration/files.jsonl'
 previous_hashes={str(ROOT/row['destination']):row['imported_sha256'] for row in (json.loads(line) for line in previous_manifest.read_text().splitlines())} if previous_manifest.exists() else {}
 mappings=[]
 for reg in (data/'registers').iterdir():
  if not reg.is_dir():continue
  for old,new in aliases.items():mappings.append((str(reg/'transcriptions'/old),str(ROOT/'records'/reg.name/'transcriptions'/new)))
  mappings.append((str(reg),str(ROOT/'records'/reg.name)))
 mappings.extend([(str(data/'temporary'),str(ROOT/'workspace/temporary')),(str(data/'models'),str(ROOT/'workspace/models')),(str(data),str(ROOT/'workspace'))])
 mappings.sort(key=lambda x:len(x[0]),reverse=True)
 def convert(v,key=''):
  if isinstance(v,dict):
   result={(aliases.get(k,k) if key=='models' else k):convert(x,k) for k,x in v.items()}
   if result.get('raw_ocr_json') and Path(result['raw_ocr_json']).is_file():result['raw_ocr_sha256']=digest(result['raw_ocr_json'])
   return result
  if isinstance(v,list):return [convert(x,key) for x in v]
  if isinstance(v,str):
   if key in ['model','model_key','key'] and v in aliases:return aliases[v]
   if key=='text':return v
   for old,new in mappings:
    if v==old or v.startswith(old+'/'):return new+v[len(old):]
   for old,new in mappings:
    if old in v:v=v.replace(old,str(Path(new).relative_to(ROOT)))
   if key=='error':
    v=v.replace(str(source),'<legacy-project>').replace(str(source.parents[1]/'work/.venv'),'<legacy-mlx-environment>')
    if a.review:v=v.replace(str(a.review.resolve()),'<legacy-review>')
  return v
 def save_json(src,dst):
  if dst.is_file() and str(dst) in previous_hashes and digest(dst)!=previous_hashes[str(dst)]:
   raise ValueError('Imported file was edited locally; preserved without overwriting: '+str(dst))
  raw=src.read_bytes();value=json.loads(raw);value=convert(value)
  if src.name=='progress.json' and isinstance(value,dict) and value.get('signature'):
   recipe=ROOT/'configs/registers'/(src.parent.name.removesuffix('-full')+'.yaml')
   if recipe.exists() and value.get('model') in models:
    options=yaml.safe_load(recipe.read_text());value['legacy_signature']=value['signature']
    value['signature']=stable_id(value['model'],models[value['model']],options['preprocess'])
  if dst.exists():
   # A repeat import must not overwrite independently edited OCR.
   previous=json.loads(dst.read_text());text_before=previous.get('text') if isinstance(previous,dict) else None
   if isinstance(value,dict) and 'text' in value and text_before!=value['text']:raise ValueError('Local transcription changed: '+str(dst))
  write_json(dst,value)
  manifest.append({'source_relative_path':str(src.relative_to(source)) if src.is_relative_to(source) else 'review/'+str(src.relative_to(a.review)),
     'destination':str(dst.relative_to(ROOT)),'original_sha256':hashlib.sha256(raw).hexdigest(),'imported_sha256':digest(dst),
     'changes':'Repository-relative file paths and explicit model labels; OCR text unchanged'})
  if isinstance(value,dict) and 'text' in value:
   assert value['text']==json.loads(raw)['text']
  return value
 for reg in sorted((data/'registers').iterdir()):
  if not reg.is_dir():continue
  target=ROOT/'records'/reg.name;active=False
  if (reg/'.stream.lock').exists():
   with (reg/'.stream.lock').open('r') as lock:
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(lock,fcntl.LOCK_UN)
    except BlockingIOError:active=True
  for name in ['metadata.json','progress.json','discovery-progress.json','register-health.json','acquisition-audit.json','review-acts.json']:
   if (reg/name).exists():save_json(reg/name,target/name)
  for name in ['pages.jsonl','full-scans.jsonl','acquired.jsonl','images.jsonl','catalogue-entries.jsonl','catalogue-image-links.jsonl']:
   if (reg/name).exists():
    raw=(reg/name).read_bytes();rows=[convert(json.loads(x)) for x in raw.decode().splitlines() if x.strip()];write_jsonl(target/name,rows)
    manifest.append({'source_relative_path':str((reg/name).relative_to(source)),'destination':str((target/name).relative_to(ROOT)),'original_sha256':hashlib.sha256(raw).hexdigest(),'imported_sha256':digest(target/name)})
  for sub in ['manifests','failures']:
   for src in sorted((reg/sub).glob('*.json')):save_json(src,target/sub/src.name)
  counts={}
  for model in (reg/'transcriptions').glob('*'):
   if not model.is_dir():continue
   new=aliases.get(model.name,model.name);count=0
   for src in sorted(model.glob('*.json')):
    dst=target/'transcriptions'/new/src.name;value=save_json(src,dst);count+=1
    txt=src.with_suffix('.txt')
    if txt.exists():
     content=txt.read_bytes();dst.with_suffix('.txt').write_bytes(content)
     assert dst.with_suffix('.txt').read_bytes()==content
   counts[new]=count
  # Rebuild portable checkpoint artifact references without changing page IDs.
  config=ROOT/'configs/registers'/(reg.name.removesuffix('-full')+'.yaml')
  options=yaml.safe_load(config.read_text()) if config.exists() else None
  progress=json.loads((reg/'progress.json').read_text()) if (reg/'progress.json').exists() else {}
  for src in (reg/'checkpoints').glob('*/*.json'):
   old=json.loads(src.read_text());model=progress.get('model','churro8')
   if old.get('artifacts'):
    model=Path(old['artifacts'][0]['path']).parent.name
   new_model=aliases.get(model,model)
   signature=stable_id(new_model,models[new_model],options['preprocess']) if options and new_model in models else old.get('signature',src.parent.name)
   value=convert(old);value['signature']=signature;value['legacy_signature']=old.get('signature')
   for artifact in value.get('artifacts',[]):
    path=Path(artifact['path'])
    if not path.is_file():raise ValueError('Missing imported checkpoint artifact: '+str(path))
    artifact['sha256']=digest(path)
   write_json(target/'checkpoints'/signature/src.name,value)
  snapshots.append({'register_id':reg.name,'source_running_at_import':active,'page_result_files':counts,'verification_status':'unverified'})
  # Preserve existing entry drafts, including the manually annotated 8-bit copy.
  for modeldir in (reg/'entry-exports').glob('*'):
   if not modeldir.is_dir():continue
   new=aliases.get(modeldir.name,modeldir.name)
   chosen=modeldir
   if a.review:
    reviewed=a.review/'data/registers'/reg.name/'entry-exports'/modeldir.name
    if (reviewed/'entries.json').is_file():chosen=reviewed
   for name in ['entries.json','summary.json','segmentation-candidates.json']:
    if (chosen/name).exists():save_json(chosen/name,target/'entry-drafts'/new/name)
 write_jsonl(ROOT/'migration/files.jsonl',manifest)
 write_json(ROOT/'migration/snapshot.json',{'imported_utc':datetime.now(timezone.utc).isoformat(),'source_modified':False,'model_aliases':aliases,'registers':snapshots,
     'note':'Read-only snapshot. OCR text and accompanying TXT bytes are preserved; JSON path fields/model labels normalized. Active runs can have additional outputs after this snapshot.'})
 print(json.dumps(snapshots,indent=2))

if __name__=='__main__':main()
