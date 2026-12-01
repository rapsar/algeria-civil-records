"""Build review JSON from visually drafted index-table readings and source images."""
import argparse
import datetime
import html
import re
from collections import Counter
from pathlib import Path
from PIL import Image
from .utils import ROOT,write_json,write_jsonl,atomic_text,digest


def parse_readings(text,year=1849):
    rows=[];page=None;month=None;number=0
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith('#'):continue
        if line.startswith('@page '):
            page=int(line.split()[1]);month=None;number=0;continue
        if page is None:raise ValueError('A page header is required')
        act,name,date=[part.strip() for part in line.split('|')]
        day_reading,month_mark=date.split();uncertain=[]
        if month_mark=='?':month=None
        elif month_mark!='=':month=int(month_mark)
        day=int(day_reading) if day_reading.isdecimal() else None
        if day is None:uncertain.append('act_date_day')
        if month is None:uncertain.append('act_date_month')
        iso=None
        if day is not None and month is not None:
            try:iso=datetime.date(year,month,day).isoformat()
            except ValueError:uncertain.append('invalid_calendar_date_reading')
        act_number=int(act) if act.isdecimal() else None
        if act_number is None:uncertain.append('act_number')
        ambiguous_name=bool(re.search(r'\?|\[',name))
        if ambiguous_name:uncertain.append('name')
        number+=1
        rows.append({'entry_id':f'oran-{year}-death-index-image-{page:02}-row-{number:02}',
                     'municipality':'Oran','register_year':year,'record_type':'death_index_row',
                     'act_number':act_number,'act_number_reading':act,'name':None if ambiguous_name else name,
                     'name_reading':name,'act_date':iso,'date_components':{'year':year,'month':month,'day':day},
                     'date_reading':{'day':day_reading,'month_mark':'ditto' if month_mark=='=' else month_mark},
                     'month_basis':'ditto_inherited' if month_mark=='=' and month is not None else ('uncertain' if month is None else 'explicit'),
                     'date_meaning':'date of act as indexed; not asserted to be the date of death',
                     'uncertain_fields':uncertain,'verification_status':'unverified',
                     'extraction_method':'assistant_visual_reading_draft','source_image_sequence':page,'row_in_image':number})
    return rows


def build(directory):
    directory=Path(directory);rows=parse_readings((directory/'readings.txt').read_text())
    sources=[];by_page={}
    for page in sorted({r['source_image_sequence'] for r in rows}):
        path=directory/'source-pages'/f'page-{page:02}.png'
        with Image.open(path) as image:size=list(image.size)
        source={'image_sequence':page,'local_path':str(path.resolve()),'relative_path':f'source-pages/{path.name}',
                'sha256':digest(path),'dimensions':size,'original_document_url':None,
                'sequence_note':'User attachment order, not an asserted archival page number.'}
        sources.append(source);by_page[page]=source
    counts=Counter(r['act_number'] for r in rows if r['act_number'] is not None)
    for row in rows:
        row['source']=by_page[row['source_image_sequence']]
        row['shared_act_number_in_supplied_images']=row['act_number'] is not None and counts[row['act_number']]>1
    write_json(directory/'entries.json',rows);write_jsonl(directory/'entries.jsonl',rows);write_json(directory/'sources.json',sources)
    summary={'municipality':'Oran','year':1849,'scope':'Rows in the 14 supplied index images only; not the full 1849 register or complete alphabet.',
             'images':len(sources),'rows':len(rows),'rows_per_image':dict(Counter(r['source_image_sequence'] for r in rows)),
             'rows_with_explicit_uncertainty':sum(bool(r['uncertain_fields']) for r in rows),
             'uncertainty_counts':dict(Counter(f for r in rows for f in r['uncertain_fields'])),
             'source_urls_provided':False,'verification_status':'unverified',
             'notes':['All rows require review; absence of an explicit uncertainty flag is not verification.',
                      'Question marks/brackets in reading fields indicate uncertain visual readings, not literal source punctuation.',
                      'Uncertain normalized fields are null. Readings and images are preserved.',
                      'Date ditto marks are expanded only within each supplied image; an unclear month stays unresolved until the next explicit month.',
                      'Shared act numbers are preserved, not merged or silently corrected.']}
    write_json(directory/'summary.json',summary)
    sections=[]
    for source in sources:
        page=source['image_sequence'];selected=[r for r in rows if r['source_image_sequence']==page]
        body=''.join('<tr><td>'+str(r['row_in_image'])+'</td><td>'+html.escape(r['act_number_reading'])+'</td><td>'+html.escape(r['name_reading'])+'</td><td>'+html.escape(r['act_date'] or str(r['date_components']))+'</td><td>'+html.escape(', '.join(r['uncertain_fields']))+'</td></tr>' for r in selected)
        sections.append(f'<h2>Source image {page}: {len(selected)} rows</h2><details><summary>Show original image</summary><img loading="lazy" src="{source["relative_path"]}"></details><table><tr><th>Row</th><th>Act reading</th><th>Name reading</th><th>Act date / components</th><th>Uncertainty</th></tr>'+body+'</table>')
    atomic_text(directory/'review.html','<!doctype html><meta charset="utf-8"><title>Oran 1849 index draft</title><style>body{font:16px/1.5 system-ui;max-width:1300px;margin:30px auto;padding:12px}td,th{padding:6px 10px;border-bottom:1px solid #ddd;text-align:left}table{border-collapse:collapse;width:100%}img{max-width:100%}h2{margin-top:40px}</style><h1>Oran 1849 deaths: supplied index rows</h1><p>Unverified visual draft. Brackets and question marks indicate uncertainty. Dates are index dates of acts; no ANOM source URL was provided. Source-image sequence follows attachment order. This is not the complete 1849 register.</p>'+''.join(sections))
    print(summary)
    return rows,summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--directory',type=Path,default=ROOT/'data/indexes/oran-1849-deaths');args=parser.parse_args();build(args.directory)
