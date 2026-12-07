"""Inventory municipal civil-register catalogue links by populated year and record type.

Metadata only: no scan downloads, guessed filenames or per-act enumeration.
"""
import argparse
import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from .download import Client
from .utils import settings, read_json, write_json, write_jsonl, atomic_text, stable_id, digest

SITE='https://recherche-bases-anom.culture.gouv.fr'
FORM=SITE+'/rediffusion/search/search/form:etatcivilanom'
API_HOST='search.rediffusion.anom.ligeo-archives.com'


def catalogue_url(year,record_type,municipality='ORAN'):
    params={'page':1,'size':20,'query[territoire]':'ALGERIE','query[commune]':municipality,
                              'facet[typeacte][0]':record_type,'query[date_integer_range][0]':year,
                              'query[date_integer_range][1]':year}
    if ' ' in municipality:params['facet[commune][0]']=municipality
    return FORM+'?'+urlencode(params)


def exact_count(response,municipality='ORAN',strict_commune=False):
    total=response['total']
    if total['relation']=='eq':return total['value']
    buckets=response['facets']['commune']['buckets']
    if len(buckets)==1 and buckets[0]['key']==municipality:return buckets[0]['count']
    if strict_commune:
        matches=[b for b in buckets if b['key']==municipality]
        if len(matches)==1:return matches[0]['count']
    raise ValueError(f'No exact {municipality} catalogue count available')


def _inventory(cfg,municipality='ORAN'):
    municipality=municipality.upper()
    if municipality not in ('ORAN','TLEMCEN','BLIDA','SIDI BEL ABBES'):raise ValueError('Unsupported municipality')
    label='Sidi Bel Abbès' if municipality=='SIDI BEL ABBES' else municipality.title()
    out=Path(cfg['data'])/'catalogues'/municipality.lower().replace(' ','-');cache=out/'cache';cache.mkdir(parents=True,exist_ok=True)
    client=Client(cfg['request_delay_seconds'],allowed_hosts=['recherche-bases-anom.culture.gouv.fr',API_HOST])
    conf_path=cache/'search-config.json'
    if not conf_path.exists() and municipality!='ORAN':
        existing=Path(cfg['data'])/'catalogues/oran/cache/search-config.json'
        if existing.exists():
            write_json(conf_path,read_json(existing))
            write_json(cache/'config-provenance.json',{'copied_from':str(existing),'sha256':digest(existing),'note':'Shared public ANOM search-form configuration; query responses are municipality-specific.'})
    if conf_path.exists():conf=read_json(conf_path)
    else:
        client.check_robots(FORM)
        with client.request(FORM) as r:source=r.text
        atomic_text(cache/'form.html',source)
        match=re.search(r'window.searchConf\s*=\s*',source)
        if not match:raise ValueError('ANOM search configuration missing')
        conf,_=json.JSONDecoder().raw_decode(source[match.end():]);write_json(conf_path,conf)
    if conf['url']!='https://'+API_HOST:raise ValueError('Unexpected catalogue API host')
    api=conf['url']+'/'+conf['index']
    def fetch(params,endpoint='search'):
        key=stable_id(api,endpoint,params);path=cache/(key+'.json')
        if path.exists():return read_json(path)
        url=api+'/'+endpoint
        with client.request(url,params=params) as r:response=r.json()
        write_json(path,response)
        return response
    scope={'page':1,'size':1,'query[territoire]':'ALGERIE','query[commune]':municipality}
    strict_commune=' ' in municipality
    if strict_commune:scope['facet[commune][0]']=municipality
    def search(a=None,b=None):
        params=dict(scope)
        if a is not None:params.update({'query[date_integer_range][0]':a,'query[date_integer_range][1]':b})
        return fetch(params)
    count_for=lambda response:exact_count(response,municipality,strict_commune)
    all_count=count_for(search())
    date_field=next(f for f in conf['fields'] if f['code']=='date_integer_range')
    low,high=date_field['range_min'],date_field['range_max']
    range_count=count_for(search(low,high))
    if not range_count:raise ValueError(f'No {label} entries inside public form date bounds')
    # Find populated boundaries using the actual public range query, not guessed years.
    left,right=low,high
    while left<right:
        mid=(left+right)//2
        if count_for(search(left,mid)):right=mid
        else:left=mid+1
    first=left
    left,right=first,high
    while left<right:
        mid=(left+right+1)//2
        if count_for(search(mid,right)):left=mid
        else:right=mid-1
    last=left
    print(f'{label}: {all_count} indexed entries; populated date bounds {first}–{last}',flush=True)
    rows=[];years=[]
    def save(complete):
        write_jsonl(out/'catalogue-links.jsonl',rows)
        atomic_text(out/'catalogue-links.txt','\n'.join(f'{r["year"]} | {r["record_type"]} | {r["catalogue_entry_count"]} entries\n{r["catalogue_url"]}' for r in rows)+'\n')
        status={'territory':'ALGERIE','municipality':municipality,'scope':'ANOM civil-register catalogue; year/type query links, not individual scans',
                'complete':complete,'all_years_processed':complete,'form_range_covers_all_reported_entries':range_count==all_count,
                'date_bounds':[first,last],'processed_years':years,'catalogue_entry_count':all_count,'year_type_links':len(rows),
                'source_form':FORM,'api':api,'search_config_sha256':digest(conf_path),'exported_at_utc':datetime.now(timezone.utc).isoformat(),
                'count_note':'Counts are catalogue entries, not distinct scans, acts or physical registers. Multi-year entries can occur in several year queries.'}
        write_json(out/'status.json',status)
        heading=label+' ANOM civil-register catalogue links'
        body=''.join('<tr><td>'+str(r['year'])+'</td><td>'+html.escape(r['record_type'])+'</td><td>'+str(r['catalogue_entry_count'])+'</td><td><a href="'+html.escape(r['catalogue_url'],quote=True)+'">Open ANOM</a></td></tr>' for r in rows)
        atomic_text(out/'catalogue-links.html','<!doctype html><meta charset="utf-8"><title>'+heading+'</title><style>body{font:16px/1.5 system-ui;max-width:1100px;margin:30px auto;padding:15px}table{border-collapse:collapse;width:100%}th,td{padding:7px 12px;text-align:left;border-bottom:1px solid #ddd}thead{position:sticky;top:0;background:white}</style><h1>'+heading+'</h1><p>'+('Complete populated-year inventory' if complete else 'Collection in progress')+f': {len(rows)} year/type links, {first}–{last}. Counts refer to indexed catalogue entries; some entries span several years. This is not a scan image inventory or a list of all ANOM collections mentioning {label}.</p><table><thead><tr><th>Year</th><th>Record type</th><th>Entries</th><th>Catalogue</th></tr></thead><tbody>'+body+'</tbody></table>')
    save(False)
    for year in range(first,last+1):
        response=search(year,year);count=count_for(response)
        buckets=response['facets']['typeacte']['buckets']
        if sum(b['count'] for b in buckets)!=count:
            params=dict(scope,size=1000,**{'query[date_integer_range][0]':year,'query[date_integer_range][1]':year})
            facets=fetch(params,'facet/typeacte')
            if facets.get('next_cursor'):raise ValueError('Type facet truncated; refusing incomplete inventory')
            buckets=facets['buckets']
        if sum(b['count'] for b in buckets)!=count:raise ValueError(f'Type counts do not cover {year}')
        for bucket in sorted(buckets,key=lambda b:b['key']):
            if bucket['count']:
                rows.append({'year':year,'record_type':bucket['key'],'catalogue_entry_count':bucket['count'],
                             'catalogue_url':catalogue_url(year,bucket['key'],municipality),'territory':'ALGERIE','municipality':municipality})
        years.append(year);save(False)
        print(f'{year}: {count} entries, {len(buckets)} types ({year-first+1}/{last-first+1} years)',flush=True)
    save(True);print(f'Inventory: {out/"catalogue-links.html"}',flush=True)


def catalogue_index(data):
    root=Path(data)/'catalogues';items=[]
    for path in sorted(root.glob('*/status.json')):
        status=read_json(path);slug=path.parent.name
        if not (path.parent/'catalogue-links.html').exists():continue
        name='Sidi Bel Abbès' if status['municipality']=='SIDI BEL ABBES' else status['municipality'].title()
        bounds='–'.join(str(n) for n in status.get('date_bounds',[]))
        items.append('<tr><td><a href="'+html.escape(slug)+'/catalogue-links.html">'+html.escape(name)+'</a></td><td>'+bounds+'</td><td>'+str(status.get('year_type_links',0))+'</td><td>'+str(status.get('catalogue_entry_count',0))+'</td><td>'+('Complete snapshot' if status.get('complete') else 'Incomplete')+'</td></tr>')
    atomic_text(root/'index.html','<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ANOM municipal catalogues</title><style>body{font:16px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:20px}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:12px;border-bottom:1px solid #ddd}a{color:#175d8a}</style><h1>ANOM municipal catalogues</h1><p>Year and record-type links in the public civil-register catalogue. Counts refer to indexed entries, not distinct scans or physical registers. Each municipality is a separate dated snapshot; catalogue coverage does not establish image availability or archival completeness.</p><table><thead><tr><th>Municipality</th><th>Populated years</th><th>Year/type links</th><th>Indexed entries</th><th>Collection status</th></tr></thead><tbody>'+''.join(items)+'</tbody></table>')


def inventory(cfg,municipality='ORAN'):
    out=Path(cfg['data'])/'catalogues'/municipality.lower().replace(' ','-')
    status_path=out/'status.json'
    try:
        _inventory(cfg,municipality)
    except Exception as exc:
        previous=read_json(status_path) if status_path.exists() else {}
        write_json(status_path,dict(previous,municipality=municipality,complete=False,all_years_processed=False,
                   error=str(exc),failed_at_utc=datetime.now(timezone.utc).isoformat(),retry='Manual rerun resumes from cached responses; no automatic retries.'))
        raise
    finally:
        catalogue_index(cfg['data'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--config')
    parser.add_argument('--municipality',action='append',choices=['ORAN','TLEMCEN','BLIDA','SIDI BEL ABBES'],help='Repeat for multiple municipalities; defaults to ORAN')
    args=parser.parse_args()
    for municipality in args.municipality or ['ORAN']:inventory(settings(args.config),municipality)
