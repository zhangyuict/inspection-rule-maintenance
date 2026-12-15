"""Reconstruct four actions from frozen scores with integer losses and no model fitting."""
import argparse
from bisect import bisect_right
from collections import defaultdict
import csv
from hashlib import sha256
from io import StringIO
from itertools import product
import math
from pathlib import Path
from typing import NamedTuple

SOURCES = dict(pcb='industrial/scores.csv', mint='coins/mint.csv', wear='coins/wear.csv',
               guava='grades/cgg_clean.csv', mango='grades/mango.csv',
               guava_rich='grades/cgg_clean_rich.csv', mango_rich='grades/mango_rich.csv')
NAMES = ['old', 'cut', 'tune', 'open']
REF = (10, 100, 1)
GRID = list(product([10, 5, 20, 100], [100, 120], [1, 0, 2]))
count = int.bit_count if hasattr(int, 'bit_count') else lambda mask: bin(mask).count('1')


def csvdata(rows):
    f = StringIO()
    writer = csv.DictWriter(f, list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue().encode()


def read_scores(data):
    """Validate user-supplied CSV before considering any calibration settings."""
    reader = csv.DictReader(StringIO(data.decode('utf-8-sig')))
    names = reader.fieldnames or []
    if len(names) != len(set(names)) or '' in names or not {'id', 'block', 'split'} <= set(names):
        raise ValueError('Expected distinct headers including id, block and split')
    scores = [k for k in names if k.startswith('s_')]
    if not scores or any(len(k.split('_', 2)) != 3 or not all(k.split('_', 2)) for k in scores):
        raise ValueError('Supply scores named s_FAMILY_READOUT')
    rules = {k[4:] for k in names if k.startswith('new_')}
    if not rules or '' in rules or rules != {k[4:] for k in names if k.startswith('old_')}:
        raise ValueError('Supply matching old_RULE and new_RULE columns')
    rows = list(reader)
    ids, blocks = set(), {}
    for line, r in enumerate(rows, start=2):
        if None in r or None in r.values():
            raise ValueError(f'Expected a rectangular table at row {line}')
        if not r['id'].strip() or r['id'] in ids or not r['block'].strip():
            raise ValueError(f'Expected a unique id and a nonempty block at row {line}')
        ids.add(r['id'])
        if r['split'] not in ('cal', 'test') or blocks.setdefault(r['block'], r['split']) != r['split']:
            raise ValueError(f'Expected disjoint cal and test blocks at row {line}')
        for rule in rules:
            pair = (r['old_' + rule], r['new_' + rule])
            if pair not in {('0','0'), ('0','1'), ('1','1')}:
                raise ValueError(f'Expected binary pass labels under a relaxation at row {line}')
        if any(not math.isfinite(float(r[k])) for k in scores):
            raise ValueError(f'Expected finite scores at row {line}')
    if set(blocks.values()) != {'cal', 'test'}:
        raise ValueError('Both cal and test partitions must be nonempty')
    return rows


def partitions(rows, fruit):
    a, b = [[r for r in rows if r['split'] == s] for s in ('cal', 'test')]
    assert len(a) + len(b) == len(rows)
    yield 'original', a, b
    if fruit:
        blocks = defaultdict(list)
        for r in rows:
            blocks[r['block']].append(r)
        for seed in range(25):
            order = sorted(blocks, key=lambda g: sha256(f'grouped-{seed}|{g}'.encode()).digest())
            flat = [r for g in order for r in blocks[g]]
            ends = []
            for g in order[:-1]:
                ends.append((ends[-1] if ends else 0) + len(blocks[g]))
            k = min(ends, key=lambda i: abs(len(flat) - 2 * i))
            yield f'{seed}a', flat[:k], flat[k:]
            yield f'{seed}b', flat[k:], flat[:k]


class Cutoff(NamedTuple):
    name: str
    value: float
    misses: int
    rejects: int

    @property
    def family(self):
        return self.name.split('_')[1]

    def cost(self, price):
        return self.misses * price + 100 * self.rejects

    def label(self):
        return self.name + '@' + repr(self.value)


def midpoint(lo, hi):
    mid = lo + (hi - lo) * 0.5
    if not math.isfinite(mid):
        mid = lo * 0.5 + hi * 0.5
    return mid if mid < hi else lo


class Scores:
    """Bit i denotes record i. Each whole score tie enters in one step."""
    def __init__(self, rows):
        self.n = len(rows)
        self.all = (1 << self.n) - 1
        self.names = sorted(k for k in rows[0] if k.startswith('s_'))
        self.rules = sorted(k[4:] for k in rows[0] if k.startswith('new_'))
        self.failures = {}
        for rule in self.rules:
            original, revised = [typ + '_' + rule for typ in ('old', 'new')]
            assert all(r[original] in '01' and r[revised] in '01' and r[original] <= r[revised]
                       for r in rows)
            self.failures[rule] = tuple(sum(1 << i for i, r in enumerate(rows) if r[k] == '0')
                                        for k in (original, revised))
        self.cuts, self.values, self.prefixes = {}, {}, {}
        for name in self.names:
            groups = defaultdict(int)
            for i, r in enumerate(rows):
                x = float(r[name])
                assert math.isfinite(x)
                groups[x] |= 1 << i
            values = sorted(groups)
            releases = [0]
            for x in values:
                releases.append(releases[-1] | groups[x])
            self.values[name] = values
            self.prefixes[name] = releases
            self.cuts[name] = [-math.inf] + [midpoint(x, y) for x, y in zip(values, values[1:])] + [math.inf]
            assert releases[-1] == self.all
            assert all(bisect_right(values, c) == i for i, c in enumerate(self.cuts[name]))

    def release(self, q):
        return self.prefixes[q.name][bisect_right(self.values[q.name], q.value)]

    def pool(self, failures):
        goods = self.all ^ failures
        return [Cutoff(k, v, count(mask & failures), count(goods & ~mask)) for k in self.names
                for v, mask in zip(self.cuts[k], self.prefixes[k])]


def choose(opts, limit, price, charge=0, old=None):
    def tie(q):
        same = old is None or q.family == old.family
        exact = old is None or q[:2] == old[:2]
        return (q.cost(price) + (0 if same else charge), not exact, not same,
                q.misses, q.name, q.value)
    return min((q for q in opts if q.misses <= limit), key=tie)


def calibrate(cal, rule, settings):
    """Only the calibration partition and pre-existing settings enter selection."""
    old_bad, bad = cal.failures[rule]
    base, pool = cal.pool(old_bad), cal.pool(bad)
    for cap, price, rate in settings:
        old_limit, limit = [cap * count(g) // 100 for g in (old_bad, bad)]
        old = choose(base, old_limit, price)
        cuts = [q for q in pool if q.name == old.name]
        family = [q for q in pool if q.family == old.family]
        cut = choose(cuts, limit, price, old=old)
        tune = choose(family, limit, price, old=old)
        opened = choose(pool, limit, price, rate * cal.n, old)
        switched = opened.family != old.family
        assert switched or opened == tune
        assert cut.cost(price) >= tune.cost(price) >= opened.cost(price) + rate * cal.n * switched
        assert cut.name == old.name and tune.family == old.family
        yield (cap, price, rate), (old, cut, tune, opened), [q for q in family if q.misses <= limit]


def stats(mask, bad, selected, price):
    misses = count(mask & bad & selected)
    rejects = count(selected & ~mask & ~bad)
    return misses, rejects, price * misses + 100 * rejects


def classify(switched, visual, cap, fee, results, constants, include_cut):
    if switched and not visual:
        return 'constant_start'
    if results['open'][0] > cap:
        return 'cap_failed'
    if not switched:
        return 'retained'
    total = results['open'][2] + fee
    if any(fa <= cap and total >= cost for fa, fr, cost in constants):
        return 'constant'
    for k in (['old', 'tune', 'cut'] if include_cut else ['old', 'tune']):
        fa, _, cost = results[k]
        if fa <= cap and total >= cost:
            return k
    return 'gain' if results['tune'][0] <= cap else 'restore'


def evaluate(actions, releases, old_bad, bad, selected, settings):
    cap, price, rate = settings
    n, m = count(selected), count(bad & selected)
    limit = cap * m // 100
    switched = actions[0].family != actions[-1].family
    visual = math.isfinite(actions[0].value)
    fee = rate * n * switched
    out = dict(n=n, M=count(old_bad & selected), m=m, allowed=limit,
               switch=int(switched), visual_start=int(visual), fee_cents=fee)
    revised, original = {}, {}
    for k, mask in releases.items():
        revised[k] = stats(mask, bad, selected, price)
        original[k] = stats(mask, old_bad, selected, price)
        miss, rej, cost = revised[k]
        out.update({k + '_fa': miss, k + '_fr': rej, k + '_loss_cents': cost,
                    k + '_ok': int(miss <= limit)})
    charged = revised['open'][2] + fee
    out['charged_cents'] = charged
    constants = [stats(vec, bad, selected, price) for vec in (0, selected)]
    for add, name in [(False, 'three'), (True, 'four')]:
        out[name] = classify(switched, visual, limit, fee, revised, constants, add)
        out[name + '_win'] = int(out[name] in ('gain', 'restore'))
    assert out['four_win'] <= out['three_win']
    out['maintenance_ok'] = int(any(out[k + '_ok'] for k in NAMES[:3]))
    out['only_open_ok'] = int(out['open_ok'] and not out['maintenance_ok'])
    feasible = [v[2] for k, v in revised.items() if k != 'open' and v[0] <= limit]
    out['best_maintenance_cents'] = min(feasible) if feasible else ''
    out['vs_maintenance_cents'] = min(feasible) - charged if feasible and out['open_ok'] else ''
    assert not out['four_win'] or not feasible or charged < min(feasible)
    # For the same adjacent pair on exactly the same items, count newly passing
    # items released only by the later (u) or only by the earlier (v) action.
    newly_passing = selected & old_bad & ~bad
    for name, prev, nxt in [('threshold', 'old', 'cut'), ('readout', 'cut', 'tune'),
                            ('family', 'tune', 'open')]:
        u = count(newly_passing & releases[nxt] & ~releases[prev])
        v = count(newly_passing & releases[prev] & ~releases[nxt])
        before = original[prev][2] - original[nxt][2]
        change = (price + 100) * (u - v)
        gross = revised[prev][2] - revised[nxt][2]
        assert before + change == gross
        out.update({name + '_u': u, name + '_v': v, name + '_B_cents': before,
                    name + '_D_cents': change, name + '_gross_cents': gross,
                    name + '_net_cents': gross - (fee if nxt == 'open' else 0)})
    out['total_net_cents'] = revised['old'][2] - charged
    assert out['total_net_cents'] == sum(out[k + '_net_cents'] for k in ('threshold', 'readout', 'family'))
    return out


def retain_options(eligible, target, old_bad, tune, challenger, price, fee):
    """Use target release vectors and old failures only, with calibration tie breaks."""
    options = {}
    for q in eligible:
        mask = target[q]
        if mask & old_bad & ~challenger:
            continue
        rank = (-count(mask), q.cost(price), q.misses, q.name, q.value)
        menus = ['family']
        if q.name == tune.name:
            menus.append('score')
            if q == tune:
                menus.append('tune')
        for menu in menus:
            if menu not in options or rank < options[menu][0]:
                options[menu] = (rank, mask, q)
    for menu in ['tune', 'score', 'family']:
        if menu in options:
            _, mask, q = options[menu]
            yield menu, mask, q, 100 * count(mask) + fee >= 100 * count(challenger)
        else:
            assert menu == 'tune'
            yield menu, None, None, False


def hindsight(masks, bad, cap, selected, price):
    return min(cost for miss, _, cost in (stats(V, bad, selected, price) for V in masks) if miss <= cap)


def audit_switch(meta, row, held, actions, eligible, releases, old_bad, bad):
    tune, opened = actions[-2:]
    limit, price, fee = row['allowed'], meta['r_cents'], row['fee_cents']
    op = releases['open']
    P = count(op)
    values = {q: held.release(q) for q in eligible}
    ss = sorted({v for q, v in values.items() if q.name == tune.name}, key=count)
    complete = held.prefixes[tune.name]
    assert 0 in ss and releases['tune'] in ss and set(ss) <= set(complete)
    result = dict(**meta, P=P, fee_cents=fee, open_ok=row['open_ok'],
                  charged_cents=row['charged_cents'], four_win=row['four_win'],
                  family_oracle_cents=row['family_oracle_cents'], beats_family=row['beats_family'])
    for label, candidates in [('', complete), ('grid_', ss)]:
        Kmask = max((v for v in candidates if not v & old_bad & ~op), key=count)
        K = count(Kmask)
        best = hindsight(candidates, bad, limit, held.all, price)
        blocked = int(100 * K + fee >= 100 * P)
        win = int(row['open_ok'] and row['charged_cents'] < best)
        assert not (blocked and win)
        segment = {label + 'K': K, label + 'blocked': blocked,
                   label + 'strict_free': int(K > P), label + 'oracle_cents': best,
                   label + 'observed': win}
        result.update(segment)
        result[label + 'K_misses'] = count(Kmask & bad)
        result[label + 'observed_and_four'] = int(win and row['four_win'])
        result[label + 'K_margin_cents'] = 100 * (K - P) + fee
    assert result['K'] >= result['grid_K'] and result['observed'] <= result['grid_observed']
    assert result['family_oracle_cents'] <= result['oracle_cents'] <= result['grid_oracle_cents']
    assert result['beats_family'] <= result['observed']
    for level, mask, q, stay in retain_options(eligible, values, old_bad, tune, op, price, fee):
        K = count(mask) if q else ''
        decision = mask if stay else op
        misses, _, raw = stats(decision, bad, held.all, price)
        charged = raw if stay else raw + fee
        improvement = row['charged_cents'] - charged
        assert misses <= row['open_fa'] and improvement >= 0
        floor = 100 * (K - P) + fee if stay else ''
        if stay:
            assert improvement >= floor >= 0
        if level == 'score':
            assert result['grid_K'] == K and result['grid_blocked'] == int(stay)
        result.update({level + '_excluded': int(stay), level + '_gain_cents': improvement,
                       level + '_rescued': int(row['open_fa'] > limit >= misses),
                       level + '_vs_tune_cents': row['tune_loss_cents'] - charged if stay else ''})
    assert result['tune_excluded'] <= result['score_excluded'] <= result['family_excluded']
    return result


def block_checks(meta, test, held, actions, masks, old_bad, bad, records):
    blocks = defaultdict(int)
    for i, d in enumerate(test):
        bit = 1 << i
        blocks[d['block']] |= bit
        item = dict(source=meta['source'], rule=meta['rule'], id=d['id'], block=d['block'],
                    old_good=int(not old_bad & bit), new_good=int(not bad & bit),
                    **{k: int(bool(m & bit)) for k, m in masks.items()})
        records['actions'].append(item)
    for name in sorted(blocks):
        res = evaluate(actions, masks, old_bad, bad, held.all ^ blocks[name], REF)
        records['omit'].append(dict(**meta, omit=name, **res))


def rebuild(inputs, study=False):
    records = defaultdict(list)
    for src, rows in inputs:
        grade = study and src.startswith(('guava', 'mango'))
        for split, train, test in partitions(rows, grade):
            assert not {r['block'] for r in train}.intersection(r['block'] for r in test)
            cal = Scores(train)
            settings = GRID if split == 'original' else [REF]
            # All calibration choices for this partition are fixed before any test scoring.
            fitted = {rule: list(calibrate(cal, rule, settings)) for rule in cal.rules}
            held = Scores(test)
            assert held.names == cal.names and held.rules == cal.rules
            for rule in cal.rules:
                old_bad, bad = held.failures[rule]
                ca, cm = [count(v) for v in cal.failures[rule]]
                oracles = {}
                for cond, actions, eligible in fitted[rule]:
                    cap, price, rate = cond
                    old, cut, tune, opened = actions
                    meta = dict(source=src, rule=rule, split=split, cap_pct=cap, r_cents=price,
                                fee_pct=rate, menu='expanded' if src.endswith('_rich') else 'base')
                    masks = {k: held.release(q) for k, q in zip(NAMES, actions)}
                    result = evaluate(actions, masks, old_bad, bad, held.all, cond)
                    row = dict(**meta, ncal=cal.n, cal_M=ca, cal_m=cm,
                               cal_old_cap=ca * cap // 100, cal_cap=cm * cap // 100,
                               **{k: q.label() for k, q in zip(NAMES, actions)}, **result)
                    for k, q in zip(NAMES, actions):
                        charge = rate * cal.n if k == 'open' and row['switch'] else 0
                        row.update({'cal_' + k + '_fa': q.misses, 'cal_' + k + '_fr': q.rejects,
                                    'cal_' + k + '_charged_cents': q.cost(price) + charge})
                    # Calibration old errors above refer to the original rule.
                    # Re-score the unchanged action on the same calibration items under the new rule.
                    fa, fr, loss = stats(cal.release(old), cal.failures[rule][1], cal.all, price)
                    row.update(cal_old_new_fa=fa, cal_old_new_fr=fr, cal_old_new_loss_cents=loss)
                    if fa <= row['cal_cap']:
                        assert cut.cost(price) <= loss
                    oracle_key = (old.family, cap, price)
                    if oracle_key not in oracles:
                        vectors = (v for s in held.names if s.split('_')[1] == old.family
                                   for v in held.prefixes[s])
                        oracles[oracle_key] = hindsight(vectors, bad, row['allowed'], held.all, price)
                    best = oracles[oracle_key]
                    row['family_oracle_cents'] = best
                    row['beats_family'] = int(row['switch'] and row['open_ok'] and row['charged_cents'] < best)
                    if row['maintenance_ok']:
                        assert best <= row['best_maintenance_cents']
                    records['grid' if split == 'original' else 'partitions'].append(row)
                    if row['switch']:
                        records['switches'].append(audit_switch(meta, row, held,
                                                               actions, eligible, masks, old_bad, bad))
                    if cond == REF and split == 'original':
                        records['reference'].append(row)
                        block_checks(meta, test, held, actions, masks, old_bad, bad, records)
    return records


def strata(label, rows):
    for menu in ['all', 'base', 'expanded']:
        subset = [r for r in rows if menu == 'all' or r['menu'] == menu]
        yield dict(panel=label, menu=menu, source='all', rule='all'), subset
    groups = defaultdict(list)
    for r in rows:
        groups[(r['menu'], r['source'], r['rule'])].append(r)
    for (menu, source, rule), members in groups.items():
        yield dict(panel=label, menu=menu, source=source, rule=rule), members


def summarize(records):
    for label in ('reference', 'grid', 'partitions', 'omit'):
        for info, rows in strata(label, records[label]):
            summary = dict(**info, n_rows=len(rows))
            fields = ['switch', 'old_ok', 'cut_ok', 'tune_ok', 'open_ok', 'maintenance_ok',
                      'only_open_ok', 'three_win', 'four_win']
            summary.update({k: sum(r[k] for r in rows) for k in fields})
            summary.update({k: sum(r['four'] == k for r in rows)
                            for k in ['gain', 'restore', 'retained', 'cap_failed', 'constant_start',
                                      'constant', 'old', 'tune', 'cut']})
            assert summary['gain'] + summary['restore'] == summary['four_win']
            summary['restore_cut_ok'] = sum(r['four'] == 'restore' and r['cut_ok'] for r in rows)
            summary['restore_old_ok'] = sum(r['four'] == 'restore' and r['old_ok'] for r in rows)
            summary['restore_none_ok'] = sum(r['four'] == 'restore' and not r['maintenance_ok'] for r in rows)
            summary['changed_by_cut'] = sum(r['three_win'] and not r['four_win'] for r in rows)
            summary['open_cap_fail_switch'] = sum(r['switch'] and not r['open_ok'] for r in rows)
            for k in ['threshold_net_cents', 'readout_net_cents', 'family_net_cents', 'total_net_cents']:
                summary['min_' + k] = min(r[k] for r in rows)
                summary['max_' + k] = max(r[k] for r in rows)
            records['summary'].append(summary)
            if info['source'] == 'all':
                for prev, nxt in zip(NAMES, NAMES[1:]):
                    pair = [r for r in rows if r[prev + '_ok'] and r[nxt + '_ok']]
                    gap = [r[prev + '_loss_cents'] - (r['charged_cents'] if nxt == 'open'
                                                    else r[nxt + '_loss_cents']) for r in pair]
                    left = sum(r[prev + '_ok'] and not r[nxt + '_ok'] for r in rows)
                    right = sum(not r[prev + '_ok'] and r[nxt + '_ok'] for r in rows)
                    records['paired'].append(dict(**info, earlier=prev, later=nxt, n_rows=len(rows),
                        earlier_only=left, later_only=right, neither=len(rows)-left-right-len(pair),
                        both=len(pair), later_cheaper=sum(x > 0 for x in gap),
                        tied=sum(x == 0 for x in gap), later_costlier=sum(x < 0 for x in gap)))
    for label in ('grid', 'partitions'):
        changes = [r for r in records['switches'] if (r['split'] == 'original') == (label == 'grid')]
        for info, rows in strata(label, changes):
            totals = dict(**info, n_switches=len(rows))
            fields = ['open_ok', 'four_win', 'observed', 'observed_and_four', 'beats_family',
                      'blocked', 'strict_free', 'grid_observed', 'grid_observed_and_four',
                      'grid_blocked', 'grid_strict_free', 'tune_excluded', 'score_excluded', 'family_excluded',
                      'tune_rescued', 'score_rescued', 'family_rescued']
            totals.update({k: sum(r[k] for r in rows) for k in fields})
            totals['family_and_four'] = sum(r['four_win'] and r['beats_family'] for r in rows)
            totals['weak_free'] = sum(r['K'] >= r['P'] for r in rows)
            totals['grid_weak_free'] = sum(r['grid_K'] >= r['P'] for r in rows)
            for menu in ['tune', 'score', 'family']:
                totals[menu + '_strict'] = sum(r[menu + '_gain_cents'] > 0 for r in rows)
                totals[menu + '_overlap_gain_cents'] = sum(r[menu + '_gain_cents'] for r in rows)
            records['switch_summary'].append(totals)


def run(path, output_dir, study=False):
    if not __debug__:
        raise RuntimeError('Use Python with assertions enabled')
    digests = {}
    def load():
        paths = SOURCES if study else {'custom': 'scores.csv'}
        for src, name in paths.items():
            data = ((path / name) if study else path).read_bytes()
            digests[name] = sha256(data).hexdigest()
            yield src, read_scores(data)
    records = rebuild(load(), study=study)
    if study:
        summarize(records)
    outputs = {k + '.csv': csvdata(v) for k, v in records.items() if v}
    outputs['inputs.sha256'] = ''.join(f'{v}  {k}\n' for k, v in sorted(digests.items())).encode()
    if study:
        from tables import render
        outputs.update(render(records))
    output_dir.mkdir(parents=True, exist_ok=False)
    for name, content in outputs.items():
        with (output_dir / name).open('xb') as f:
            f.write(content)
    return {k: len(v) for k, v in records.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path, help='One CSV file, or the input root in study mode')
    parser.add_argument('--study', action='store_true', help='Read the seven specified CSVs in order')
    parser.add_argument('--output-dir', required=True, type=Path, help='New output directory')
    args = parser.parse_args()
    for name, count_rows in run(args.path, args.output_dir, args.study).items():
        print(f'{name}.csv  {count_rows} rows')


if __name__ == '__main__':
    main()
