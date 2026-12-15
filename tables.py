"""Generate compact English tabular fragments. No local paths or package dependencies beyond booktabs."""
COLLECTION = dict(pcb='PCB', mint='Mint', wear='Circulation', guava='Guava', mango='Mango')
GRADES = ['A to AB', 'A to ABC', 'AB to ABC']
ORDERS = dict(pcb=['Keep loss', 'Keep gain'], mint=['Erasure', 'Pressure'],
              wear=['Dirt', 'Oxidation', 'Damage'], guava=GRADES, mango=GRADES)


def number(cents):
    s = f'{abs(cents)//100}.{abs(cents)%100:02d}' if cents % 100 else str(abs(cents)//100)
    return '$-' + s + '$' if cents < 0 else s


def body(headers, rows, align, note):
    assert len(align) == len(headers)
    def line(cells):
        assert len(cells) == len(headers)
        return ' & '.join(map(str, cells)) + r' \\'
    text = ['% ' + note, r'\begingroup', r'\small\setlength{\tabcolsep}{2pt}',
            r'\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}' + align + '@{}}',
            r'\toprule', line(headers), r'\midrule']
    for row in rows:
        if isinstance(row, str):
            text += [r'\midrule', r'\multicolumn{' + str(len(headers)) + r'}{@{}l}{\emph{' + row + r'}} \\']
        else:
            text.append(line(row))
    text += [r'\bottomrule', r'\end{tabular*}%', r'\endgroup%']
    return ('\n'.join(text) + '\n').encode()


def render(records):
    four, changes, robustness, series, grouped = [], [], [], [], []
    last = None
    for row in records['reference']:
        src, rule = row['source'], row['rule']
        name = src.split('_')[0]
        if src != last and src == 'guava_rich':
            four.append('Expanded grade readouts on the same items')
        item = COLLECTION[name] if src != last else ''
        last = src
        cells = []
        for k in ('old', 'cut', 'tune', 'open'):
            cost = row['charged_cents'] if k == 'open' else row[k + '_loss_cents']
            cells.append(number(cost) + '/' + str(row[k + '_fa']))
        four.append([item, ORDERS[name]['abc'.index(rule)], row['n'], row['m'], row['allowed'],
                     *cells, row['open'].split('_')[1].replace('DINO', 'DINOv2') if row['switch'] else '--'])
        if row['menu'] == 'base' and row['switch']:
            case = COLLECTION[name] + ' ' + rule
            changes.append([case] + [number(row[k + '_cents']) for k in
                ['threshold_net', 'readout_net', 'family_B', 'family_D', 'fee', 'family_net', 'total_net']]
                + ['Yes' if row['open_ok'] else 'No'])
            sub = next(d for d in records['summary'] if d['panel']=='omit'
                       and d['source']==src and d['rule']==rule)
            robustness.append([case] + [sub[k] for k in
                ['n_rows', 'old_ok', 'cut_ok', 'tune_ok', 'open_ok', 'four_win']] +
                [number(sub['min_family_net_cents']), number(sub['max_family_net_cents'])])
    for d in records['summary']:
        panel = d['panel']
        if panel == 'omit' or d['menu'] == 'all':
            continue
        if d['source'] == 'all':
            label = {'reference':'Reference', 'grid':'Grid', 'partitions':'Regrouped'}[panel]
            series.append([label, d['menu'].capitalize()] + [d[k] for k in
                ['n_rows','old_ok','cut_ok','tune_ok','open_ok','switch','gain','restore']])
        elif panel == 'partitions':
            case = COLLECTION[d['source'].split('_')[0]] + ' ' + d['rule']
            grouped.append([case, d['menu'].capitalize()] + [d[k] for k in
                ['old_ok','cut_ok','tune_ok','open_ok','switch','gain','restore']])
    return {
        'four_actions.tex': body(
            ['Set','Order','$n$','$m$','Cap','Old','Cut','Tune','Open','Switch'],
            four, 'llrrrrrrrl', 'Charged loss/misses at the reference setting. Switch gives the new family.'),
        'decomposition.tex': body(
            ['Case','Cut','Readout','$B$','$D$','Fee','Switch','Total','Pass'],
            changes, 'lrrrrrrrl', 'Adjacent savings, with Switch = B + D - Fee. Pass tests Open compliance.'),
        'omissions.tex': body(
            ['Case','Blocks','Old','Cut','Tune','Open','Wins','Min','Max'],
            robustness, 'lrrrrrrrr', 'Feasible counts and charged Tune minus Open extremes over all block omissions.'),
        'comparisons.tex': body(
            ['Panel','Menu','Rows','Old','Cut','Tune','Open','Switch','Gain','Restore'],
            series, 'llrrrrrrrr', 'Feasible counts and switch outcomes. The grid contains the reference rows.'),
        'regrouped.tex': body(
            ['Case','Menu','Old','Cut','Tune','Open','Switch','Gain','Restore'],
            grouped, 'llrrrrrrr', 'Feasible counts and switch outcomes in 50 overlapping partitions per row.')
    }
