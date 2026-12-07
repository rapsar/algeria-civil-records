"""Small, shared helpers; all generated files live under data/."""
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(os.environ.get('ALGERIA_CIVIL_RECORDS_HOME', Path(__file__).resolve().parents[2])).resolve()

def register_folder(cfg):
    return Path(cfg.get('records', Path(cfg['data'])/'registers')) / safe_id(cfg['register']['register_id'])

def portable(value, expand=False):
    """Store repository paths relatively; resolve them when reading metadata."""
    if isinstance(value, dict):return {k:(v if k in ('text','prompt','system_prompt') else portable(v,expand)) for k,v in value.items()}
    if isinstance(value, list):return [portable(v,expand) for v in value]
    if isinstance(value, str):
        if expand and value.startswith(('records/','workspace/','exports/')):return str(ROOT/value)
        if not expand and value.startswith(str(ROOT)+'/'):return value[len(str(ROOT))+1:]
    return value

def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def stable_id(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]

def atomic_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def write_json(path, obj):
    atomic_text(path, json.dumps(portable(obj), ensure_ascii=False, indent=2) + '\n')

def read_json(path):
    return portable(json.loads(Path(path).read_text(encoding='utf-8')),True)

def write_jsonl(path, rows):
    atomic_text(path, ''.join(json.dumps(portable(row), ensure_ascii=False) + '\n' for row in rows))

def read_jsonl(path):
    return [portable(json.loads(line),True) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]

def normalize(text):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c)).split())

def safe_id(value):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', value):
        raise ValueError('Identifiers may contain letters, numbers, underscores and hyphens only')
    return value

def settings(path=None):
    import yaml
    path = Path(path or ROOT / 'configs/registers/oran-1837-deaths.yaml').resolve()
    cfg = yaml.safe_load(path.read_text(encoding='utf-8'))
    cfg.setdefault('data',str(ROOT/'workspace'))
    cfg['data'] = str((path.parent / cfg['data']).resolve())
    if 'records' not in cfg and path.is_relative_to(ROOT/'configs'):cfg['records']=str(ROOT/'records')
    elif 'records' in cfg:cfg['records']=str((path.parent/cfg['records']).resolve())
    if 'models' not in cfg:
        cfg['models']=yaml.safe_load((ROOT/'configs/models.yaml').read_text())
    for spec in cfg['models'].values():
        if isinstance(spec.get('prompt'),str):
            spec['prompt']=spec['prompt'].replace('{year}',str(cfg['register']['register_year'])).replace('{municipality}',cfg['register']['municipality']).replace('{record_type}',cfg['register']['record_type'])
    Path(cfg['data']).mkdir(parents=True,exist_ok=True)
    return cfg
