from .utils import register_folder
"""Shared, baseline-rectified Kraken line pilot for French recognizers."""
import argparse
import html
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
from .utils import settings, read_json, read_jsonl, write_jsonl, digest, stable_id, atomic_text


def folder(cfg):
    return register_folder(cfg)


def prepare(cfg):
    from kraken.containers import BaselineLine, Segmentation
    from kraken.lib.segmentation import extract_polygons
    root=folder(cfg); out=root/'line-pilot'; out.mkdir(parents=True,exist_ok=True)
    pages=read_jsonl(root/'layout/kraken-spread-split/pages.jsonl')
    # Whole first handwritten page, plus the final interpreter line on the last page.
    selections=[(pages[1],pages[1]['framing']['line_indices']),(pages[-1],[60])]
    rows=[]; tiles=[]
    for page,indices in selections:
        detection_path=root/'layout/full-scans/kraken'/f'{page["framing"]["parent_page_id"]}.json'
        record=read_json(detection_path)
        if digest(page['original_path'])!=record['source_sha256']:
            raise ValueError('Source changed since detection')
        with Image.open(page['original_path']) as source:
            # Kraken masks outside polygons with black. Invert before and after
            # rectification to produce white outside-polygons for these recognizers.
            inverted=ImageOps.invert(source.convert('RGB'))
            for index in indices:
                d=record['detections'][index-1]
                if d['label']!='line': raise ValueError('Selection is not a line')
                lid=stable_id(record['source_sha256'],digest(detection_path),index,'kraken-rectify-white-pad4-v1')
                line=BaselineLine(id=lid,baseline=[tuple(p) for p in d['baseline']],boundary=[tuple(p) for p in d['polygon']])
                bounds=Segmentation(type='baselines',imagename=page['original_path'],text_direction='horizontal-lr',script_detection=False,lines=[line])
                patch,_=next(extract_polygons(inverted,bounds))
                patch=ImageOps.expand(ImageOps.invert(patch),border=4,fill='white')
                target=out/'lines'/f'{lid}.png';target.parent.mkdir(exist_ok=True);patch.save(target)
                row={'line_id':lid,'number':len(rows)+1,'detector_index':index,'path':str(target),
                     'sha256':digest(target),'dimensions':list(patch.size),'polygon':d['polygon'],'baseline':d['baseline'],
                     'source_path':page['original_path'],'source_sha256':record['source_sha256'],
                     'detection_sha256':digest(detection_path),'baseline_page_id':page['framing']['baseline_page_id'],
                     'scan':page['service_url'].split('_')[-1],'side':page['side'],
                     'extraction':'kraken.extract_polygons; invert before/after; white border 4px',
                     'verification_status':'unverified'}
                rows.append(row)
                patch.thumbnail((1000,130)); tile=Image.new('RGB',(1020,165),'white');tile.paste(patch,(10,25))
                ImageDraw.Draw(tile).text((10,5),f'{row["number"]:02} | {row["scan"]} {row["side"]} | detector {index}',fill='black');tiles.append(tile)
    write_jsonl(out/'lines.jsonl',rows)
    for start in range(0,len(tiles),10):
        sheet=Image.new('RGB',(1020,165*len(tiles[start:start+10])),'#ddd')
        for i,tile in enumerate(tiles[start:start+10]): sheet.paste(tile,(0,i*165))
        sheet.save(out/f'lines-{start+1:02}-{min(start+10,len(tiles)):02}.jpg',quality=92)
    print(f'Prepared {len(rows)} shared lines: {out/"lines.jsonl"}',flush=True)


def report(cfg):
    out=folder(cfg)/'line-pilot';rows=read_jsonl(out/'lines.jsonl');parts=[];text=[]
    totals={}
    for model in ['trocr','pylaia']:
        results=read_jsonl(out/f'{model}.jsonl') if (out/f'{model}.jsonl').exists() else []
        totals[model]={r['line_id']:r for r in results}
    for row in rows:
        texts={key:values.get(row['line_id'],{}).get('text','MISSING') for key,values in totals.items()}
        title=f'{row["number"]:02} | {row["scan"]} {row["side"]} | detector line {row["detector_index"]}'
        parts.append('<section><h2>'+html.escape(title)+'</h2><img src="lines/'+row['line_id']+'.png" alt="Source line"><div class="pair">'+''.join('<article><b>'+key+'</b><p>'+html.escape(value)+'</p></article>' for key,value in texts.items())+'</div></section>')
        text.extend([title,*[key+': '+value for key,value in texts.items()],''])
    atomic_text(out/'comparison.html','<!doctype html><meta charset="utf-8"><title>French line OCR pilot</title><style>body{font:17px/1.5 system-ui;max-width:1300px;margin:30px auto;padding:15px}section{border-top:1px solid #aaa;padding:12px 0}img{max-width:100%;max-height:180px;object-fit:contain;object-position:left}.pair{display:grid;grid-template-columns:1fr 1fr;gap:30px}p{white-space:pre-wrap}</style><h1>Kraken line pilot: TrOCR versus PyLaia Belfort</h1><p>Unverified model readings on the same 30 line crops. First handwritten page plus the Joseph Abraham line from 0607 right. Order is detector order, not verified document reading order. PyLaia uses greedy CTC decoding without an external language model.</p>'+''.join(parts))
    atomic_text(out/'comparison.txt','\n'.join(text)+'\n')
    print(out/'comparison.html')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=['prepare','report']);parser.add_argument('--config')
    args=parser.parse_args();globals()[args.stage](settings(args.config))
