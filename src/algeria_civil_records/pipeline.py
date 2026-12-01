"""Incremental processing adapted from the working full-register runner."""
import subprocess,sys,time,shutil
from pathlib import Path
from .individual_404 import Client,log_failure,check_network,http_status
from .acquisition_health import ServiceUnavailable
from .image_quality import repeated_images,ImageRejected
from .utils import ROOT,read_json,read_jsonl,write_json,write_jsonl,digest,stable_id,register_folder
API_HOST='search.rediffusion.anom.ligeo-archives.com'
CATALOGUE_PAGE_SIZE=20
BASE='https://recherche-bases-anom.culture.gouv.fr'


def valid_checkpoint(checkpoint,signature):
    if checkpoint.get('status')!='completed_unverified' or checkpoint.get('signature')!=signature:
        return False
    artifacts=checkpoint.get('artifacts',[])
    if not artifacts:return False
    return all(Path(a['path']).is_file() and digest(a['path'])==a['sha256'] for a in artifacts)

def apply_image_metadata(row, info):
    version3=info.get('type')=='ImageService3'
    row.update(source_url=row['service_url']+('/full/max/0/default.jpg' if version3 else '/full/full/0/default.jpg'),
               image_api_version=3 if version3 else 2,info_width=info.get('width'),info_height=info.get('height'),
               image_metadata_status='resolved')

def check_stream_inputs(cfg,folder,model,local_only=False):
    """Stop once when the service is held and no unfinished local scan can run."""
    if local_only:return
    try:check_network(cfg['data'])
    except ServiceUnavailable:
        images=read_jsonl(folder/'images.jsonl')
        signature=stable_id(model,cfg['models'][model],cfg['preprocess'])
        unfinished=0
        for row in images:
            checkpoint=folder/'checkpoints'/signature/f'{row["image_id"]}.json'
            if checkpoint.exists() and valid_checkpoint(read_json(checkpoint),signature):continue
            unfinished+=1
            target=Path(cfg['data'])/'temporary/images'/cfg['register']['register_id']/f'{row["image_id"]}.jpg'
            if target.is_file() and target.with_suffix(target.suffix+'.json').is_file():return
        if not unfinished:return
        health=read_json(Path(cfg['data'])/'acquisition-health.json')
        retry=health.get('retry_not_before_epoch')
        from datetime import datetime,timezone
        when=datetime.fromtimestamp(retry,timezone.utc).isoformat() if retry else 'see acquisition-health.json'
        raise ServiceUnavailable('ANOM downloads are on hold and no unfinished scans are available locally. '
                                 f'Next permitted attempt: {when}. No scan loop or model inference started. '
                                 'Catalogue discovery and saved outputs are preserved.') from None

def clean_images(cfg,acquired,pages):
    allowed=[(Path(cfg['data'])/'temporary'/kind/cfg['register']['register_id']).resolve() for kind in ['images','crops']]
    for path in [Path(acquired['path']),*[Path(p['path']) for p in pages]]:
        if not any(path.resolve().is_relative_to(root) for root in allowed):
            raise ValueError(f'Refusing cleanup outside this full run: {path}')
        path.unlink(missing_ok=True)

def stream(cfg,config_path,model,keep_images=False,local_only=False,discovery=None):
    """Always persist an offline health assessment, including interrupted/failed runs."""
    folder=register_folder(cfg)
    try:
        _stream(cfg,config_path,model,keep_images,local_only,discovery)
    except BaseException as exc:
        log_failure(cfg['data'],None,exc,{'register_id':cfg['register']['register_id'],'model':model},open_circuit=False)
        for path in (folder/'checkpoints').glob('*/*.json'):
            saved=read_json(path)
            if saved.get('status')=='in_progress':
                write_json(path,dict(saved,status='failed',error=str(exc),retry='manual resume; no automatic retries'))
        raise
    finally:
        from .audit_images import audit_all
        audit_all(cfg['data'],cfg.get('records'))
        health=read_json(folder/'register-health.json')
        progress=read_json(folder/'progress.json') if (folder/'progress.json').exists() else {}
        model_health=health.get('models',{}).get(model,{})
        write_json(folder/'progress.json',dict(progress,model=model,complete=model_health.get('complete',False),
                   status=model_health.get('status','incomplete'),acquisition_status=health['status'],
                   validated_scans=health['scan_status_counts'].get('validated',0),
                   expected_scans=health['expected_scans'],health_report=str(folder/'register-health.json')))
    if not model_health.get('complete',False):
        print('Pass finished with missing or unverified scans; saved outputs preserved. See '+str(folder/'register-health.json'),flush=True)

def _stream(cfg,config_path,model,keep_images=False,local_only=False,discovery=None):
    from .preprocess import preprocess
    from .compare import compare
    folder=register_folder(cfg)
    metadata=read_json(folder/'metadata.json')
    if discovery is None and not metadata.get('catalogue_manifest_discovery_complete'):
        raise ValueError('Complete metadata discovery is required')
    images=discovery.images if discovery is not None else read_jsonl(folder/'images.jsonl')
    if len(images)!=metadata['image_count']:raise ValueError('Image manifest is incomplete')
    check_stream_inputs(cfg,folder,model,local_only)
    signature=stable_id(model,cfg['models'][model],cfg['preprocess'])
    checkpoints=folder/'checkpoints'/signature
    known_pages={p['page_id']:p for p in read_jsonl(folder/'pages.jsonl')} if (folder/'pages.jsonl').exists() else {}
    known_acquired={r['image_id']:r for r in read_jsonl(folder/'acquired.jsonl')} if (folder/'acquired.jsonl').exists() else {}
    pilot_rows={}  # Historical scans are never copied or deleted implicitly.
    client=Client(cfg['request_delay_seconds'],data=cfg['data'],local_only=local_only)
    # Explicit quick-pass mode: honor keep_images after committing OCR checksums.
    write_json(folder/'progress.json',{'model':model,'signature':signature,'complete':False,'status':'running',
               'total_scans':len(images),'transient_images_retained':keep_images})
    done=0
    for index,row in enumerate(discovery if discovery is not None else images,1):
        checkpoint_path=checkpoints/f'{row["image_id"]}.json'
        checkpoint=read_json(checkpoint_path) if checkpoint_path.exists() else {}
        if valid_checkpoint(checkpoint,signature):
            done+=1
            print(f'Scan {index}: already transcribed; skipping',flush=True)
            continue
        if checkpoint.get('status')=='completed_unverified' and checkpoint.get('signature')==signature:
            quarantine=checkpoints/'invalidated'/row['image_id']/str(time.time_ns())
            for artifact in checkpoint.get('artifacts',[]):
                path=Path(artifact['path'])
                if not path.resolve().is_relative_to((folder/'transcriptions'/model).resolve()):
                    raise ValueError('Checkpoint artifact outside the selected model output folder')
                if path.exists():
                    quarantine.mkdir(parents=True,exist_ok=True);shutil.move(str(path),quarantine/path.name)
            print('Changed/incomplete saved output preserved under checkpoints/invalidated; retrying scan',flush=True)
        write_json(checkpoint_path,{'status':'in_progress','signature':signature,'source':row})
        print(f'Scan {index}: download → split → {model}',flush=True)
        target=Path(cfg['data'])/'temporary/images'/cfg['register']['register_id']/f'{row["image_id"]}.jpg'
        previous=pilot_rows.get(row['image_id'])
        if not target.exists() and previous and previous['source_url']==row['source_url'] and Path(previous['path']).exists() and digest(previous['path'])==previous['sha256']:
            # Copy only the current scan; never delete or modify the pilot original.
            source=Path(previous['path']);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
            shutil.copy2(source.with_suffix(source.suffix+'.json'),target.with_suffix(target.suffix+'.json'))
        try:
            if row.get('image_metadata_status') in ('failed','deferred'):
                # Resolve before requesting any JPEG; do not guess API versions
                # or bypass the shared service cooldown after an info.json error.
                info=client.json(row['service_url']+'/info.json',folder/'image-info'/f'{row["image_id"]}.json')
                apply_image_metadata(row,info)
                write_jsonl(folder/'images.jsonl',images)
                current_metadata=read_json(folder/'metadata.json')
                current_metadata['image_metadata_complete']=all(r.get('image_metadata_status','resolved')=='resolved' for r in images)
                write_json(folder/'metadata.json',current_metadata)
            receipt=client.image(row['source_url'],target,expected=(row.get('declared_width'),row.get('declared_height')))
            candidate=dict(row,**receipt,path=str(target))
            previous_rows=[r for iid,r in known_acquired.items() if iid!=row['image_id']]
            duplicates=repeated_images(previous_rows+[candidate])
            if duplicates:
                raise ImageRejected({'issues':['unexpected_repeated_image'],'duplicates':duplicates,'status':'rejected'})
        except Exception as exc:
            failure=log_failure(cfg['data'],row['source_url'] or row['service_url']+'/info.json',exc,{'register_id':cfg['register']['register_id'],'image_id':row['image_id']},open_circuit=isinstance(exc,ImageRejected))
            write_json(checkpoint_path,{'status':'acquisition_failed','signature':signature,'source':row,'failure':failure})
            print(f'Scan {index} unavailable: {exc}; moving to next scan',flush=True)
            continue
        acquired=dict(row,**receipt,path=str(target))
        known_acquired[row['image_id']]=acquired;write_jsonl(folder/'acquired.jsonl',list(known_acquired.values()))
        pages=preprocess(cfg,rows=[acquired],manifest_name='stream-current-pages.jsonl')
        for page in pages:known_pages[page['page_id']]=page
        write_jsonl(folder/'pages.jsonl',list(known_pages.values()))
        worker_started=time.time()
        try:
            subprocess.run([sys.executable,'-m','algeria_civil_records.transcribe','--config',str(config_path),
                            '--model',model,'--page-manifest',str(folder/'stream-current-pages.jsonl')]+(['--offline'] if local_only else []),check=True,cwd=ROOT)
        except subprocess.CalledProcessError as exc:
            validation_failures=[]
            for page in pages:
                path=folder/'failures'/f'{model}-{page["page_id"]}.json'
                if path.exists():
                    failure=read_json(path)
                    if failure.get('stage')=='image_validation' and failure.get('attempted_epoch',0)>=worker_started:
                        validation_failures.append(failure)
            if not validation_failures:raise
            write_json(checkpoint_path,{'status':'page_validation_failed','signature':signature,'source':row,
                       'pages':pages,'failures':validation_failures,'error':str(exc)})
            print('Rejected page retained for review; continuing to later scans',flush=True)
            continue
        artifacts=[];spec=cfg['models'][model]
        for page in pages:
            matches=[]
            for path in (folder/'transcriptions'/model).glob(f'{page["page_id"]}-*.json'):
                result=read_json(path)
                if (result['image_sha256']==page['crop_sha256'] and result.get('transcription_status')=='reviewed_nontext'
                    and result.get('requested_model_id')==spec['repo'] and result.get('input_image_validation',{}).get('reviewed_nontext')):
                    matches.append(path);continue
                if (result['image_sha256']==page['crop_sha256'] and result['model_id']==spec['repo']
                    and result['requested_revision']==spec['revision'] and result['max_tokens']==spec['max_tokens']
                    and result.get('system_prompt')==spec.get('system_prompt')
                    and result.get('conversion',{}).get('bits')==spec.get('quantize_bits')):
                    matches.append(path)
            if not matches:raise ValueError('Worker returned without a matching saved reading')
            path=max(matches,key=lambda p:p.stat().st_mtime)
            for artifact in [path,path.with_suffix('.txt')]:
                artifacts.append({'path':str(artifact),'sha256':digest(artifact)})
        # Commit text/provenance checksums before deleting any image. On interruption,
        # a finished first page remains cached and an unfinished scan retains images.
        checkpoint={'status':'completed_unverified','signature':signature,'source':row,'acquired':acquired,
                    'pages':pages,'artifacts':artifacts}
        write_json(checkpoint_path,checkpoint)
        if not valid_checkpoint(checkpoint,signature):raise ValueError('Checkpoint verification failed')
        if not keep_images:clean_images(cfg,acquired,pages)
        done+=1
        write_json(folder/'progress.json',{'model':model,'signature':signature,'completed_scans':done,
                   'total_scans':len(images),'complete':False,'verification_status':'unverified',
                   'transient_images_retained':keep_images})
        compare(cfg)
        print(f'Checkpoint saved ({done} scans transcribed); temporary images '+('retained' if keep_images else 'removed'),flush=True)
    if (folder/'pages.jsonl').exists():compare(cfg)
    write_json(folder/'progress.json',{'model':model,'signature':signature,'completed_scans':done,
               'total_scans':len(images),'complete':False,'verification_status':'unverified',
               'transient_images_retained':keep_images})
