import unittest
from algeria_civil_records.split_spreads import group_lines


class SpreadGroupingTests(unittest.TestCase):
    def test_short_margin_notes_do_not_move_body_anchors(self):
        def line(x0,x1): return {'box':[x0,100,x1,150]}
        lines=[line(1000,2000),line(1050,2050),line(2600,3600),line(2650,3650),
               line(650,850),line(2300,2500)]
        groups,centers,boundary=group_lines(lines,4300)
        self.assertEqual([len(g) for g in groups],[3,3])
        self.assertIn(lines[-1],groups[1])
        self.assertEqual(centers,[1525,3125])
        self.assertEqual(boundary,2325)

    def test_refuses_single_text_column(self):
        with self.assertRaises(ValueError):
            group_lines([{'box':[1000,0,2000,50]},{'box':[1050,80,2050,130]}],4300)
