from .utils import register_folder
"""Create padded Kraken frames alongside existing crops, retaining pixel provenance."""
import argparse
import math
from pathlib import Path
from PIL import Image, ImageDraw
from .utils import settings, read_jsonl, read_json, write_jsonl, digest, stable_id


def padded_box(detections, size, padding):
    if padding < 0:
        raise ValueError('Padding must be nonnegative')
    if not detections:
        raise ValueError('No detections: refusing an empty frame')
    width, height = size
    return [max(0, math.floor(min(d['box'][0] for d in detections))-padding),
            max(0, math.floor(min(d['box'][1] for d in detections))-padding),
            min(width, math.ceil(max(d['box'][2] for d in detections))+padding),
            min(height, math.ceil(max(d['box'][3] for d in detections))+padding)]


def frame(cfg, padding=120):
    folder=register_folder(cfg)
    out=folder/'layout'/'kraken-framed'
    out.mkdir(parents=True, exist_ok=True)
    pages=[]
    tiles=[]
    for page in read_jsonl(folder/'pages.jsonl'):
        checksum=digest(page['path'])
        detection_path=folder/'layout'/'kraken'/f'{page["page_id"]}.json'
        record=read_json(detection_path)
        if checksum != page['crop_sha256'] or record['source_sha256'] != checksum:
            raise ValueError('Stale Kraken detections or changed source crop')
        with Image.open(page['path']) as source:
            box=padded_box(record['detections'], source.size, padding)
            x0,y0,x1,y1=box
            if not (0 <= x0 < x1 <= source.width and 0 <= y0 < y1 <= source.height):
                raise ValueError('Invalid frame bounds')
            provenance={'method':'kraken-union-all-detections-v1', 'padding_pixels':padding,
                        'parent_page_id':page['page_id'], 'parent_sha256':checksum,
                        'box_in_parent':box, 'detection_sha256':digest(detection_path)}
            page_id=stable_id(provenance)
            target=out/f'{page_id}.png'
            source.crop(box).save(target)
            preview=source.convert('RGB')
            draw=ImageDraw.Draw(preview)
            draw.rectangle((x0,y0,x1-1,y1-1), outline='#00b060', width=8)
            preview.thumbnail((480,660))
            tile=Image.new('RGB',(490,700),'white')
            tile.paste(preview,(5,30))
            ImageDraw.Draw(tile).text((8,8),f'{page["service_url"].split("_")[-1]} {page["side"]} | +{padding}px', fill='black')
            tiles.append(tile)
        old=page['crop_box']
        pages.append(dict(page,page_id=page_id,path=str(target),crop_sha256=digest(target),
                          crop_box=[old[0]+x0,old[1]+y0,old[0]+x1,old[1]+y1],framing=provenance))
        print(f'{page["page_id"]} -> {page_id}: {x1-x0}x{y1-y0}',flush=True)
    write_jsonl(out/'pages.jsonl',pages)
    sheet=Image.new('RGB',(490*4,700*math.ceil(len(tiles)/4)),'#ddd')
    for i,tile in enumerate(tiles):
        sheet.paste(tile,((i%4)*490,(i//4)*700))
    sheet.save(out/'overview.jpg',quality=90)
    print(f'Manifest: {out/"pages.jsonl"}')
    return pages


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config')
    parser.add_argument('--padding',type=int,default=120)
    args=parser.parse_args()
    frame(settings(args.config),args.padding)
