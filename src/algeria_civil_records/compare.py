from .utils import register_folder
"""Prepare a plain-text review packet without collapsing model readings."""
import difflib
import re
from collections import Counter
from pathlib import Path
from .utils import read_json, read_jsonl, write_json, atomic_text
from .image_quality import text_error

def quality_flags(result):
    flags = []
    if result.get('transcription_status')=='missing':
        return ['MISSING TRANSCRIPTION: page boundary preserved; no text inferred']
    if result.get('transcription_status')=='reviewed_nontext':
        flags.append('REVIEWED NON-TEXT FRAME: transcription intentionally skipped')
    if text_error(result.get('text','')):
        flags.append('POSSIBLE SERVER ERROR IMAGE: inspect source; do not extract facts from this reading')
    if result.get('possibly_truncated'):
        flags.append('TOKEN LIMIT REACHED: completeness is unknown; inspect for repetition')
    words = re.findall(r'\w+', result['text'].casefold())
    grams = [tuple(words[i:i+8]) for i in range(max(0, len(words)-7))]
    if len(grams) >= 40 and len(set(grams))/len(grams) < .5:
        flags.append('HIGH REPETITION: likely degenerate generation; do not extract facts from this reading')
    return flags

def compare(cfg):
    folder = register_folder(cfg)
    pages = read_jsonl(folder / 'pages.jsonl')
    if (folder / 'full-scans.jsonl').exists():
        pages += read_jsonl(folder / 'full-scans.jsonl')
    packet = ['algeria-civil-records — unverified page readings',
              'Review names, dates, roles and completeness against each original image.',
              'Agreement is not evidence of correctness. No acts are inferred from page boundaries.']
    if (folder/'register-health.json').exists():
        health=read_json(folder/'register-health.json')
        packet.extend(['Acquisition audit status: '+health['status'],
                       'Scan validation counts: '+str(health.get('scan_status_counts',{})),
                       'Full audit: '+str(folder/'acquisition-audit.json')])
    review_pages = []
    for page in pages:
        readings = []
        packet.extend(['', f'PAGE {page["page_id"]} ({page["side"]})', f'Original: {page["original_path"]}',
                       f'Crop: {page["path"]}', f'Source: {page["manifest_url"]}', f'Coordinates: {page["crop_box"]}'])
        for key in cfg['models']:
            for path in sorted((folder / 'transcriptions' / key).glob(f'{page["page_id"]}-*.json')):
                result = read_json(path)
                if result['image_sha256'] != page['crop_sha256']:
                    continue
                flags = quality_flags(result)
                readings.append({'model': key, 'path': str(path), 'text': result['text'], 'run_id': result['run_id'], 'quality_flags': flags})
                packet.extend(['', f'MODEL {key} RUN {result["run_id"]}', *flags, result['text']])
        for a, b in zip(readings, readings[1:]):
            packet.extend(['', 'DIFFERENCES (character alignment; not an accuracy score)',
                           f'Approximate similarity (frequent-character heuristic enabled): {difflib.SequenceMatcher(None,a["text"],b["text"],autojunk=True).ratio():.3f}',
                           '\n'.join(difflib.unified_diff(a['text'].splitlines(), b['text'].splitlines(),
                                      fromfile=a['model'], tofile=b['model'], lineterm=''))])
        if not readings:
            packet.append('BLOCKED: no model reading available yet.')
        review_pages.append({'page_id': page['page_id'], 'readings': readings, 'source': page})
    write_json(folder / 'review-pages.json', review_pages)
    atomic_text(folder / 'review.txt', '\n'.join(packet) + '\n')
    template = folder / 'review-acts.json'
    if not template.exists():
        write_json(template, {'instructions': 'Define complete acts using ordered fragments. Cross-page acts use multiple fragments. See examples/review-acts.json. Human verification remains explicit.', 'acts': []})
    print(f'Review packet: {folder / "review.txt"}', flush=True)
