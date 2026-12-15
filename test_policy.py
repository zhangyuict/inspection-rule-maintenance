"""Isolated tests with synthetic data only."""
import csv
from pathlib import Path
import tempfile
import unittest

import policy

EXAMPLE = Path(__file__).with_name('example.csv')


class TestPolicy(unittest.TestCase):
    def setUp(self):
        self.data = EXAMPLE.read_bytes()
        self.rows = policy.read_scores(self.data)

    def evaluate(self):
        records = policy.rebuild([('toy', self.rows)])
        self.assertEqual(24, len(records['grid']))
        self.assertEqual(1, len(records['reference']))
        return records['reference'][0]

    def test_actions_and_attribution(self):
        r = self.evaluate()
        self.assertEqual([r[k] for k in policy.NAMES],
                         ['s_A_base@1.5','s_A_base@2.5','s_A_alt@3.5','s_B_base@4.5'])
        self.assertEqual([r[k + '_loss_cents'] for k in policy.NAMES], [300,200,100,0])
        self.assertEqual([r[k + '_net_cents'] for k in ('threshold','readout','family')],
                         [100,100,92])
        self.assertEqual((r['four'], r['charged_cents'], r['total_net_cents']), ('gain',8,292))
        self.assertEqual((r['family_B_cents'], r['family_D_cents']), (-100,200))

    def test_heldout_data_do_not_select(self):
        initial = self.evaluate()
        self.rows[-1]['s_B_base'] = '2.5'
        self.rows[-2]['new_demo'] = '1'
        changed = self.evaluate()
        self.assertEqual([initial[k] for k in policy.NAMES], [changed[k] for k in policy.NAMES])
        self.assertEqual((changed['four'], changed['open_fa']), ('cap_failed',1))

    def test_score_ties_are_indivisible(self):
        for r in self.rows:
            r['s_A_base'] = '4'
        s = policy.Scores(self.rows)
        self.assertEqual(s.prefixes['s_A_base'], [0,s.all])
        self.assertEqual(len(s.cuts['s_A_base']), 2)

    def test_fee_tie_keeps_family(self):
        old = policy.Cutoff('s_A_base', 1., 0, 2)
        other = policy.Cutoff('s_B_base', 1., 0, 1)
        self.assertEqual(policy.choose([other,old], 0, 100, 100, old), old)
        self.assertEqual(policy.choose([other,old], 0, 100, 99, old), other)

    def test_constant_and_no_switch(self):
        for r in self.rows:
            for k in ('s_A_base','s_A_alt','s_B_base'):
                r[k] = '1'
        ref = self.evaluate()
        self.assertEqual((ref['visual_start'],ref['switch'],ref['four_win']), (0,0,0))

    def test_invalid_inputs(self):
        for old, new in [(b'test1,v',b'test1,x'), (b'cal2,x',b'cal1,x'),
                         (b'cal,1,1',b'cal,1,0'), (b'cal,1,1',b'cal,,1'),
                         (b'0.2,1.1',b'NaN,1.1'), (b's_A_base',b's_A_alt')]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                policy.read_scores(self.data.replace(old, new))

    def test_omissions_and_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'out'
            n = policy.run(EXAMPLE, out)
            self.assertEqual((n['reference'], n['actions'], n['omit']), (1,8,2))
            with (out/'omit.csv').open(newline='') as f:
                for row in csv.DictReader(f):
                    self.assertEqual((row['n'],row['fee_cents']), ('4','4'))
            with self.assertRaises(FileExistsError):
                policy.run(EXAMPLE, out)


if __name__ == '__main__':
    unittest.main()
