import tempfile
import unittest
from pathlib import Path

from algeria_civil_records.export_entries import page_lines,candidates,is_opening,name_score,export
from algeria_civil_records.utils import read_json, stable_id, write_json, write_jsonl


def page(pid,body):
    return {'path':pid+'.json','sha256':'hash','result':{'page_id':pid,'source':{'image_id':pid},
            'text':'<Document><Metadata><Description>invented court</Description></Metadata><Body>'+body+'</Body></Document>'}}


class EntryDraftTests(unittest.TestCase):
    def test_missing_reading_preserves_gap_instead_of_joining_acts(self):
        from algeria_civil_records.export_entries import missing_reading
        a=page('a','<Paragraph><Line>L’an mil huit cent quarante-six</Line><Line>Devant nous le maire</Line></Paragraph>')
        b={'path':None,'sha256':None,'result':missing_reading({'page_id':'b','image_id':'b','crop_sha256':'fixture'})}
        c=page('c','<Paragraph><Line>continuation after a missing page</Line><Line>lecture et signé</Line></Paragraph>')
        records,states=candidates([a,b,c],{'a','b','c'})
        self.assertTrue(states['b']['malformed'])
        self.assertIn('malformed_or_token_limited_source_page',records[0]['reasons'])
    def test_signature_stays_with_previous_act_and_continuation_joins_next_page(self):
        a=page('a','<MarginalNote><Line>N°1. Alpha</Line></MarginalNote><Paragraph><Line>L’an mil huit cent trente-sept</Line><Line>Devant nous le maire Alpha</Line><Line>lecture et signé</Line></Paragraph><MarginalNote><Line>N°2. Beta</Line></MarginalNote><Paragraph><Line>Signature Alpha</Line><Line>L’an mil huit cent trente-sept</Line><Line>Devant nous le maire Beta</Line></Paragraph>')
        b=page('b','<Paragraph><Line>continuation Beta</Line><Line>lecture et signé Beta</Line></Paragraph>')
        records,states=candidates([a,b],{'a','b'})
        self.assertEqual(len(records),2)
        self.assertIn('Signature Alpha',records[0]['text'])
        self.assertNotIn('Signature Alpha',records[1]['text'])
        self.assertIn('continuation Beta',records[1]['text'])
        self.assertEqual([f['page_id'] for f in records[1]['fragments']],['a','b'])
        self.assertEqual(records[1]['marginal_notes'][0]['text'],'N°2. Beta')
        self.assertNotIn('invented court',records[0]['text'])

    def test_malformed_page_marks_cross_page_candidate(self):
        a=page('a','<Paragraph><Line>L’an mil huit cent trente-sept</Line><Line>Devant nous le maire</Line></Paragraph>')
        b=page('b','<Paragraph>')
        c=page('c','<Paragraph><Line>L’an mil huit cent trente-sept</Line><Line>Devant nous le maire</Line><Line>lecture et signé</Line></Paragraph>')
        records,states=candidates([a,b,c],{'a','b','c'})
        self.assertTrue(states['b']['malformed'])
        self.assertIn('malformed_or_token_limited_source_page',records[0]['reasons'])
        self.assertNotIn('malformed_or_token_limited_source_page',records[1]['reasons'])

    def test_quoted_year_is_not_a_new_civic_act(self):
        p=page('a','<Paragraph><Line>« L’an mil huit cent trente-sept</Line><Line>devant le maire</Line></Paragraph>')
        lines,_=page_lines(p['result']);self.assertFalse(is_opening(lines,0))

    def test_name_alignment_handles_accents_but_not_unrelated_person(self):
        self.assertGreater(name_score('EL KANOUI, MORDKAI','Mordkaï El Kanoui'),.95)
        self.assertLess(name_score('EL KANOUI, MORDKAI','Bartolome Galvez'),.78)


class RegisterReadingTests(unittest.TestCase):
    def test_readable_body_reflows_lines_and_excludes_model_metadata(self):
        from algeria_civil_records.export_entries import readable_body
        text='<Document><Metadata>Invented description</Metadata><Body><Paragraph><Line>First line</Line><Line>second line.</Line></Paragraph><MarginalNote><Line>No 2</Line></MarginalNote></Body></Document>'
        self.assertEqual(readable_body(text),'First line second line.\n\nMarginal note: No 2')
        self.assertNotIn('Invented description',readable_body(text))

    def test_truncated_body_remains_readable(self):
        from algeria_civil_records.export_entries import readable_body
        self.assertEqual(readable_body('<Document><Body><Paragraph><Line>Saved fragment'),'Saved fragment')

    def test_html_sections_keep_entry_and_page_anchors_and_escape_text(self):
        import tempfile
        from pathlib import Path
        from algeria_civil_records.export_entries import md_text
        from algeria_civil_records.register_html import register_html
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'register.md'
            path.write_text('# Register\n\n## Entry drafts\n\n<a id="entry-001"></a>\n\n### Alpha\n\n'+md_text('<script>untrusted</script>')+'\n\n## All page readings\n\n<a id="page-001"></a>\n\n### Page 1\n\nReading')
            result=register_html(path).read_text()
            self.assertIn('<article id="entry-001" data-kind="entries">',result)
            self.assertIn('<article id="page-001" data-kind="pages">',result)
            self.assertIn('id="all-page-readings"',result)
            self.assertNotIn('<script>untrusted</script>',result)
            self.assertEqual(result.count('</article>'),2)
            self.assertIn('<title>Register</title>',result)
            self.assertNotIn('Oran · 1837',result)


class PartialExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = {'data':tmp.name,'register':{'register_id':'fixture','municipality':'Oran',
                                               'register_year':1846,'record_type':'death'},
                    'models':{'churro-8bit':{'repo':'fixture/churro','quantize_bits':8}}}
        self.folder = Path(tmp.name)/'registers/fixture'
        self.out = self.folder/'entry-exports/churro-8bit'

    def add_scan(self, name, body=None):
        service='https://recherche-bases-anom.culture.gouv.fr/iiif/'+name
        scan={'image_id':stable_id(service),'service_url':service,'source_url':service+'/full/max/0/default.jpg'}
        if body is None:
            return scan, None
        source=dict(scan,page_id=name,side='left',crop_sha256=name,sha256=name,crop_box=[0,0,10,10],
                    coordinate_system='fixture')
        reading=page(name,body)['result']
        reading.update(source=source,image_sha256=name)
        write_json(self.folder/'transcriptions/churro-8bit'/f'{name}-fixture.json',reading)
        return scan, source

    def add_catalogue_entry(self, suffix, scan=None):
        row={'ark':'ark--61561-'+suffix,'manifest_url':'https://recherche-bases-anom.culture.gouv.fr/'+suffix}
        if scan:
            manifest={'metadata':[{'label':'Nom principal','value':'Alpha, Alice'}],
                      'sequences':[{'canvases':[{'@id':'canvas-'+suffix,'images':[{'resource':{
                          'service':{'@id':scan['service_url']}}}]}]}]}
            write_json(self.folder/'manifests'/f'{suffix}.json',manifest)
        return row

    def test_skipped_scan_prevents_draft_from_using_following_page(self):
        words=' '.join(f'mot{i}' for i in range(70))
        first,a=self.add_scan('001','<Paragraph><Line>L’an mil huit cent quarante-six</Line>'
                              '<Line>Devant nous le maire Alpha Alice</Line><Line>'+words+'</Line></Paragraph>')
        gap,_=self.add_scan('002')
        last,c=self.add_scan('003','<Paragraph><Line>Continuation of an unrelated entry, lecture et signé</Line></Paragraph>')
        row=self.add_catalogue_entry('aa',first)
        write_jsonl(self.folder/'images.jsonl',[first,gap,last])
        write_jsonl(self.folder/'pages.jsonl',[a,c])
        write_jsonl(self.folder/'catalogue-entries.jsonl',[row])

        rows,summary=export(self.cfg)
        self.assertEqual(summary['missing_source_scans'],1)
        self.assertEqual(rows[0]['text'],'')
        self.assertIn('missing_source_scan',rows[0]['blank_reasons'])
        candidates=read_json(self.out/'segmentation-candidates.json')
        self.assertNotIn('unrelated',candidates[0]['text'])
        self.assertIn('Continuation of an unrelated entry',(self.out/'register.html').read_text())

    def test_partial_catalogue_uses_saved_links_and_keeps_missing_manifest_blank(self):
        scan,source=self.add_scan('001','<Paragraph><Line>Available reading</Line></Paragraph>')
        missing=self.add_catalogue_entry('aa')
        linked=self.add_catalogue_entry('bb',scan)
        write_jsonl(self.folder/'pages.jsonl',[source])
        write_jsonl(self.folder/'catalogue-entries-partial.jsonl',[missing])
        write_jsonl(self.folder/'catalogue-image-links.jsonl',[linked,linked])

        rows,summary=export(self.cfg)
        self.assertEqual(summary['catalogue_coverage'],'partial')
        self.assertEqual(summary['missing_catalogue_manifests'],1)
        self.assertEqual([r['entry_id'] for r in rows],[missing['ark'],linked['ark']])
        self.assertEqual(rows[0]['blank_reasons'],['catalogue_manifest_unavailable'])
        self.assertIn('Available reading',(self.out/'register.html').read_text())

    def test_page_readings_export_without_catalogue(self):
        _,source=self.add_scan('001','<Paragraph><Line>Available reading</Line></Paragraph>')
        write_jsonl(self.folder/'pages.jsonl',[source])
        rows,summary=export(self.cfg)
        self.assertEqual(rows,[])
        self.assertEqual(summary['catalogue_coverage'],'unavailable')
        self.assertEqual(summary['saved_page_readings'],1)
        self.assertIn('Available reading',(self.out/'register.html').read_text())
