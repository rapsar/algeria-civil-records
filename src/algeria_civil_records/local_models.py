"""Prepare reproducible local MLX quantizations without modifying HF snapshots."""
import copy
import errno
import os
import shutil
import tempfile
from pathlib import Path
from .utils import ROOT,read_json, write_json, stable_id

def check_conversion_space(snapshot, destination, bits=4):
    source_bytes = sum(path.stat().st_size for path in Path(snapshot).glob('*.safetensors'))
    # Conservative allowance: mixed-precision vision weights can remain unquantized.
    required = int(source_bytes * max(0.5, bits / 16 + 0.15)) + 2 * 1024**3
    available = shutil.disk_usage(destination).free
    if available < required:
        raise OSError(errno.ENOSPC,
                      f'Not enough free disk space for conversion: {available/1024**3:.1f} GiB available; '
                      f'allow at least {required/1024**3:.1f} GiB free. '
                      'Cached source weights are intact. Free disk space, then rerun.')

def compatible_config(original):
    config = copy.deepcopy(original)
    if config.get('model_type') == 'qwen2_5_vl' and config.get('text_config'):
        text = config.pop('text_config')
        config.update({k:v for k,v in text.items() if k not in ('model_type','architectures','_name_or_path')})
        if 'rope_parameters' in config:
            rope = config.pop('rope_parameters')
            config['rope_theta'] = rope.get('rope_theta', 1000000.0)
            config['rope_scaling'] = {k:v for k,v in rope.items() if k != 'rope_theta'}
            config['rope_scaling'].setdefault('type', rope.get('rope_type','default'))
        config['model_type'] = 'qwen2_5_vl'
    if config.get('model_type') == 'qwen2_5_vl':
        vision = config.get('vision_config', {})
        if vision.get('model_type') == 'qwen2_5_vl_vision':
            vision['model_type'] = 'qwen2_5_vl'
    return config

def prepare_model(snapshot, spec, data, key):
    bits = spec.get('quantize_bits')
    if not bits:
        return snapshot, {}
    from mlx_vlm.convert import convert
    import importlib.metadata
    original_config = read_json(snapshot/'config.json')
    adapter_version = 2 if original_config.get('vision_config', {}).get('model_type') == 'qwen2_5_vl_vision' else 1
    conversion = {'source_model':spec['repo'], 'source_revision':snapshot.name,
                  'bits':bits, 'group_size':64, 'mode':'affine', 'adapter_version':adapter_version,
                  'mlx_vlm_version':importlib.metadata.version('mlx-vlm')}
    if spec.get('conversion_dtype'):
        conversion['conversion_dtype'] = spec['conversion_dtype']
    cache=Path(os.environ.get('ALGERIA_CIVIL_RECORDS_MODEL_CACHE',Path(data)/'models'/'local-mlx'))
    base = cache/key
    target = base/stable_id(conversion)
    receipt = target/'conversion.json'
    if not receipt.exists():
        aliases=read_json(ROOT/'configs/model-aliases.json')
        for old,new in aliases.items():
            legacy=cache/old/stable_id(conversion)
            if new==key and (legacy/'conversion.json').exists() and read_json(legacy/'conversion.json')==conversion:
                return legacy,conversion
    if receipt.exists():
        if read_json(receipt) != conversion:
            raise ValueError('Local conversion metadata mismatch')
        return target, conversion
    base.mkdir(parents=True, exist_ok=True)
    check_conversion_space(snapshot, base, bits)
    print(f'Preparing {key} {bits}-bit MLX weights (one-time conversion)', flush=True)
    with tempfile.TemporaryDirectory(dir=base, prefix='preparing-') as temporary:
        source = Path(temporary)/'source'
        source.mkdir()
        for item in snapshot.iterdir():
            if item.is_file() and item.name != 'config.json':
                (source/item.name).symlink_to(item.resolve())
        write_json(source/'config.json', compatible_config(original_config))
        # Teklia packages image preprocessing inside processor_config.json.
        if not (source/'preprocessor_config.json').exists() and (source/'processor_config.json').exists():
            processor = read_json(source/'processor_config.json')
            if 'image_processor' in processor:
                image = dict(processor['image_processor'], processor_class=processor['processor_class'])
                write_json(source/'preprocessor_config.json', image)
        output = Path(temporary)/'converted'
        convert(hf_path=str(source), mlx_path=str(output), quantize=True,
                q_group_size=64, q_bits=bits, trust_remote_code=False,
                **({'dtype':spec['conversion_dtype']} if spec.get('conversion_dtype') else {}))
        write_json(output/'conversion.json', conversion)
        output.rename(target)
    return target, conversion
