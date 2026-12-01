from .utils import register_folder,ROOT
from .utils import register_folder
"""Find one scan and yield it for OCR before looking for the next scan."""
import html
import re
from pathlib import Path
from urllib.parse import urlencode
from .utils import read_json, read_jsonl, write_json, write_jsonl


class IncrementalDiscovery:
    def __init__(self, cfg, runner):
        self.cfg, self.runner = cfg, runner
        self.folder = register_folder(cfg)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.images = read_jsonl(self.folder/'images.jsonl') if (self.folder/'images.jsonl').exists() else []
        self.client = runner.Client(cfg['request_delay_seconds'], data=cfg['data'], allowed_hosts=[
            'recherche-bases-anom.culture.gouv.fr', 'archives.rediffusion.anom.ligeo-archives.com', runner.API_HOST])
        self.metadata = dict(cfg['register'], image_count=len(self.images),
            scope='all canvases from all matching catalogue entries',
            catalogue_manifest_discovery_complete=False, physical_register_completeness_verified=False)
        self.save(False)

    def save(self, complete):
        self.metadata.update(image_count=len(self.images), catalogue_manifest_discovery_complete=complete)
        write_jsonl(self.folder/'images.jsonl', self.images)
        write_json(self.folder/'metadata.json', self.metadata)
        write_json(self.folder/'discovery-progress.json', {'phase':'incremental', 'complete':complete,
            'distinct_scans':len(self.images), 'note':'Scans processed as they are found; total unknown until discovery finishes'})

    def entries(self):
        cached=self.folder/'catalogue-entries.jsonl'
        if cached.exists():
            yield from read_jsonl(cached)
            return
        cfg=self.cfg; r=cfg['register']
        conf=read_json(ROOT/'catalogues/anom-search-config.json')
        if conf['url']!='https://'+self.runner.API_HOST:raise ValueError('Unexpected catalogue API host')
        page=1;size=self.runner.CATALOGUE_PAGE_SIZE;total=None;entries=[];seen=set()
        record_type={'death':'Décès','birth':'Naissance','marriage':'Mariage'}[r['record_type']]
        while total is None or len(entries)<total:
            params={'page':page,'size':size,'query[territoire]':'ALGERIE','query[commune]':r['municipality'].upper(),
                'facet[typeacte][0]':record_type,'query[date_integer_range][0]':r['register_year'],
                'query[date_integer_range][1]':r['register_year']}
            cache=self.folder/'catalogue'/f'page-{page}-size-{size}.json'
            if cache.exists():result=read_json(cache)
            else:
                with self.client.request(conf['url']+'/'+conf['index']+'/search?'+urlencode(params)) as response:result=response.json()
                write_json(cache,result)
            if result['total']['relation']!='eq':raise ValueError('Exact catalogue count required')
            count=result['total']['value']
            if total is None:
                total=count
                if r.get('catalogue_entries_observed') is not None and total!=r['catalogue_entries_observed']:raise ValueError('Catalogue count changed; inspect before continuing')
            if count!=total or int(result['page'])!=page or int(result['size'])!=size or not result['hits']:
                raise ValueError('Unexpected catalogue pagination')
            for hit in result['hits']:
                body=hit['body']
                for key,expected in [('territoire','ALGERIE'),('commune',r['municipality'].upper()),('typeacte',record_type),('date_text',str(r['register_year']))]:
                    values=[html.unescape(re.sub('<[^>]*>','',str(v))).strip() for v in body[key]]
                    if values!=[expected]:raise ValueError('Catalogue entry outside requested register')
                ark=body['ark'][0]
                if not re.fullmatch(r'ark--61561-[0-9a-f]+',ark) or ark in seen:raise ValueError('Unexpected or duplicate ARK')
                seen.add(ark);entry={'ark':ark,'manifest_url':f'{self.runner.BASE}/rediffusion/search/manifest/{ark}/manifest'}
                entries.append(entry)
                yield entry
            write_jsonl(self.folder/'catalogue-entries-partial.jsonl',entries)
            page+=1
        if len(entries)!=total:raise ValueError('Catalogue result count mismatch')
        write_jsonl(cached,entries)

    def __iter__(self):
        seen={row['image_id'] for row in self.images}
        # Resume already discovered scans before fetching any more entry links.
        yield from list(self.images)
        links=read_jsonl(self.folder/'catalogue-image-links.jsonl') if (self.folder/'catalogue-image-links.jsonl').exists() else []
        link_keys={(x['ark'],x['canvas_id'],x['image_id']) for x in links}
        failures=False
        for entry in self.entries():
            url=entry['manifest_url']
            try:
                manifest=self.client.json(url,self.folder/'manifests'/f'{entry["ark"].removeprefix("ark--61561-")}.json')
            except Exception as exc:
                failures=True
                self.runner.log_failure(self.cfg['data'],url,exc,{'stage':'incremental_discovery'},open_circuit=False)
                print(f'Entry link unavailable; skipping: {url}: {exc}',flush=True)
                continue
            if manifest.get('@id')!=url:raise ValueError('Manifest URL mismatch')
            for row in self.runner.manifest_images(manifest,self.cfg['register']):
                key=(entry['ark'],row['canvas_id'],row['image_id'])
                if key not in link_keys:
                    links.append({'ark':entry['ark'],'canvas_id':row['canvas_id'],'image_id':row['image_id'],'manifest_url':url})
                    link_keys.add(key);write_jsonl(self.folder/'catalogue-image-links.jsonl',links)
                if row['image_id'] in seen:continue
                seen.add(row['image_id']);row.update(source_url=None,image_metadata_status='deferred')
                self.images.append(row);self.save(False)
                yield row
        self.save(not failures)
