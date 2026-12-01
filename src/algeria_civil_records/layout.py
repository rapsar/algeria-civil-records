from .utils import register_folder
"""CPU-only layout experiments. Writes annotations/previews; never changes OCR inputs."""
import argparse
import importlib.metadata
import os
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from .utils import settings, read_json, read_jsonl, write_json, digest

COLORS = {'line':'#1879d1', 'region':'#00875a', 'text':'#1879d1',
          'title':'#9c2bc9', 'section-header':'#9c2bc9', 'picture':'#dc6a00'}

def points_box(points):
    return [min(p[0] for p in points), min(p[1] for p in points),
            max(p[0] for p in points), max(p[1] for p in points)]

def field(obj, name, default=None):
    return obj.get(name,default) if isinstance(obj,dict) else getattr(obj,name,default)

def draw_preview(page, detections, target, detector):
    with Image.open(page['path']) as image:
        image = image.convert('RGB')
        original_size = image.size
        image.thumbnail((1250,1500))
    scale = image.width/original_size[0]
    canvas = Image.new('RGB',(image.width,image.height+65),'white')
    canvas.paste(image,(0,65))
    draw = ImageDraw.Draw(canvas)
    font_path = Path('/System/Library/Fonts/Supplemental/Arial.ttf')
    font = ImageFont.truetype(str(font_path),15) if font_path.exists() else ImageFont.load_default()
    scan = page['service_url'].split('/')[-1].replace('DAFANCAOM02_ALGEC00S230_','')
    draw.text((10,8),f'{detector} | {scan} {page["side"]} | {len(detections)} detections',fill='black',font=font)
    draw.text((10,32),'Blue: text/lines  Green: regions  Orange: picture  Purple: heading',fill='black',font=font)
    for index, item in enumerate(detections,1):
        color = COLORS.get(item['label'].lower().replace('_','-'),'#d33a3a')
        coords = item.get('polygon')
        if coords:
            points = [(round(x*scale),round(y*scale)+65) for x,y in coords]
            draw.line(points+[points[0]],fill=color,width=2)
        else:
            x0,y0,x1,y1=item['box']
            draw.rectangle((x0*scale,y0*scale+65,x1*scale,y1*scale+65),outline=color,width=2)
        x0,y0,_,_=item['box']
        label = str(index)
        if detector=='heron':
            label += f' {item["label"]} {item["score"]:.2f}'
        x,y=max(0,int(x0*scale)),max(65,int(y0*scale)+48)
        bounds=draw.textbbox((x,y),label,font=font)
        draw.rectangle(bounds,fill='white')
        draw.text((x,y),label,fill=color,font=font)
    target.parent.mkdir(parents=True,exist_ok=True)
    canvas.save(target,quality=90)

def contact_sheet(paths, destination, landscape=False):
    tile_w,tile_h=(900,730) if landscape else (490,680)
    columns=2 if landscape else 4
    sheet=Image.new('RGB',(tile_w*columns,tile_h*((len(paths)+columns-1)//columns)),'#e5e5e5')
    for i,path in enumerate(paths):
        with Image.open(path) as image:
            image.thumbnail((tile_w-8,tile_h-8))
            sheet.paste(image,((i%columns)*tile_w+4,(i//columns)*tile_h+4))
    sheet.save(destination,quality=90)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config')
    parser.add_argument('--detector',choices=['heron','kraken'],required=True)
    parser.add_argument('--threshold',type=float,default=.35)
    parser.add_argument('--whole-scans',action='store_true',help='Detect directly on original two-page scans, before any page split')
    args=parser.parse_args()
    cfg=settings(args.config)
    data=Path(cfg['data'])
    os.environ['HF_HOME']=str(data/'models'/'layout'/'huggingface')
    os.environ['XDG_CACHE_HOME']=str(data/'models'/'layout'/'cache')
    os.environ['TOKENIZERS_PARALLELISM']='false'
    import torch
    torch.set_num_threads(4)
    folder=register_folder(cfg)
    if args.whole_scans:
        from .transcribe import full_scans
        pages=full_scans(folder)
    else:
        pages=read_jsonl(folder/'pages.jsonl')
    out=(folder/'layout'/'full-scans'/args.detector) if args.whole_scans else (folder/'layout'/args.detector)
    out.mkdir(parents=True,exist_ok=True)
    metadata={'detector':args.detector,'device':'cpu','threshold':args.threshold,'whole_scans':args.whole_scans,
              'torch_version':torch.__version__}
    if args.detector=='heron':
        from transformers import RTDetrV2ForObjectDetection, RTDetrImageProcessor
        repo='docling-project/docling-layout-heron'
        processor=RTDetrImageProcessor.from_pretrained(repo)
        model=RTDetrV2ForObjectDetection.from_pretrained(repo).to('cpu').eval()
        metadata.update(model_id=repo,revision=getattr(model.config,'_commit_hash',None),
                        transformers_version=importlib.metadata.version('transformers'))
    else:
        from kraken import blla
        import kraken
        from kraken.lib import vgsl
        weights=Path(kraken.__file__).parent/'blla.mlmodel'
        # Explicit loading avoids Kraken 6's importlib.resources module/package bug on Python 3.9.
        model=vgsl.TorchVGSLModel.load_model(weights)
        metadata.update(kraken_version=importlib.metadata.version('kraken'),model_id='Kraken bundled default blla model',
                        model_sha256=digest(weights))
    previews=[]
    all_results=[]
    for index,page in enumerate(pages,1):
        if digest(page['path'])!=page['crop_sha256']:
            raise ValueError('Input crop checksum changed')
        target=out/f'{page["page_id"]}.json'
        start=time.perf_counter()
        with Image.open(page['path']) as image:
            image=image.convert('RGB')
            if args.detector=='heron':
                inputs=processor(images=[image],return_tensors='pt')
                with torch.inference_mode():
                    result=model(**inputs)
                result=processor.post_process_object_detection(result,target_sizes=torch.tensor([image.size[::-1]]),threshold=args.threshold)[0]
                detections=[{'label':model.config.id2label[int(label)],'score':float(score),'box':[float(x) for x in box.tolist()]}
                            for score,label,box in zip(result['scores'],result['labels'],result['boxes'])]
            else:
                result=blla.segment(image,model=model,device='cpu')
                detections=[]
                for region_type,regions in field(result,'regions',{}).items():
                    for region in regions:
                        polygon=field(region,'boundary',region)
                        if polygon:
                            polygon=[[int(x),int(y)] for x,y in polygon]
                            detections.append({'label':'region','region_type':region_type,'polygon':polygon,'box':points_box(polygon)})
                for line in field(result,'lines',[]):
                    polygon=field(line,'boundary')
                    if polygon:
                        polygon=[[int(x),int(y)] for x,y in polygon]
                        baseline=field(line,'baseline',[])
                        detections.append({'label':'line','polygon':polygon,'box':points_box(polygon),
                                           'baseline':[[int(x),int(y)] for x,y in baseline]})
            record=dict(metadata,page_id=page['page_id'],source_sha256=page['crop_sha256'],
                        source=page,image_size=list(image.size),elapsed_seconds=time.perf_counter()-start,
                        detections=detections,verification_status='unverified')
        write_json(target,record)
        preview=target.with_suffix('.jpg')
        draw_preview(page,detections,preview,args.detector)
        previews.append(preview)
        all_results.append(record)
        print(f'{args.detector} {index}/{len(pages)}: {len(detections)} detections, {record["elapsed_seconds"]:.2f}s',flush=True)
    contact_sheet(previews,out/'overview.jpg',landscape=args.whole_scans)
    write_json(out/'summary.json',{'metadata':metadata,'pages':[{'page_id':r['page_id'],'seconds':r['elapsed_seconds'],
                                                             'detections':len(r['detections'])} for r in all_results]})
    print(f'Preview: {out/"overview.jpg"}',flush=True)

if __name__=='__main__':
    main()
