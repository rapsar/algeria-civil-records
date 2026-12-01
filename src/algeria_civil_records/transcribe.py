from .utils import register_folder
"""One MLX model per worker process; independent immutable, content-addressed runs."""
import argparse
import importlib.metadata
import os
import platform
import resource
import shutil
import time
from pathlib import Path
from .utils import settings, read_json, read_jsonl, write_jsonl, stable_id, write_json, atomic_text, digest

def prompt_input(spec):
    if 'system_prompt' not in spec:
        return spec['prompt']
    # CHURRO's upstream template uses a system instruction and an image-only user turn.
    content = [{'type': 'image'}]
    if spec.get('prompt'):
        content.append({'type': 'text', 'text': spec['prompt']})
    return [{'role': 'system', 'content': spec['system_prompt']},
            {'role': 'user', 'content': content}]

def model_parameters(spec):
    return {key: spec[key] for key in ('min_pixels', 'max_pixels') if key in spec}

def template_parameters(spec):
    return {'enable_thinking':spec['enable_thinking']} if 'enable_thinking' in spec else {}

def resolve_spec(spec, snapshot):
    resolved = dict(spec)
    if spec.get('system_prompt_file'):
        resolved['system_prompt'] = (Path(snapshot)/spec['system_prompt_file']).read_text(encoding='utf-8')
    return resolved

def download_space_check(cfg, spec):
    minimum = spec.get('download_min_free_gib')
    if not minimum:
        return
    hf_home = Path(os.environ.get('HF_HOME',str(Path(cfg['data'])/'models'/'huggingface')))
    cached = hf_home/'hub'/('models--'+spec['repo'].replace('/','--'))/'snapshots'/spec['revision']/'model.safetensors'
    if cached.exists():
        return  # The conversion stage separately checks remaining output space.
    available = shutil.disk_usage(cfg['data']).free/1024**3
    if available < minimum:
        raise RuntimeError(f'{spec["repo"]}: {available:.1f} GiB free; allow {minimum} GiB free for source weights, conversion and headroom before downloading.')

def inference_image(page, spec, data, key):
    width_limit = spec.get('max_image_width')
    if not width_limit:
        return page['path'], {}
    from PIL import Image
    with Image.open(page['path']) as source:
        source.load()
        if source.width <= width_limit:
            return page['path'], {'max_image_width':width_limit, 'inference_image_sha256':page['crop_sha256']}
        size = (width_limit, round(source.height*width_limit/source.width))
        path = Path(data)/'temporary'/'inference'/key/f'{page["crop_sha256"]}-{width_limit}.png'
        path.parent.mkdir(parents=True, exist_ok=True)
        source.resize(size, Image.Resampling.LANCZOS).save(path)
    return str(path), {'max_image_width':width_limit, 'inference_image_dimensions':list(size), 'inference_image_sha256':digest(path)}

def full_scans(folder):
    from PIL import Image
    scans = []
    for row in read_jsonl(Path(folder)/'acquired.jsonl'):
        from .image_quality import validate_scan
        validate_scan(row['path'],(row.get('declared_width'),row.get('declared_height')))
        if digest(row['path']) != row['sha256']:
            raise ValueError('Original scan checksum mismatch')
        with Image.open(row['path']) as image:
            width, height = image.size
            orientation = image.getexif().get(274, 1)
        scans.append(dict(row, page_id=stable_id(row['image_id'], row['sha256'], 'original-full-scan'),
                          side='full scan', crop_box=[0,0,width,height], crop_sha256=row['sha256'],
                          original_path=row['path'], coordinate_system='original image pixels',
                          exif_orientation=orientation))
    write_jsonl(Path(folder)/'full-scans.jsonl', scans)
    return scans

def ensure_text_artifact(result_path):
    """Recreate the text file if a run stopped after saving its JSON."""
    target=result_path.with_suffix('.txt')
    if not target.is_file():
        result=read_json(result_path)
        text='' if result.get('transcription_status')=='reviewed_nontext' else result['text']+'\n'
        atomic_text(target,text)


def save_reviewed_nontext(cfg,model_key,page,validation):
    """An explicit empty result, never a model-generated reading of blank film."""
    folder=register_folder(cfg)
    spec=cfg['models'][model_key]
    run_id=stable_id('reviewed_nontext',page['crop_sha256'],validation['review'])
    target=folder/'transcriptions'/model_key/f'{page["page_id"]}-reviewed-nontext-{run_id}.json'
    result={'run_id':run_id,'page_id':page['page_id'],'text':'','image_sha256':page['crop_sha256'],
            'source':page,'transcription_status':'reviewed_nontext','inference_performed':False,
            'model_id':None,'requested_model_id':spec['repo'],'requested_revision':spec['revision'],
            'revision':'not_run_reviewed_nontext','verification_status':'unverified',
            'input_image_validation':validation,'note':'Visually reviewed non-text film frame; no OCR inference performed.'}
    if not target.exists():
        write_json(target,result)
    ensure_text_artifact(target)
    print(f'{model_key} {page["page_id"]}: reviewed non-text frame; inference skipped',flush=True)
    return target


def worker(cfg, model_key, limit=None, page_ids=None, whole_scans=False, page_manifest=None, offline=False):
    # Keep weights inside the ignored project data directory, outside source control.
    os.environ.setdefault('HF_HOME', str(Path(cfg['data']) / 'models' / 'huggingface'))
    os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')
    if offline:os.environ['HF_HUB_OFFLINE']='1'
    spec = cfg['models'][model_key]
    folder = register_folder(cfg)
    if whole_scans and page_manifest:
        raise ValueError('--whole-scans and --page-manifest are mutually exclusive')
    pages = full_scans(folder) if whole_scans else read_jsonl(Path(page_manifest) if page_manifest else folder / 'pages.jsonl')
    if page_ids:
        pages = [p for p in pages if p['page_id'] in page_ids]
    if limit:
        pages = pages[:limit]
    if not pages:
        raise ValueError('No pages selected; check --page-id and --limit')
    from .image_quality import validate_scan
    validations={};failures=[];to_transcribe=[];outputs={}
    for page in pages:
        try:
            validation=validate_scan(page['path'],min_dimension=256,review_file=Path(cfg['data'])/'image-reviews.json')
            if validation['sha256']!=page['crop_sha256']:raise ValueError('Crop changed; preprocess again before inference')
        except Exception as exc:
            from .acquisition_health import log_failure
            log_failure(cfg['data'],page.get('source_url'),exc,{'page':page,'model':model_key},open_circuit=False)
            write_json(folder/'failures'/f'{model_key}-{page["page_id"]}.json',
                       {'page_id':page['page_id'],'error':str(exc),'source':page,'stage':'image_validation','attempted_epoch':time.time()})
            failures.append(page['page_id']);continue
        if validation.get('reviewed_nontext'):
            outputs[page['page_id']]=str(save_reviewed_nontext(cfg,model_key,page,validation))
        else:
            validations[page['page_id']]=validation;to_transcribe.append(page)
    pages=to_transcribe
    if not pages:
        if failures:raise RuntimeError(f'{len(failures)} page(s) failed validation; inputs retained')
        return outputs
    download_space_check(cfg, spec)
    try:
        import mlx.core as mx
        from mlx_vlm import load, generate
        from mlx_vlm.prompt_utils import apply_chat_template
        from mlx_vlm.utils import load_config
        from huggingface_hub import snapshot_download
    except (ImportError, RuntimeError) as exc:
        raise RuntimeError(f'Local MLX inference unavailable: {exc}. Run this command in a normal Apple Silicon terminal with Metal access.') from exc
    spec = cfg['models'][model_key]
    load_started = time.perf_counter()
    snapshot = Path(snapshot_download(spec['repo'], revision=spec['revision'],local_files_only=offline))
    spec = resolve_spec(spec, snapshot)
    resolved_revision = snapshot.name
    from .local_models import prepare_model
    local_path, conversion = prepare_model(snapshot, spec, cfg['data'], model_key)
    model, processor = load(str(local_path), trust_remote_code=False)
    model_config = load_config(str(local_path))
    load_seconds = time.perf_counter() - load_started
    versions = {p: importlib.metadata.version(p) for p in ('mlx', 'mlx-vlm', 'transformers', 'Pillow')}
    started = time.perf_counter()
    for index, page in enumerate(pages, 1):
        input_validation=validations[page['page_id']]
        if digest(page['path']) != page['crop_sha256']:
            raise ValueError('Crop changed; preprocess again before inference')
        provenance = dict(model_id=spec['repo'], revision=resolved_revision, requested_revision=spec['revision'],
                          prompt=spec['prompt'], max_tokens=spec['max_tokens'], temperature=0.0,
                          library_versions=versions, image_sha256=page['crop_sha256'])
        if 'system_prompt' in spec:
            provenance.update(system_prompt=spec['system_prompt'], output_format=spec.get('output_format', 'text'),
                              image_preprocessing=model_parameters(spec))
        input_path, input_metadata = inference_image(page, spec, cfg['data'], model_key)
        if conversion:
            provenance['conversion'] = conversion
        if spec.get('weight_precision'):
            provenance['weight_precision'] = spec['weight_precision']
        if template_parameters(spec):
            provenance['chat_template_kwargs'] = template_parameters(spec)
        provenance.update(input_metadata)
        run_id = stable_id(provenance)
        target = folder / 'transcriptions' / model_key / f'{page["page_id"]}-{run_id}.json'
        if target.exists():
            ensure_text_artifact(target)
            outputs[page['page_id']]=str(target)
            print(f'{model_key} {index}/{len(pages)} cached', flush=True)
            continue
        try:
            prompt = apply_chat_template(processor, model_config, prompt_input(spec), num_images=1, **template_parameters(spec))
            mx.reset_peak_memory()
            before = time.perf_counter()
            output = generate(model, processor, prompt, image=[input_path], max_tokens=spec['max_tokens'],
                              temperature=0.0, verbose=False, **model_parameters(spec))
            elapsed = time.perf_counter() - before
            text = output if isinstance(output, str) else output.text
            if not text.strip():
                raise ValueError('Empty model transcription')
            tokens = getattr(output, 'generation_tokens', None)
            result = dict(provenance, run_id=run_id, page_id=page['page_id'], text=text,
                          input_image_validation=input_validation,
                          elapsed_seconds=elapsed, load_seconds=load_seconds,
                          peak_mlx_bytes=mx.get_peak_memory(),
                          process_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          platform=platform.platform(), generation_tokens=tokens,
                          possibly_truncated=tokens is not None and tokens >= spec['max_tokens'],
                          verification_status='unverified', source=page)
            write_json(target, result)
            atomic_text(target.with_suffix('.txt'), text + '\n')
            outputs[page['page_id']]=str(target)
            speed = index / (time.perf_counter() - started)
            print(f'{model_key} {index}/{len(pages)} {elapsed:.1f}s peak={result["peak_mlx_bytes"]/1e9:.2f}GB ETA={(len(pages)-index)/speed:.0f}s', flush=True)
        except Exception as exc:
            failures.append(page['page_id'])
            from .acquisition_health import log_failure
            log_failure(cfg['data'],page.get('source_url'),exc,{'page':page,'model':model_key,'stage':'transcription'},open_circuit=False)
            write_json(folder / 'failures' / f'{model_key}-{page["page_id"]}.json',
                       {'page_id': page['page_id'], 'error': str(exc), 'source': page})
            print(f'{model_key} failed {page["page_id"]}: {exc}', flush=True)
    if failures:
        raise RuntimeError(f'{len(failures)} page(s) failed; originals and crops retained. Re-run to retry.')
    return outputs

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config')
    parser.add_argument('--model', required=True)
    parser.add_argument('--limit', type=int)
    parser.add_argument('--page-id', action='append')
    parser.add_argument('--whole-scans', action='store_true', help='Use original JPEG scans; preserve existing page crops and readings')
    parser.add_argument('--page-manifest', help='Use a separate experimental crop manifest; preserve default page inputs')
    parser.add_argument('--result-manifest',type=Path,help='Write the exact saved JSON path for each requested page')
    parser.add_argument('--offline',action='store_true',help='Use cached model files without HF Hub network requests')
    args = parser.parse_args()
    outputs=worker(settings(args.config), args.model, args.limit, args.page_id, args.whole_scans, args.page_manifest,args.offline)
    if args.result_manifest:
        write_json(args.result_manifest,outputs)
