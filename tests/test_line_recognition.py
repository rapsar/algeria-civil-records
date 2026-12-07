import unittest
from algeria_civil_records.ctc import greedy_ctc


class CTCDecodingTests(unittest.TestCase):
    def test_blank_separates_repeated_letters(self):
        symbols={0:'<ctc>',1:'l',2:'e',3:'<space>'}
        self.assertEqual(greedy_ctc([0,2,2,1,1,0,1,3,3,2,0],symbols),'ell e')

    def test_blank_only_line_stays_empty(self):
        self.assertEqual(greedy_ctc([0,0,0],{0:'<ctc>'}),'')
