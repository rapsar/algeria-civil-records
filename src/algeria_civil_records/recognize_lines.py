from .utils import register_folder
"""CPU-only French line recognizers on the shared Kraken pilot crops."""
import argparse
import os
import time
from pathlib import Path
from PIL import Image, ImageOps
from .utils import settings, read_jsonl, write_jsonl, digest

SPECS={'trocr':('agomberto/trocr-large-handwritten-fr','43569d39eb8458ad55b1b0ccb1548e7ceb998aca'),
       'pylaia':('Teklia/pylaia-belfort','d35f921605314afc7324310081bee55a805a0b9f')}


def run(cfg,key):
    os.environ['HF_HOME']=str(Path(cfg['data'])/'models/line-htr/huggingface')
    os.environ['TOKENIZERS_PARALLELISM']='false'
    import torch
    from huggingface_hub import snapshot_download
    torch.set_num_threads(4)
    repo,revision=SPECS[key]
    patterns=['*.json','*.txt','pytorch_model.bin','README.md'] if key=='trocr' else ['model','weights.ckpt','syms.txt','README.md']
    snapshot=Path(snapshot_download(repo,revision=revision,allow_patterns=patterns))
    out=register_folder(cfg)/'line-pilot'
    rows=read_jsonl(out/'lines.jsonl');target=out/f'{key}.jsonl'
    results=read_jsonl(target) if target.exists() else []
    if key=='trocr':
        from transformers import TrOCRProcessor,VisionEncoderDecoderModel
        processor=TrOCRProcessor.from_pretrained(snapshot)
        model=VisionEncoderDecoderModel.from_pretrained(snapshot,torch_dtype=torch.float32).eval()
        params={'max_new_tokens':128,'num_beams':4,'do_sample':False}
    else:
        from .pylaia_inference import load_belfort,greedy_ctc
        from torchvision.transforms.functional import to_tensor
        model,symbols=load_belfort(snapshot)
        params={'height':128,'invert':True,'decode':'greedy CTC','external_language_model':False,'adapter_version':1}
    for row in rows:
        if digest(row['path'])!=row['sha256']:raise ValueError('Line crop changed')
        if any(r['line_id']==row['line_id'] and r['image_sha256']==row['sha256'] and r['revision']==revision and r['parameters']==params for r in results):
            print(f'{key} {row["number"]}/{len(rows)} cached',flush=True);continue
        start=time.perf_counter()
        with Image.open(row['path']) as image,torch.inference_mode():
            if key=='trocr':
                values=processor(images=image.convert('RGB'),return_tensors='pt').pixel_values
                ids=model.generate(values,**params)
                text=processor.batch_decode(ids,skip_special_tokens=True)[0]
                token_limit=ids.shape[-1]>=129
            else:
                image=ImageOps.invert(image.convert('L'))
                image=image.resize((max(8,image.width*128//image.height),128),Image.Resampling.LANCZOS)
                ids=model(to_tensor(image).unsqueeze(0)).argmax(-1)[:,0].tolist()
                text=greedy_ctc(ids,symbols);token_limit=False
        result={'line_id':row['line_id'],'number':row['number'],'model':repo,'revision':revision,'device':'cpu','weight_precision':'float32',
                'parameters':params,'text':text,'image_sha256':row['sha256'],'elapsed_seconds':time.perf_counter()-start,
                'possibly_truncated':token_limit,'verification_status':'unverified','source':row}
        results.append(result);write_jsonl(target,results)
        print(f'{key} {row["number"]}/{len(rows)} {result["elapsed_seconds"]:.2f}s: {text}',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--model',choices=SPECS,required=True);parser.add_argument('--config')
    args=parser.parse_args();run(settings(args.config),args.model)
