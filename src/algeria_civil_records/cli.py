"""One portable command for all register configurations."""
import argparse
import fcntl
import json
import subprocess
import sys
from pathlib import Path
from .utils import ROOT, settings, read_json, read_jsonl, register_folder, safe_id

def selected_models(cfg, requested=None):
    models=requested or cfg.get('default_models',list(cfg['models']))
    if not models or any(model not in cfg['models'] for model in models):raise ValueError('Select a configured model')
    return models


def config_path(name):
    name = safe_id(name.removesuffix('-full'))
    path = ROOT/'configs/registers'/f'{name}.yaml'
    if not path.is_file():raise ValueError(f'No configuration for {name}; add configs/registers/{name}.yaml')
    return path


def status(cfg):
    folder=register_folder(cfg)
    metadata=read_json(folder/'metadata.json') if (folder/'metadata.json').exists() else {}
    progress=read_json(folder/'discovery-progress.json') if (folder/'discovery-progress.json').exists() else {}
    images=read_jsonl(folder/'images.jsonl') if (folder/'images.jsonl').exists() else []
    models={p.name:len(list(p.glob('*.json'))) for p in (folder/'transcriptions').glob('*') if p.is_dir()}
    summary={'register':cfg['register']['register_id'],'discovery_finished':bool(progress.get('complete') and metadata.get('catalogue_manifest_discovery_complete')),
             'known_scans':len(images),'saved_page_results':models,'verification_status':'unverified'}
    if (folder/'register-health.json').exists():
        health=read_json(folder/'register-health.json');summary['last_audit_status']=health.get('status');summary['scan_status_counts']=health.get('scan_status_counts',{})
    print(json.dumps(summary,ensure_ascii=False,indent=2))


def main(argv=None):
    parser=argparse.ArgumentParser(description='Transcribe available scans as they are found; save and resume progress.')
    parser.add_argument('command',choices=['transcribe','status','audit','review','export'])
    parser.add_argument('--register',help='Example: oran-1847-deaths')
    parser.add_argument('--config',type=Path)
    parser.add_argument('--commune')
    parser.add_argument('--year',type=int)
    parser.add_argument('--type',choices=['birth','death','marriage'])
    parser.add_argument('--model',default='churro-8bit')
    parser.add_argument('--keep-images',action='store_true')
    parser.add_argument('--local-only',action='store_true')
    args=parser.parse_args(argv)
    try:
        if args.config:path=args.config.resolve()
        else:
            name=args.register
            if not name and args.commune and args.year and args.type:
                name=f'{args.commune.lower()}-{args.year}-'+{'birth':'births','death':'deaths','marriage':'marriages'}[args.type]
            if not name:parser.error('Provide --register, --config, or --commune with --year and --type')
            path=config_path(name)
        cfg=settings(path)
        if args.model not in cfg['models']:parser.error('Unknown model; use an explicit name such as churro-8bit')
        folder=register_folder(cfg)
        if args.command=='status':status(cfg);return
        if args.command=='audit':
            from .audit_images import audit_register
            result=audit_register(folder);print(json.dumps({k:v for k,v in result.items() if k not in ['scans','checkpoint_issues']},indent=2));return
        if args.command=='export':
            from .export_entries import export
            export(cfg,args.model);return
        if args.command=='review':
            from .compare import compare
            compare(cfg);return
        from . import pipeline
        from .discover import manifest_images
        from .incremental import IncrementalDiscovery
        from .acquisition_health import ServiceUnavailable
        pipeline.manifest_images=manifest_images
        folder.mkdir(parents=True,exist_ok=True)
        with (folder/'.stream.lock').open('a') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:parser.error('Another process is already transcribing this register')
            subprocess.run([sys.executable,'-c','import mlx.core as mx; print("Metal:",mx.default_device())'],check=True)
            discovery=None if args.local_only else IncrementalDiscovery(cfg,pipeline)
            try:pipeline.stream(cfg,path,args.model,args.keep_images or cfg.get('retain_images',False),args.local_only,discovery)
            except ServiceUnavailable as exc:print(str(exc),file=sys.stderr);return 2
    except (ValueError,FileNotFoundError) as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        print('\nInterrupted. Saved transcriptions and checkpoints are preserved; repeat the command to resume.',file=sys.stderr)
        return 130
    return 0


if __name__=='__main__':
    raise SystemExit(main())
