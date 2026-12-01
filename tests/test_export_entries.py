import unittest
from algeria_civil_records.export_entries import page_lines,candidates,is_opening,name_score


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
