"""Offline audit of scan evidence and transcription coverage. Never downloads or deletes."""
import argparse
import time
from collections import Counter,defaultdict
from pathlib import Path
from .image_quality import inspect_image,repeated_images,text_error,VALIDATION_VERSION
from .utils import ROOT,read_json,read_jsonl,write_json,digest


def rows(path):return read_jsonl(path) if path.exists() else []


def expected_dimensions(row):
    w,h=row.get('declared_width'),row.get('declared_height')
    return (w,h) if w and h else None


def audit_register(folder, donors=None):
    folder=Path(folder);expected=rows(folder/'images.jsonl');acquired=rows(folder/'acquired.jsonl')
    pages=rows(folder/'pages.jsonl');by_id={r['image_id']:r for r in acquired}
    evidence=[];donors=donors or {};page_ids={p['page_id'] for p in pages}
    for source in expected:
        receipt=by_id.get(source['image_id']);issues=[];validation=None;path=None
        if receipt:
            candidates=[Path(receipt['path'])]+donors.get(receipt.get('sha256'),[])
            path=next((p for p in candidates if p.is_file()),None)
            if path:
                validation=inspect_image(path,expected_dimensions(source),review_file=folder.parents[1]/'image-reviews.json')
                if validation.get('sha256')!=receipt.get('sha256'):issues.append('receipt_checksum_mismatch')
                issues+=validation['issues']
            else:
                old=receipt.get('image_validation',{})
                if old.get('validation_version')==VALIDATION_VERSION and old.get('status')=='passed_heuristics' and old.get('sha256')==receipt.get('sha256'):
                    validation=old
                else:issues.append('source_bytes_unavailable_for_content_revalidation')
            if min(receipt.get('width',0),receipt.get('height',0))<1000:issues.append('suspiciously_small_recorded_dimensions')
            dimensions=expected_dimensions(source)
            if dimensions and any(abs(receipt.get(k,0)/v-1)>.05 for k,v in zip(('width','height'),dimensions)):
                issues.append('recorded_dimensions_disagree_with_manifest')
        else:issues.append('missing_acquisition_receipt')
        hard=[i for i in issues if i not in ('source_bytes_unavailable_for_content_revalidation','missing_acquisition_receipt')]
        status='rejected' if hard else ('validated' if validation and not issues else 'unverifiable' if receipt else 'missing')
        evidence.append(dict(source,image_validation=validation or {},status=status,issues=issues,
                             sha256=receipt.get('sha256') if receipt else None,
                             validated_local_path=str(path) if path else None))
    duplicate_rows=repeated_images(evidence)
    for duplicate in duplicate_rows:
        for r in evidence:
            if r['image_id'] in (duplicate['image_id'],duplicate['other_image_id']):
                r['status']='rejected';r['issues'].append('unexpected_repeated_image')
    status_by_id={r['image_id']:r['status'] for r in evidence}
    expected_page_count=sum(2 if (s.get('declared_width') or by_id.get(s['image_id'],{}).get('width',0))>
                            (s.get('declared_height') or by_id.get(s['image_id'],{}).get('height',0)) else 1 for s in expected)
    page_coverage=Counter(p['image_id'] for p in pages)
    expected_coverage={s['image_id']:2 if (s.get('declared_width') or by_id.get(s['image_id'],{}).get('width',0))>
                       (s.get('declared_height') or by_id.get(s['image_id'],{}).get('height',0)) else 1 for s in expected}
    prepared_complete=bool(expected) and page_coverage==Counter(expected_coverage) and len(page_ids)==expected_page_count
    models={}
    for model in sorted((folder/'transcriptions').glob('*')):
        if not model.is_dir():continue
        found=set();suspect=[];files=0;nontext=set();latest={}
        for path in sorted(model.glob('*.json')):
            try:result=read_json(path)
            except (ValueError,OSError) as exc:
                suspect.append({'path':str(path),'reason':'unreadable_result','error':str(exc)});continue
            files+=1;pid=result.get('page_id');source=result.get('source',{});iid=source.get('image_id')
            latest[pid]=max(latest.get(pid,0),path.stat().st_mtime)
            if result.get('transcription_status')=='reviewed_nontext':nontext.add(pid)
            if pid in page_ids and result.get('image_sha256')==next((p.get('crop_sha256') for p in pages if p['page_id']==pid),None):found.add(pid)
            if text_error(result.get('text','')):
                suspect.append({'path':str(path),'reason':'server_error_text_in_transcription','image_id':iid})
                if iid in status_by_id:
                    status_by_id[iid]='rejected'
                    for r in evidence:
                        if r['image_id']==iid:r['status']='rejected';r['issues'].append('server_error_text_in_transcription')
            if status_by_id.get(iid)=='rejected':suspect.append({'path':str(path),'reason':'rejected_source_image','image_id':iid})
        validation_failures=[]
        for path in (folder/'failures').glob(model.name+'-*.json'):
            failure=read_json(path)
            if failure.get('stage')=='image_validation' and latest.get(failure.get('page_id'),0)<failure.get('attempted_epoch',path.stat().st_mtime):
                validation_failures.append({'path':str(path),'page_id':failure.get('page_id'),'error':failure.get('error')})
        models[model.name]={'saved_result_files':files,'expected_pages':len(page_ids),
                            'reviewed_nontext_pages':len(nontext & found),'input_validation_failures':validation_failures,
                            'successfully_saved_expected_pages':len(found),'missing_expected_pages':sorted(page_ids-found),
                            'suspect_outputs':suspect}
    counts=Counter(r['status'] for r in evidence)
    metadata=read_json(folder/'metadata.json') if (folder/'metadata.json').exists() else {}
    discovery_complete=len(expected)==metadata.get('image_count') and bool(expected)
    if metadata.get('scope')=='all canvases from all matching catalogue entries':
        discovery_complete &= bool(metadata.get('catalogue_manifest_discovery_complete'))
    discovery_progress=read_json(folder/'discovery-progress.json') if (folder/'discovery-progress.json').exists() else {}
    if discovery_progress and not discovery_progress.get('complete'):discovery_complete=False
    checkpoint_issues=[]
    for path in (folder/'checkpoints').glob('*/*.json'):
        checkpoint=read_json(path)
        artifacts=checkpoint.get('artifacts',[])
        reasons=[]
        if checkpoint.get('status')!='completed_unverified':reasons.append('unfinished_checkpoint')
        if artifacts and any(not Path(a['path']).is_file() or digest(a['path'])!=a['sha256'] for a in artifacts):
            reasons.append('checkpoint_artifact_missing_or_changed')
        if reasons:checkpoint_issues.append({'path':str(path),'status':checkpoint.get('status'),'issues':reasons,
                                             'source_url':checkpoint.get('source',{}).get('source_url')})
        if 'checkpoint_artifact_missing_or_changed' in reasons:
            for a in artifacts:
                model=models.get(Path(a['path']).parent.name)
                if model:model['suspect_outputs'].append({'path':a['path'],'reason':'checkpoint_artifact_missing_or_changed'})
    for model in models.values():
        model['complete']=bool(discovery_complete and prepared_complete and model['successfully_saved_expected_pages']==expected_page_count
                               and counts['validated']==len(expected) and not model['suspect_outputs'] and not model['input_validation_failures'])
        model['status']='complete_unverified_transcription' if model['complete'] else 'incomplete'
    report={'audited_epoch':time.time(),'register_id':folder.name,'network_requests':0,
            'expected_scans':len(expected),'recorded_downloads':len({r['image_id'] for r in acquired}&{r['image_id'] for r in expected}),
            'expected_pages':expected_page_count,'prepared_page_count_matches':prepared_complete,
            'recorded_prepared_pages':len(page_ids),'discovery_count_matches':discovery_complete,
            'scan_status_counts':dict(counts),'duplicate_images':duplicate_rows,'scans':evidence,'models':models,
            'checkpoint_issues':checkpoint_issues,
            'status':'failed_acquisition' if counts['rejected'] else 'incomplete' if counts['validated']!=len(expected) or not discovery_complete or not prepared_complete or not models or any(not m['complete'] for m in models.values()) else 'complete_unverified_transcription',
            'limitations':['Content checks are conservative heuristics, not archival authentication.',
                          'Legacy streamed-away images cannot be certified from hashes/dimensions alone.',
                          'Page expectations assume the configured two-page split for landscape scans; physical register completeness is not independently established.']}
    write_json(folder/'acquisition-audit.json',report)
    write_json(folder/'register-health.json',{k:v for k,v in report.items() if k!='scans'})
    return report


def audit_all(data, records=None):
    data=Path(data);donors=defaultdict(list);records=Path(records) if records else data/'registers'
    records.mkdir(parents=True,exist_ok=True)
    for p in records.glob('*/acquired.jsonl'):
        for row in rows(p):
            path=Path(row['path'])
            if path.is_file():donors[row.get('sha256')].append(path)
    reports=[audit_register(p,donors) for p in sorted(records.iterdir()) if p.is_dir() and (p/'images.jsonl').exists()]
    summary=[{k:r[k] for k in ('register_id','status','expected_scans','recorded_downloads','expected_pages','recorded_prepared_pages','scan_status_counts','models')} for r in reports]
    write_json(data/'audits'/f'acquisition-{time.time_ns()}.json',summary)
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=ROOT/'data');args=parser.parse_args()
    for r in audit_all(args.data):
        print(r['register_id'],r['status'],r['scan_status_counts'])
        for model,m in r['models'].items():print(' ',model,str(m['successfully_saved_expected_pages'])+'/'+str(m['expected_pages']),m['status'],'suspect outputs:',len(m['suspect_outputs']))
