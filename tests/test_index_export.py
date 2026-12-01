import unittest

from algeria_civil_records.index_export import parse_readings


class IndexExportTests(unittest.TestCase):
    def test_ditto_expansion_does_not_cross_image_boundaries(self):
        rows = parse_readings('@page 1\n1|Alpha Jean|2 3\n2|Beta Marie|5 =\n@page 2\n3|Gamma Pierre|6 =')
        self.assertEqual(rows[1]['act_date'], '1849-03-05')
        self.assertIsNone(rows[2]['act_date'])
        self.assertIn('act_date_month', rows[2]['uncertain_fields'])

    def test_unclear_month_propagates_until_explicit_month(self):
        rows = parse_readings('@page 1\n1|Alpha Jean|2 ?\n2|Beta Marie|5 =\n3|Gamma Pierre|6 4')
        self.assertIsNone(rows[0]['act_date'])
        self.assertIsNone(rows[1]['act_date'])
        self.assertEqual(rows[2]['act_date'], '1849-04-06')

    def test_uncertain_readings_and_invalid_date_are_not_silently_repaired(self):
        row = parse_readings('@page 1\n12?|[Alpha?] Jean|31 6')[0]
        self.assertIsNone(row['name'])
        self.assertIsNone(row['act_number'])
        self.assertIsNone(row['act_date'])
        self.assertEqual(row['name_reading'], '[Alpha?] Jean')
        self.assertEqual(row['date_components']['day'], 31)
        self.assertIn('invalid_calendar_date_reading', row['uncertain_fields'])
