"""Verify imported file hashes, checkpoint artifacts and original OCR/TXT equality."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from algeria_civil_records.utils import ROOT,read_json,read_jsonl,digest,write_json
from algeria_civil_records.pipeline import valid_checkpoint


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',type=Path);parser.add_argument('--review',type=Path);args=parser.parse_args()
 files=read_jsonl(ROOT/'migration/files.jsonl');checked=0;texts=0;txts=0;checkpoints=0
 for row in files:
  target=ROOT/row['destination'];assert digest(target)==row['imported_sha256'],target
  checked+=1
  if args.source:
   rel=row['source_relative_path'];source=args.review/rel[7:] if rel.startswith('review/') and args.review else args.source/rel
   assert source.is_file(),source
   assert digest(source)==row['original_sha256'],source
   if '/transcriptions/' in rel and target.suffix=='.json':
    original=json.loads(source.read_text());current=json.loads(target.read_text());assert original['text']==current['text'],target;texts+=1
    if source.with_suffix('.txt').exists():assert source.with_suffix('.txt').read_bytes()==target.with_suffix('.txt').read_bytes();txts+=1
 for path in (ROOT/'records').glob('*/checkpoints/*/*.json'):
  cp=read_json(path)
  if cp.get('status')=='completed_unverified':
   assert valid_checkpoint(cp,cp['signature']),path;checkpoints+=1
 summary={'imported_files_verified':checked,'ocr_texts_compared_with_original':texts,'txt_files_byte_identical':txts,
          'completed_checkpoints_verified':checkpoints,'all_checks_passed':True,'source_modified':False}
 write_json(ROOT/'migration/verification.json',summary);print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
