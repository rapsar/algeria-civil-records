from .utils import register_folder
"""Conservative, unverified act drafts from page OCR and ANOM catalogue anchors.

This exports review JSON, not the verified-act publication/search dataset.
Malformed pages and uncertain boundaries/matches leave entry text blank.
"""
import argparse
from bisect import bisect_left
import difflib
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from collections import defaultdict,Counter
from pathlib import Path
from .compare import quality_flags
from .utils import ROOT,settings,read_json,read_jsonl,write_json,write_jsonl,stable_id,digest,normalize,atomic_text


def local_tag(element):return element.tag.split('}')[-1]


def page_lines(result):
    tree=ET.fromstring(result['text'])
    body=next((e for e in tree.iter() if local_tag(e)=='Body'),None)
    if body is None:raise ValueError('XML body missing')
    lines=[];notes=[]
    def walk(element,ancestors=(),block=None):
        tag=local_tag(element)
        if tag=='MarginalNote':
            notes.append({'at':len(lines),'text':'\n'.join(''.join(e.itertext()).strip() for e in element.iter() if local_tag(e)=='Line')})
            return
        if tag=='Line':
            text=''.join(element.itertext()).strip()
            lines.append({'text':text,'block':block,'first_in_block':not lines or lines[-1]['block']!=block,
                          'in_date_line':'DateLine' in ancestors,'in_heading':'Heading' in ancestors})
            return
        if tag in ['Paragraph','DateLine','Heading','Text']:block=id(element)
        for child in element:walk(child,ancestors+(tag,),block)
    walk(body)
    return lines,notes


def is_opening(lines,index):
    item=lines[index];text=normalize(item['text']);text=re.sub(r"[’'`]",' ',text)
    if item['in_heading'] or item['text'].lstrip().startswith(('«','"','“')):return False
    context=normalize(' '.join(x['text'] for x in lines[index:index+7]))
    civic=bool(re.search(r'\b(devant|maire|officier|comparus|comparut|inscrit)\b',context))
    if not civic:return False
    if item['in_date_line'] and item['first_in_block']:return True
    year_open=bool(re.match(r'^(?:l\s*(?:an|au|ass)|le|du|au|en|dans(?:\s+l\s+an|\s+le)?|pour|par|avril)\s+(?:mil|mois)\s+(?:neuf\s+)?huit\b',text))
    if year_open:return True
    # Garbled first year words can still be bounded when an entire paragraph
    # opens with a year/date followed immediately by civic registration wording.
    return item['first_in_block'] and bool(re.search(r'\b(trente[- ]sept|fevrier|janvier|juillet|decembre)\b',text)) and bool(re.search(r'\b(devant|maire)\b',context)) and not re.search(r'\b(ne|nee|natif|decede|decedee)\b',text)


def name_score(name,text):
    parts=[normalize(p) for p in name.split(',')]
    surname=parts[0];given=parts[1].split()[0] if len(parts)>1 and parts[1] and '[' not in parts[1] else ''
    words=re.findall(r'[^\W\d_]+',normalize(text),re.UNICODE)
    def part_score(part):
        tokens=re.findall(r'[^\W\d_]+',part,re.UNICODE)
        if not tokens:return 0.0
        target=' '.join(tokens);best=0.0
        for n in range(max(1,len(tokens)-1),len(tokens)+2):
            for i in range(len(words)-n+1):
                phrase=' '.join(words[i:i+n])
                best=max(best,difflib.SequenceMatcher(None,target,phrase,autojunk=False).ratio())
        return best
    a=part_score(surname)
    return .65*a+.35*part_score(given) if given else a


def act_note(text):
    normalized=normalize(text)
    if not normalized:return False
    first=normalized.splitlines()[0]
    if re.match(r'^(?:n[°.o_ ]|no\b|16|17|26|96|9e|ve\b|mo\b|exo\b|ex\.)',first) and re.search(r'\d',first):return True
    if re.search(r'\b(approuve|raye|maire|mot|mots|interligne|fr|francs)\b',normalized):return False
    return not re.search(r'\d',normalized) and len(normalized.split())>=2


def candidates(pages,relevant_images):
    flat=[];notes=[];starts=[];page_states={};scan_gaps=[]
    for page in pages:
        result=page['result'];source=result['source'];pid=result['page_id']
        if result.get('transcription_status')=='missing_scan':
            scan_gaps.append(len(flat))
            flat.append({'bad_page':True,'page':page,'text':'','line':None})
            page_states[pid]={'malformed':False,'missing_scan':True,'xml_error':None,
                              'quality_flags':['Source scan unavailable']}
            continue
        if source['image_id'] not in relevant_images:continue  # film leaders, not catalogue act pages
        flags=quality_flags(result)
        try:lines,margins=page_lines(result);error=None
        except (ET.ParseError,ValueError) as exc:lines=[];margins=[];error=str(exc)
        page_states[pid]={'malformed':bool(error or flags),'xml_error':error,'quality_flags':flags}
        if error or flags:
            flat.append({'bad_page':True,'page':page,'text':'','line':None})
            continue
        offset=len(flat)
        for note in margins:
            if act_note(note['text']):notes.append(dict(note,at=offset+note['at'],page_id=pid))
        for i,line in enumerate(lines):
            flat.append({'page':page,'line':i,'text':line['text'],'heading':line['in_heading']})
            if is_opening(lines,i):starts.append(offset+i)
    output=[]
    for pos,start in enumerate(starts):
        end=starts[pos+1] if pos+1<len(starts) else len(flat)
        gap_index=bisect_left(scan_gaps,start)
        crosses_gap=gap_index<len(scan_gaps) and scan_gaps[gap_index]<end
        if crosses_gap:
            end=scan_gaps[gap_index]
        span=flat[start:end];body=[r for r in span if not r.get('bad_page') and not r.get('heading') and r['text'].strip()]
        text='\n'.join(r['text'] for r in body if r['text'])
        # Margins often precede the new act while the previous act's signature
        # lies in between. Keep them as separate metadata, not a splitting point.
        after_gap=scan_gaps[gap_index-1]+1 if gap_index else 0
        near=[n for n in notes if max(start-10,after_gap)<=n['at']<=start]
        if near:
            nearest=max(n['at'] for n in near);near=[n for n in near if n['at']==nearest]
        reasons=[]
        if crosses_gap:reasons.append('missing_source_scan')
        if any(r.get('bad_page') for r in span):reasons.append('malformed_or_token_limited_source_page')
        if len(text.split())<60:reasons.append('too_short_or_incomplete_act')
        if len(text.split())>1100:reasons.append('possible_merged_acts_or_excessive_length')
        tail=normalize(' '.join(r['text'] for r in body[-16:]))
        if not re.search(r'\b(sign\w*|lecture)\b',tail):reasons.append('closing_formula_not_found')
        closings=[i for i,r in enumerate(body) if re.match(r'^(?:et\s+)?ont\b.*(?:compar|declar)',normalize(r['text']))]
        if len(closings)>1 and closings[-1]-closings[0]>6:reasons.append('multiple_closing_formulas_possible_merged_acts')
        long_lines=[normalize(r['text']) for r in body if len(r['text'].split())>=5]
        duplicated=sum(count-1 for count in Counter(long_lines).values())
        if len(long_lines)>=15 and duplicated/len(long_lines)>.22:reasons.append('duplicated_body_lines')
        fragments=[]
        for r in body:
            page=r['page'];pid=page['result']['page_id']
            if not fragments or fragments[-1]['page_id']!=pid:
                fragments.append({'page_id':pid,'line_start':r['line'],'line_end_exclusive':r['line']+1,'text':r['text'],
                                  'raw_ocr_json':page['path'],'raw_ocr_sha256':page['sha256']})
            else:
                fragments[-1]['line_end_exclusive']=r['line']+1;fragments[-1]['text']+='\n'+r['text']
        output.append({'candidate_id':stable_id(fragments),'text':text,'marginal_notes':near,'reasons':reasons,'fragments':fragments,
                       'interior_notes':[n for n in notes if start+2<n['at']<end-10],
                       'image_ids':sorted({r['page']['result']['source']['image_id'] for r in span}),
                       'start_page_id':flat[start]['page']['result']['page_id']})
    return output,page_states


def optional_rows(path):
    return read_jsonl(path) if path.is_file() else []


def reading_order(page):
    return page['service_url'], page.get('side')=='right'


def page_readings(folder,model):
    pages=[]
    for page in sorted(optional_rows(folder/'pages.jsonl'),key=reading_order):
        paths=[]
        for path in (folder/'transcriptions'/model).glob(page['page_id']+'-*.json'):
            r=read_json(path)
            if r['image_sha256']==page['crop_sha256']:paths.append((path,r))
        if len(paths)>1:raise ValueError('Multiple matching readings; select runs before export')
        if paths:
            path,r=paths[0];pages.append({'result':r,'path':str(path.resolve()),'sha256':digest(path)})
        else:
            # Keep a gap in physical order so neighboring acts cannot be joined
            # across a missing page result in an interrupted or partial run.
            pages.append({'result':missing_reading(page),'path':None,'sha256':None})
    return pages


def catalogue_rows(folder):
    complete=folder/'catalogue-entries.jsonl'
    if complete.is_file():
        return read_jsonl(complete)
    entries={row['ark']:row for row in optional_rows(folder/'catalogue-entries-partial.jsonl')}
    # Earlier runs saved these links even when interrupted before writing the
    # full list. Multiple links for the same ARK refer to one catalogue entry.
    for link in optional_rows(folder/'catalogue-image-links.jsonl'):
        entries.setdefault(link['ark'],{'ark':link['ark'],'manifest_url':link['manifest_url']})
    return list(entries.values())


def export(cfg,model='churro-8bit'):
    folder=register_folder(cfg)
    out=folder/'entry-exports'/model;out.mkdir(parents=True,exist_ok=True)
    pages=page_readings(folder,model)
    by_page={p['result']['page_id']:p for p in pages}
    prepared_scans={p['result']['source']['image_id'] for p in pages}
    missing_scans={s['image_id']:s for s in optional_rows(folder/'images.jsonl')
                   if s['image_id'] not in prepared_scans}
    ordered_pages=list(pages)
    for scan in missing_scans.values():
        result={'page_id':'missing-scan-'+scan['image_id'],'source':scan,'text':'',
                'transcription_status':'missing_scan'}
        ordered_pages.append({'result':result,'path':None,'sha256':None})
    ordered_pages.sort(key=lambda p:reading_order(p['result']['source']))
    indexed=[];relevant=set();missing_manifests=0
    for row in catalogue_rows(folder):
        path=folder/'manifests'/(row['ark'].removeprefix('ark--61561-')+'.json')
        if not path.is_file():
            missing_manifests+=1
            indexed.append(dict(row,catalogue_metadata={},catalogue_canvases=[],manifest_missing=True))
            continue
        manifest=read_json(path)
        md={p['label']:p['value'] for p in manifest['metadata']};canvases=[]
        for canvas in manifest['sequences'][0]['canvases']:
            service=canvas['images'][0]['resource']['service']['@id']
            canvases.append({'canvas_id':canvas['@id'],'image_id':stable_id(service),'iiif_service_url':service,
                             'original_image_url':service+'/full/max/0/default.jpg'})
        item=dict(row,catalogue_metadata=md,catalogue_canvases=canvases)
        indexed.append(item)
        if md.get('Nom principal'):relevant.update(c['image_id'] for c in canvases)
    segments,page_states=candidates(ordered_pages,relevant)
    assignments=[]
    for row in indexed:
        name=row['catalogue_metadata'].get('Nom principal');images={c['image_id'] for c in row['catalogue_canvases']}
        if row.get('manifest_missing'):
            assignments.append((None,['catalogue_manifest_unavailable'],None))
            continue
        ranked=[]
        if name:
            for c in segments:
                if not images.intersection(c['image_ids']):continue
                margin=' '.join(n['text'] for n in c['marginal_notes'])
                # Prefer a matching marginal name, corroborated by body text.
                body=name_score(name,c['text']);anchor=name_score(name,margin) if margin else 0
                score=max(body, .75*anchor+.25*body)
                ranked.append((score,c))
        ranked.sort(key=lambda x:x[0],reverse=True)
        if not name:assignments.append((None,['catalogue_entry_without_name'],None));continue
        if not ranked or ranked[0][0]<.78:
            reasons=['no_confident_name_and_boundary_match']
            if images.intersection(missing_scans):reasons.append('missing_source_scan')
            if any(page_states.get(p['result']['page_id'],{}).get('malformed') for p in pages if p['result']['source']['image_id'] in images):
                reasons.append('malformed_catalogue_linked_page')
            assignments.append((None,reasons,ranked[0][0] if ranked else None));continue
        if len(ranked)>1 and ranked[0][0]-ranked[1][0]<.075:
            assignments.append((None,['ambiguous_candidate_match'],ranked[0][0]));continue
        score,c=ranked[0];reasons=list(c['reasons'])
        if any(name_score(name,n['text'])<.65 for n in c['interior_notes']):
            reasons.append('unseparated_neighboring_act_note')
        assignments.append((c,reasons,score))
    claims=defaultdict(list)
    for i,(candidate,reasons,score) in enumerate(assignments):
        if candidate:claims[candidate['candidate_id']].append(i)
    for indices in claims.values():
        names={indexed[i]['catalogue_metadata'].get('Nom principal') for i in indices}
        if len(names)>1:
            for i in indices:assignments[i][1].append('candidate_claimed_by_multiple_catalogue_names')
    records=[]
    for row,(candidate,reasons,score) in zip(indexed,assignments):
        references=[]
        for fragment in candidate['fragments'] if candidate else []:
            source=by_page[fragment['page_id']]['result']['source']
            references.append({'page_id':fragment['page_id'],'scan_filename':source['service_url'].split('/')[-1],
                               'side':source['side'],'image_id':source['image_id'],'original_image_url':source['source_url'],
                               'iiif_service_url':source['service_url'],'original_sha256':source['sha256'],
                               'crop_box':source['crop_box'],'coordinate_system':source['coordinate_system']})
        blank=bool(reasons or candidate is None)
        source_pages=[dict(page_id=p['result']['page_id'],side=p['result']['source']['side'],crop_box=p['result']['source']['crop_box'],
                           image_id=p['result']['source']['image_id'],source_url=p['result']['source']['source_url'])
                      for p in pages if p['result']['source']['image_id'] in {c['image_id'] for c in row['catalogue_canvases']}]
        records.append({'entry_id':row['ark'],'record_kind':'ANOM catalogue entry','archive':'ANOM',
                        'register_id':cfg['register']['register_id'],'municipality':cfg['register']['municipality'],'register_year':cfg['register']['register_year'],'record_type':cfg['register']['record_type'],
                        'catalogue_name':row['catalogue_metadata'].get('Nom principal'),'catalogue_metadata':row['catalogue_metadata'],
                        'document_url':'https://recherche-bases-anom.culture.gouv.fr/rediffusion/search/view/'+row['ark'].replace('ark--61561-','ark:/61561/'),
                        'manifest_url':row['manifest_url'],'catalogue_canvases':row['catalogue_canvases'],'catalogue_linked_page_candidates':source_pages,
                        'text':'' if blank else candidate['text'],'assembly_status':'blank' if blank else 'draft',
                        'blank_reasons':sorted(set(reasons)),'verification_status':'unverified','model_key':model,
                        'transcription_model':{'key':model,'repo':cfg['models'][model]['repo'],
                                               'quantization_bits':cfg['models'][model].get('quantize_bits'),
                                               'source_revisions':sorted({p['result'].get('revision','unknown') for p in pages})},
                        'boundary_method':'date_openings_and_local_catalogue_name_alignment_v1','match_score':round(score,4) if score is not None else None,
                        'candidate_id':candidate['candidate_id'] if candidate else None,
                        'pages':[] if blank else references,'fragments':[] if blank else candidate['fragments'],
                        'marginal_notes':[] if blank else [n for n in candidate['marginal_notes'] if name_score(row['catalogue_metadata']['Nom principal'],n['text'])>=.65]})
    catalogue_complete=(folder/'catalogue-entries.jsonl').is_file() and not missing_manifests
    summary={'model':model,'source_pages':len(pages),'saved_page_readings':sum(bool(p['path']) for p in pages),
             'missing_source_scans':len(missing_scans),'missing_catalogue_manifests':missing_manifests,
             'catalogue_coverage':('complete' if catalogue_complete else 'partial') if records else 'unavailable',
             'catalogue_entries':len(records),'filled_drafts':sum(bool(r['text']) for r in records),
             'blank_entries':sum(not r['text'] for r in records),'blank_reasons':dict(Counter(reason for r in records for reason in r['blank_reasons'])),
             'candidate_acts':len(segments),'scope_note':'One row per catalogue ARK; duplicate catalogue entries are preserved, not assumed to be distinct acts.',
             'verification_status':'unverified','page_states':page_states}
    prior=folder/'entry-drafts'/model/'entries.json'
    if prior.exists():
        by_id={r['entry_id']:r for r in read_json(prior)}
        for row in records:
            previous=by_id.get(row['entry_id'],{})
            if row['text']==previous.get('text'):
                for key in ('manual_review_findings','manual_review_status'):
                    if key in previous:row[key]=previous[key]
    write_json(out/'entries.json',records);write_jsonl(out/'entries.jsonl',records);write_json(out/'summary.json',summary)
    write_json(out/'segmentation-candidates.json',segments)
    print({k:v for k,v in summary.items() if k!='page_states'})
    print(out/'entries.json')
    register_markdown(cfg,model,records,summary,pages=pages)
    return records,summary


def missing_reading(page):
    return {'page_id':page['page_id'],'source':page,'text':'','image_sha256':page['crop_sha256'],
            'transcription_status':'missing','verification_status':'unverified'}



class BodyTextParser(HTMLParser):
    """Readable fallback for CHURRO XML, including truncated XML bodies."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active=False;self.parts=[];self.found=False

    def handle_starttag(self,tag,attrs):
        if tag=='body':self.active=True;self.found=True
        elif self.active and tag=='marginalnote':self.parts.append('\n\nMarginal note: ')
        elif self.active and tag in ('paragraph','heading','dateline'):self.parts.append('\n\n')

    def handle_endtag(self,tag):
        if tag=='body':self.active=False
        elif self.active and tag=='line':self.parts.append('\n')
        elif self.active and tag in ('paragraph','heading','dateline','marginalnote'):self.parts.append('\n\n')

    def handle_data(self,data):
        if self.active and data.strip():self.parts.append(data)


def readable_body(text):
    parser=BodyTextParser();parser.feed(text);parser.close()
    if not parser.found:
        return text.strip() if not re.search(r'<\w+',text) else ''
    # Keep paragraph boundaries, but allow manuscript lines to reflow as prose.
    return '\n\n'.join(' '.join(p.split()) for p in re.split(r'\n\s*\n',''.join(parser.parts)) if p.strip())


def md_text(text):
    return re.sub(r'([\\`*_{}\[\]<>#|])',r'\\\1',str(text))


def register_markdown(cfg,model='churro-8bit',records=None,summary=None,*,pages=None):
    folder=register_folder(cfg);out=folder/'entry-exports'/model
    records=read_json(out/'entries.json') if records is None else records
    summary=read_json(out/'summary.json') if summary is None else summary
    pages=page_readings(folder,model) if pages is None else pages
    readings=[(p['result']['source'],Path(p['path']) if p['path'] else None,p['result']) for p in pages]
    anchors={p['page_id']:f'page-{i:03}' for i,(p,_,_) in enumerate(readings,1)}
    r=cfg['register']
    parts=[f"# {r['municipality']} — {r['record_type'].title()} register, {r['register_year']}",
           f'CHURRO transcription (`{model}`). **Unverified draft; not a certified edition.**',
           f'{summary.get("saved_page_readings",len(readings))} saved page readings; {len(records)} catalogue records, including '+
           f'{sum(bool(r["text"]) for r in records)} assembled drafts and {sum(not r["text"] for r in records)} blank entries.',
           'Catalogue records can refer to the same act. The page section preserves all saved readings, including material not safely assigned to an entry.',
           '[Entry drafts](#entry-drafts) · [All page readings](#all-page-readings)',
           'Blank entry texts remain blank. Page readings are included for review even where XML is malformed or the model stopped early. Recognition errors and uncertain act boundaries remain unresolved.']
    if summary.get('catalogue_coverage')=='partial':
        parts.append('**Partial catalogue:** Entry drafts cover the locally available catalogue records.')
    elif summary.get('catalogue_coverage')=='unavailable':
        parts.append('**Page readings only:** No catalogue records are available for entry assembly.')
    if summary.get('missing_source_scans'):
        parts.append(f'**Scan coverage:** {summary["missing_source_scans"]} known scans have no prepared pages. Entry drafts that cross these gaps are left blank.')
    health=read_json(folder/'register-health.json') if (folder/'register-health.json').exists() else None
    if health:
        counts=health.get('scan_status_counts',{})
        parts.append('**Acquisition audit:** '+md_text(health['status'])+'. '+
                     str(counts.get('validated',0))+' scan(s) passed local content checks; '+str(counts.get('unverifiable',0))+
                     ' could not be revalidated. See [audit details](../../acquisition-audit.json). Saved text does not certify the source image.')
    parts.extend(['## Entry drafts','Entries follow the JSON catalogue order. Dates beside names are dates of the act extracted from the opening transcription, not dates of death. They remain unverified; unclear or missing dates are labeled “date non déterminée”. Each source link opens the archival document; page links jump to the complete saved page reading.'])
    from .entry_dates import entry_date
    for number,row in enumerate(records,1):
        extracted_date=entry_date(row.get('text',''))
        date_label=extracted_date['label'] if extracted_date else 'date non déterminée'
        name=md_text(' '.join((row.get('catalogue_name') or 'Unnamed catalogue record').split()))
        parts.extend([f'<a id="entry-{number:03}"></a>',f'### {number}. {name} — {date_label}',
                      f'**Status:** {row["assembly_status"]} · **Catalogue ID:** `{row["entry_id"]}`',
                      f'[ANOM document]({row["document_url"]}) · [IIIF manifest]({row["manifest_url"]})'])
        refs=row.get('pages') or row.get('catalogue_linked_page_candidates',[])
        links=[]
        for ref in refs:
            anchor=anchors.get(ref['page_id'])
            if anchor:
                label=md_text(ref.get('scan_filename') or ref.get('image_id','scan'))+' — '+md_text(ref.get('side','page'))
                link=f'[{label}](#{anchor})'
                if link not in links:links.append(link)
        if links:parts.append(('Contributing pages: ' if row['text'] else 'Catalogue-linked pages (assignment uncertain): ')+'; '.join(links))
        if row.get('manual_review_findings'):parts.append('**Manual review caution:** '+md_text(str(row['manual_review_findings'])))
        if row['text']:parts.append(md_text(row['text']))
        else:
            parts.append('*Entry transcription left blank.*')
            parts.append('Review reasons: '+', '.join(md_text(reason.replace('_',' ')) for reason in row.get('blank_reasons',[]))+'.')
    parts.extend(['## All page readings',
                  'Physical scan order, left page before right. Text below is recovered from CHURRO’s Body; model-generated descriptive metadata is omitted. Marginal notes are labeled. Line wrapping is reflowed, without correcting wording. These are page readings, not verified act boundaries.'])
    for number,(page,path,result) in enumerate(readings,1):
        filename=page['service_url'].rsplit('/',1)[-1]
        flags=quality_flags(result)
        if path and result.get('output_format','xml')=='xml' and result.get('transcription_status')!='reviewed_nontext':
            try:ET.fromstring(result['text'])
            except ET.ParseError:flags=flags+['Malformed/truncated XML: readable Body text recovered for review; completeness is unknown.']
        parts.extend([f'<a id="page-{number:03}"></a>',f'### Page {number} — {md_text(filename)} — {md_text(page["side"])}',
                      f'[Original scan]({page["source_url"]})'+(f' · [Raw OCR JSON](../../transcriptions/{model}/{path.name})' if path else ' · No saved transcription for this page'),
                      f'Page ID: `{page["page_id"]}`'])
        if flags:parts.append('**Review flags:** '+'; '.join(md_text(f) for f in flags))
        body=readable_body(result['text'])
        if result.get('transcription_status')=='reviewed_nontext':
            body='Reviewed non-text film frame. Transcription intentionally skipped; no model inference performed.'
        parts.append(md_text(body) if body else '*No readable Body recovered. Inspect the raw OCR file.*')
        parts.append('[Back to entry drafts](#entry-drafts) · [Back to page readings](#all-page-readings)')
    target=out/'register.md';atomic_text(target,'\n\n'.join(parts)+'\n')
    print(target)
    from .register_html import register_html
    print(register_html(target))
    return target


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--config',default=str(ROOT/'configs/registers/oran-1837-deaths.yaml'));parser.add_argument('--model',default='churro-8bit')
    parser.add_argument('--markdown-only',action='store_true',help='Render existing entry JSON and saved page readings without rebuilding segmentation')
    args=parser.parse_args()
    if args.markdown_only:register_markdown(settings(args.config),args.model)
    else:export(settings(args.config),args.model)
