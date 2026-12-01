from .utils import register_folder
"""Propose padded page crops from full-scan Kraken lines, without a midpoint split."""
import argparse
from pathlib import Path
from PIL import Image, ImageDraw
from .frame_pages import padded_box
from .utils import settings, read_jsonl, read_json, write_jsonl, write_json, digest, stable_id


def group_lines(lines, width):
    # Long lines anchor the two text columns; short marginal notes cannot move the anchors.
    anchors=[d for d in lines if d['box'][2]-d['box'][0] >= width*.14]
    center=lambda d:(d['box'][0]+d['box'][2])/2
    if len(anchors)<2:
        raise ValueError('Not enough long lines to identify two pages')
    centers=[min(map(center,anchors)),max(map(center,anchors))]
    for _ in range(50):
        groups=[[],[]]
        for d in anchors:
            groups[int(abs(center(d)-centers[1]) < abs(center(d)-centers[0]))].append(d)
        if not all(groups):
            raise ValueError('Cannot identify two text columns')
        updated=[sum(map(center,g))/len(g) for g in groups]
        if max(abs(a-b) for a,b in zip(updated,centers))<.01:
            centers=updated
            break
        centers=updated
    if centers[1]-centers[0]<width*.2:
        raise ValueError('Text columns insufficiently separated; manual review required')
    boundary=sum(centers)/2
    groups=[[d for d in lines if (center(d)<boundary)==(i==0)] for i in range(2)]
    return groups,centers,boundary


def split(cfg,padding=120):
    folder=register_folder(cfg)
    out=folder/'layout'/'kraken-spread-split'
    out.mkdir(parents=True,exist_ok=True)
    baselines={(p['image_id'],p['side']):p['page_id'] for p in read_jsonl(folder/'pages.jsonl')}
    pages=[]; reports=[]; tiles=[]; crops=[]
    scans=read_jsonl(folder/'full-scans.jsonl')
    for scan in scans:
        path=folder/'layout'/'full-scans'/'kraken'/f'{scan["page_id"]}.json'
        record=read_json(path)
        if digest(scan['path'])!=scan['crop_sha256'] or record['source_sha256']!=scan['crop_sha256']:
            raise ValueError('Stale full-scan detector result')
        if scan['exif_orientation']!=1:
            raise ValueError('This pilot requires original scan orientation 1')
        lines=[dict(d,detector_index=i+1) for i,d in enumerate(record['detections']) if d['label']=='line']
        with Image.open(scan['path']) as image:
            image=image.convert('RGB')
            groups,centers,boundary=group_lines(lines,image.width)
            overlay=image.copy(); draw=ImageDraw.Draw(overlay)
            for side,group,color in zip(['left','right'],groups,['#008740','#176be0']):
                box=padded_box(group,image.size,padding)
                for d in group:
                    assert box[0]<=d['box'][0]<=d['box'][2]<=box[2]
                    assert box[1]<=d['box'][1]<=d['box'][3]<=box[3]
                provenance={'method':'kraken-fullscan-line-center-clusters-v1','padding_pixels':padding,
                            'parent_page_id':scan['page_id'],'parent_sha256':scan['crop_sha256'],
                            'box_in_parent':box,'detection_sha256':digest(path),
                            'column_centers':centers,'assignment_boundary':boundary,
                            'line_indices':[d['detector_index'] for d in group],
                            'ambiguous_line_indices':[d['detector_index'] for d in group if abs((d['box'][0]+d['box'][2])/2-boundary)<80],
                            'baseline_page_id':baselines[(scan['image_id'],side)]}
                pid=stable_id(provenance)
                target=out/f'{pid}.png'; crop=image.crop(box); crop.save(target)
                pages.append(dict(scan,page_id=pid,side=side,path=str(target),crop_sha256=digest(target),
                                  crop_box=box,framing=provenance,verification_status='unverified'))
                for d in group:
                    polygon=[tuple(p) for p in d['polygon']]
                    draw.line(polygon+[polygon[0]],fill=color,width=3)
                draw.rectangle((box[0],box[1],box[2]-1,box[3]-1),outline=color,width=12)
                crop.thumbnail((480,650)); tile=Image.new('RGB',(490,690),'white'); tile.paste(crop,(5,30))
                ImageDraw.Draw(tile).text((8,8),scan['service_url'].split('_')[-1]+' '+side,fill='black'); crops.append(tile)
                print(f'{scan["service_url"].split("_")[-1]} {side}: {len(group)} lines, box={box}',flush=True)
            assert sum(map(len,groups))==len(lines)
            label=scan['service_url'].split('_')[-1]
            overlay.thumbnail((890,660)); tile=Image.new('RGB',(900,700),'white'); tile.paste(overlay,(5,30))
            ImageDraw.Draw(tile).text((8,8),label+' | green: left / blue: right | padding 120px',fill='black')
            tile.save(out/f'preview-{label}',quality=92); tiles.append(tile)
            reports.append({'scan':label,'line_count':len(lines),'column_centers':centers,'assignment_boundary':boundary,
                            'note':'Assignment boundary is between text-column centers, not a physical gutter estimate.'})
    for name,items,columns,size in [('overview.jpg',tiles,2,(900,700)),('crops.jpg',crops,4,(490,690))]:
        sheet=Image.new('RGB',(size[0]*columns,size[1]*((len(items)+columns-1)//columns)),'#ddd')
        for i,tile in enumerate(items): sheet.paste(tile,((i%columns)*size[0],(i//columns)*size[1]))
        sheet.save(out/name,quality=92)
    write_jsonl(out/'pages.jsonl',pages); write_json(out/'grouping.json',reports)
    print(f'Manifest: {out/"pages.jsonl"}')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config'); parser.add_argument('--padding',type=int,default=120)
    args=parser.parse_args(); split(settings(args.config),args.padding)
