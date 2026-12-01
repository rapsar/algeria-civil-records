import unittest
from urllib.parse import urlparse,parse_qs
from algeria_civil_records.catalogue import catalogue_url,exact_count


class CatalogueTests(unittest.TestCase):
    def test_link_keeps_exact_type_and_single_year_range(self):
        query=parse_qs(urlparse(catalogue_url(1837,'Décès')).query)
        self.assertEqual(query['facet[typeacte][0]'],['Décès'])
        self.assertEqual(query['query[date_integer_range][0]'],['1837'])
        self.assertEqual(query['query[date_integer_range][1]'],['1837'])
        self.assertEqual(query['query[commune]'],['ORAN'])

    def test_lower_bound_total_is_not_reported_as_exact(self):
        response={'total':{'value':10000,'relation':'gte'},'facets':{'commune':{'buckets':[{'key':'ORAN','count':194239}]}}}
        self.assertEqual(exact_count(response),194239)
        response['facets']['commune']['buckets'].append({'key':'OTHER','count':50})
        with self.assertRaises(ValueError):exact_count(response)

    def test_other_municipalities_do_not_leak_oran_filters(self):
        for name in ['TLEMCEN','BLIDA','SIDI BEL ABBES']:
            query=parse_qs(urlparse(catalogue_url(1850,'Décès',name)).query)
            self.assertEqual(query['query[commune]'],[name])
            response={'total':{'value':10000,'relation':'gte'},'facets':{'commune':{'buckets':[{'key':name,'count':12345}]}}}
            self.assertEqual(exact_count(response,name),12345)
            with self.assertRaises(ValueError):exact_count(response,'ORAN')

    def test_city_inventory_is_separate_and_resumes_from_cache(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from algeria_civil_records.catalogue import inventory,API_HOST
        from algeria_civil_records.utils import write_json,read_json,read_jsonl
        for town,slug in [('BLIDA','blida'),('SIDI BEL ABBES','sidi-bel-abbes')]:
            with self.subTest(town=town),tempfile.TemporaryDirectory() as temp:
                root=Path(temp);out=root/'catalogues'/slug
                write_json(out/'cache/search-config.json',{'url':'https://'+API_HOST,'index':'test','fields':[{'code':'date_integer_range','range_min':1850,'range_max':1851}]})
                class Response:
                    def __init__(self,count):self.count=count
                    def __enter__(self):return self
                    def __exit__(self,*args):pass
                    def json(self):return {'total':{'value':self.count,'relation':'eq'},'facets':{'commune':{'buckets':[{'key':town,'count':self.count}]},'typeacte':{'buckets':[{'key':'Décès','count':self.count}]}}}
                def request(url,params):
                    self.assertEqual(params['query[commune]'],town)
                    a=params.get('query[date_integer_range][0]',1850);b=params.get('query[date_integer_range][1]',1851)
                    return Response(sum({1850:3,1851:1}[year] for year in range(a,b+1)))
                cfg={'data':temp,'request_delay_seconds':5}
                with patch('algeria_civil_records.catalogue.Client') as client:
                    client.return_value.request.side_effect=request
                    inventory(cfg,town)
                    self.assertTrue(read_json(out/'status.json')['complete'])
                    self.assertEqual(read_json(out/'status.json')['processed_years'],[1850,1851])
                    self.assertEqual(len(read_jsonl(out/'catalogue-links.jsonl')),2)
                    client.return_value.request.reset_mock()
                    inventory(cfg,town)
                    client.return_value.request.assert_not_called()
                self.assertFalse((root/'catalogues/oran').exists())

    def test_multiword_municipality_requires_exact_commune_facet(self):
        query=parse_qs(urlparse(catalogue_url(1850,'Décès','SIDI BEL ABBES')).query)
        self.assertEqual(query['facet[commune][0]'],['SIDI BEL ABBES'])
        response={'total':{'value':10000,'relation':'gte'},'facets':{'commune':{'buckets':[{'key':'SIDI CHAMI','count':2391},{'key':'SIDI BEL ABBES','count':59891}]}}}
        with self.assertRaises(ValueError):exact_count(response,'SIDI BEL ABBES')
        self.assertEqual(exact_count(response,'SIDI BEL ABBES',strict_commune=True),59891)
