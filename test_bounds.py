"""Purely synthetic tests of the cost screens. No files or network needed."""
import itertools
import unittest

from bounds import ceilings, retention


def subsets(items):
    for size in range(len(items) + 1):
        for group in itertools.combinations(items, size):
            yield set(group)


def loss(universe, failures, released, w, d):
    return w * len(failures & released) + d * len(universe - failures - released)


class BoundsTest(unittest.TestCase):
    def test_no_revised_inputs(self):
        result = retention({0, 3}, {0, 1, 2}, [{0, 1, 2, 3}, {0, 2}, {1, 2}], 100)
        self.assertEqual((result.position, result.released), (1, 2))
        self.assertEqual(result.saving_floor, 0)
        self.assertTrue(result.block_switch)
        self.assertFalse(retention({0, 3}, {0, 1, 2}, [{1, 2}], 99).block_switch)
        absent = retention({0}, set(), [{0}], 1000)
        self.assertIsNone(absent.position)
        self.assertFalse(absent.block_switch)

    def test_inclusion_guarantee(self):
        items = {0, 1, 2}
        menu = [set(), {0, 1}, {1, 2}, {1}]
        for old, proposed in itertools.product(subsets(items), repeat=2):
            witness = retention(old, proposed, menu, 13, reject_cost=17)
            chosen = menu[witness.position]
            self.assertEqual(witness.released, max(len(u) for u in menu if u & old <= proposed))
            for failures in subsets(old):
                self.assertLessEqual(len(chosen & failures), len(proposed & failures))
                saved = (loss(items, failures, proposed, 23, 17) + 13
                         - loss(items, failures, chosen, 23, 17))
                self.assertGreaterEqual(saved, witness.saving_floor)

    def test_strict_gap_and_two_prefixes(self):
        result = ceilings([1, 2, 3, 4], {0, 2, 3}, {2}, 2, 1)
        self.assertEqual((result.separate, result.shared), (100, 0))
        self.assertEqual(result.curve, ((0, 0), (1, -100)))
        self.assertEqual(len(result.certificate), 2)
        self.assertFalse(result.possible(0))
        shorter = ceilings([1, 2, 3, 4], {0, 2, 3}, {2}, 2, 1, prefix_sizes=[0, 2])
        self.assertTrue(shorter.possible(99))
        self.assertFalse(shorter.possible(100))

    def test_bad_inputs(self):
        for args in [
            ([0], {1}, set(), 1, 1), ([0], {0}, set(), 2, 1),
            ([0], {0}, set(), 1, 2), ([float("nan")], set(), set(), 0, 0)
        ]:
            with self.assertRaises(ValueError):
                ceilings(*args)
        for sizes in [[1], [0, 1], [0, 4]]:
            with self.assertRaises(ValueError):
                ceilings([1, 1], set(), set(), 0, 0, prefix_sizes=sizes)
        with self.assertRaises(ValueError):
            retention(set(), set(), [], 1.5)

    def test_brute_force(self):
        # Every weak order up to renaming the items, for n <= 3. The unordered
        # input below also checks that original indices survive sorting.
        rankings = [[], [0], [0, 0], [1, 0], [1, 1, 1],
                    [1, 0, 0], [1, 0, 1], [2, 0, 1]]
        for scores in rankings:
            items = set(range(len(scores)))
            cuts = [set()] + [{j for j in items if scores[j] <= t} for t in sorted(set(scores))]
            for old, prop in itertools.product(subsets(items), repeat=2):
                for m in range(len(old) + 1):
                    for a in range(m + 1):
                        for w, d in [(100, 100), (19, 3), (2, 7)]:
                            got = ceilings(scores, old, prop, m, a, miss_cost=w, reject_cost=d)
                            table, curve = [], {}
                            for left in subsets(old):
                                h = len(left & prop)
                                if len(left) != m or h > a:
                                    continue
                                cost = loss(items, left, prop, w, d)
                                row = {len(u): loss(items, left, u, w, d) - cost
                                       if len(u & left) <= a else float("inf") for u in cuts}
                                table.append(row)
                                curve[h] = max(curve.get(h, -float("inf")), min(row.values()))
                            self.assertEqual(dict(got.curve), curve)
                            if not table:
                                self.assertIsNone(got.shared)
                                self.assertIsNone(got.separate)
                                self.assertFalse(got.possible(0))
                                self.assertEqual(got.certificate, ())
                                continue
                            relaxed = min(max(row[len(u)] for row in table) for u in cuts)
                            self.assertEqual(relaxed, got.separate)
                            self.assertEqual(max(curve.values()), got.shared)
                            self.assertIn(len(got.certificate), (1, 2))
                            supported = max(min(row[i] for i in got.certificate) for row in table)
                            self.assertEqual(supported, got.shared)


if __name__ == "__main__":
    unittest.main()
