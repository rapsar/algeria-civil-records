import unittest
from algeria_civil_records.entry_dates import entry_date


class EntryDateTests(unittest.TestCase):
    def test_later_register_years_come_from_text(self):
        self.assertEqual(entry_date("L'an mil huit cent quarante-six, le trois janvier devant nous")['iso'],'1846-01-03')
        self.assertEqual(entry_date("L'an 1847, le vingt-deux février devant nous")['iso'],'1847-02-22')
        self.assertIsNone(entry_date("L'an mil huit cent quatorze six, le trois janvier devant nous"))
    def test_explicit_opening_date_and_broken_month(self):
        result=entry_date("L'an mil huit cent trente-sept, le vingt-et-un Jan-\nvier, devant nous, décédé le vingt janvier.")
        self.assertEqual(result['iso'],'1837-01-21')
        self.assertEqual(result['label'],'21 janvier 1837')
        self.assertEqual(result['date_type'],'act_date')

    def test_does_not_promote_later_death_date(self):
        self.assertIsNone(entry_date("L'an mil huit cent trente-sept, devant nous le maire, décédé le trois avril."))

    def test_missing_or_garbled_year_and_blank_text_stay_unresolved(self):
        for text in ['', 'Le cinq janvier, devant nous', "L'an mil neuf huit cent trente-sept, le cinq janvier, devant nous"]:
            self.assertIsNone(entry_date(text))

    def test_invalid_calendar_date_is_not_repaired(self):
        self.assertIsNone(entry_date("L'an mil huit cent trente-sept le vingt-neuf février devant nous"))
