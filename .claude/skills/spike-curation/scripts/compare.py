"""LLM curation against Kevin's on one session and sort, by original Kilosort unit: label confusion, good agreement,
merge decisions per listed group/pair, and every disagreement with the evidence and the agents' reason:
compare.py SORT REFERENCE CURATION FOLDER (REFERENCE and CURATION are curations of SORT, a person's and the agents'; FOLDER the agents' results)."""
import glob
import json
import sys

import numpy as np
import pandas as pd

from pixelbat.curation.state import current_state, duplicate_window, not_duplicate, not_undone, read_log

sort, reference, curation, folder = sys.argv[1:5]
ids = pd.read_csv(f'{sort}/curation/cache/units.csv', index_col='cluster_id').index
spike_times = np.load(f'{sort}/spike_times.npy').ravel()
spike_clusters = np.load(f'{sort}/spike_clusters.npy').ravel()
order = np.argsort(spike_clusters, kind='stable')
samples = dict(zip(ids.tolist(), np.split(spike_times[order].astype(np.int64), np.searchsorted(spike_clusters[order], ids.to_numpy())[1:])))
window = duplicate_window(sort)


def spikes(parts):
    """Spikes of the unit made of original units, duplicates dropped as the tool does."""
    together = np.sort(np.concatenate([samples[m] for m in parts]))
    return len(together) if len(parts) == 1 else int(not_duplicate(together, window).sum())


def markdown(table):
    """A count table as markdown."""
    head = [f'{table.index.name} \\ {table.columns.name}'] + [str(c) for c in table.columns]
    rows = [[str(i)] + [str(v) for v in row] for i, row in zip(table.index, table.to_numpy())]
    return '\n'.join('| ' + ' | '.join(r) + ' |' for r in [head, ['---'] * len(head)] + rows)


def by_original(log):
    """Label and current unit of every original unit."""
    open(log).close()
    members, labels, _, _, _, _ = current_state(ids, not_undone(read_log(log)))
    # A unit under 500 spikes without a label is few, as the tool labels it
    labels = {u: labels.get(u, 'few' if spikes(parts) < 500 else None) for u, parts in members.items()}
    labels = {u: label for u, label in labels.items() if label is not None}
    home = {m: u for u, parts in members.items() for m in parts}
    return {m: (labels.get(home[m], 'none'), home[m]) for m in ids}, members


kevin, kevin_members = by_original(f'{sort}/curation/logs/{reference}.jsonl')
llm, llm_members = by_original(f'{sort}/curation/logs/{curation}.jsonl')

# Reasons and evidence of every item the LLM decided, over all passes
final, items, blocks, single = {}, {}, {}, {}
for pass_folder in sorted(glob.glob(f'{folder}/pass*')):
    evidence = json.load(open(f'{pass_folder}/evidence.json'))
    for item in evidence['items']:
        item['originals'] = sorted(m for u in item['units'] for m in evidence['units'][str(u)]['members'])
        items[f'{pass_folder[-5:]}:{item["item"]}'] = item
    for item, d in json.load(open(f'{pass_folder}/final.json')).items():
        final[f'{pass_folder[-5:]}:{item}'] = d
    for item in evidence['items']:
        blocks[f'{pass_folder[-5:]}:{item["item"]}'] = item['text'].rstrip('\n')
    for unit, line in evidence['lines'].items():
        single.setdefault(int(unit), line)
why_unit = {}
for key, d in final.items():
    for unit_key, label in d['labels'].items():
        for u in unit_key.split('+'):
            why_unit[int(u)] = d['why']

lines = [f'### {folder}', '']
# Label confusion by original unit
confusion = pd.crosstab(pd.Series({m: kevin[m][0] for m in ids}, name='Kevin'), pd.Series({m: llm[m][0] for m in ids}, name='LLM'))
lines += ['Label confusion (rows Kevin, columns LLM; original Kilosort units):', '', markdown(confusion), '']
good_k = pd.Series({m: kevin[m][0] == 'good' for m in ids})
good_l = pd.Series({m: llm[m][0] == 'good' for m in ids})
lines += [f'Good vs not good: agree on {(good_k == good_l).sum()}/{len(ids)} original units ({(good_k == good_l).mean():.1%}); '
          f'Kevin good {good_k.sum()}, LLM good {good_l.sum()}, both good {(good_k & good_l).sum()}; '
          f'Cohen kappa {((good_k == good_l).mean() - (good_k.mean() * good_l.mean() + (1 - good_k.mean()) * (1 - good_l.mean()))) / (1 - (good_k.mean() * good_l.mean() + (1 - good_k.mean()) * (1 - good_l.mean()))):.3f}.', '']
# Current units as each curator left them (labels per final unit)
lines += [f'Final units: Kevin {len(kevin_members)} ({sum(1 for u in kevin_members if len(kevin_members[u]) > 1)} merged), '
          f'LLM {len(llm_members)} ({sum(1 for u in llm_members if len(llm_members[u]) > 1)} merged).', '']

# Merge decisions per listed group/pair: the partition of its original units by each curator
merge_rows = []
for key, item in items.items():
    originals = item['originals']
    partition_k = sorted({tuple(sorted(m for m in originals if kevin[m][1] == kevin[o][1])) for o in originals})
    partition_l = sorted({tuple(sorted(m for m in originals if llm[m][1] == llm[o][1])) for o in originals})
    merged_k, merged_l = any(len(p) > 1 for p in partition_k), any(len(p) > 1 for p in partition_l)
    merge_rows.append({'item': key, 'section': item['section'], 'units': '+'.join(map(str, item['units'])), 'kevin_merged': merged_k,
                       'llm_merged': merged_l, 'same_partition': partition_k == partition_l,
                       'kevin': ' | '.join('+'.join(map(str, p)) for p in partition_k), 'llm': ' | '.join('+'.join(map(str, p)) for p in partition_l)})
merges = pd.DataFrame(merge_rows)
lines += [f'Merge decisions on the {len(merges)} groups/pairs the LLM was given: merged-vs-not agree on '
          f'{(merges.kevin_merged == merges.llm_merged).sum()}/{len(merges)}; identical partition on {merges.same_partition.sum()}/{len(merges)}.', '',
          markdown(pd.crosstab(merges.kevin_merged.rename('Kevin merged'), merges.llm_merged.rename('LLM merged'))), '']
# Missed merges that leave one neuron as two good units, and merges of units Kevin kept as separate good units
split_good = [r.item for r in merges.itertuples() if r.kevin_merged and not r.llm_merged
              and sum(llm[int(p.split('+')[0])][0] == 'good' for p in r.llm.split(' | ')) >= 2]
joined_good = [r.item for r in merges.itertuples() if r.llm_merged and not r.kevin_merged
               and sum(kevin[int(p.split('+')[0])][0] == 'good' for p in r.kevin.split(' | ')) >= 2]
lines += [f'Groups/pairs Kevin merged that the LLM kept apart with two or more pieces labelled good (one neuron counted '
          f'twice if Kevin is right): {len(split_good)} ({", ".join(split_good)}). Groups/pairs the LLM merged that Kevin kept '
          f'apart with two or more pieces good: {len(joined_good)} ({", ".join(joined_good)}).', '']
# Kevin's merges outside the listed items
listed = {m for item in items.values() for m in item['originals']}
outside = [parts for parts in kevin_members.values() if len(parts) > 1 and not set(parts) <= listed]
lines += [f'Kevin merges involving units outside the LLM\'s listed groups/pairs: {len(outside)}'
          + (': ' + ', '.join('+'.join(map(str, p)) for p in outside) if outside else ''), '']

# Every disagreement
lines += ['Merge disagreements (partition differs):', '']
for r in merges[~merges.same_partition].itertuples():
    lines += [f'- {r.item} ({r.section}) units {r.units}: Kevin {r.kevin}; LLM {r.llm}. LLM reason: "{final[r.item]["why"]}"',
              '  ```', *['  ' + l for l in blocks[r.item].split('\n')], '  ```']
# Label disagreements, by whether the two curators left the unit in the same merged unit and whether the LLM's unit
# is few by spike count (no decision)
disagreements = []
for m in ids:
    if kevin[m][0] != llm[m][0]:
        same = sorted(kevin_members[kevin[m][1]]) == sorted(llm_members[llm[m][1]])
        cause = 'merged differently' if not same else 'few without decision' if llm[m][0] == 'few' and spikes(llm_members[llm[m][1]]) < 500 else 'label'
        disagreements.append((m, cause))
causes = pd.Series([c for _, c in disagreements]).value_counts()
lines += ['', f'Label disagreements: {len(disagreements)} original units: ' + ', '.join(f'{n} {c}' for c, n in causes.items())
          + ' ("merged differently": the unit sits in a different merged unit in the two curations; "few without decision": the'
          ' LLM side is few by the tool\'s automatic rule, Kevin labelled it explicitly).', '']
pairs = pd.crosstab(pd.Series([kevin[m][0] for m, c in disagreements if c == 'label'], name='Kevin'),
                    pd.Series([llm[m][0] for m, c in disagreements if c == 'label'], name='LLM'))
lines += ['Label-only disagreements (same unit in both curations):', '', markdown(pairs), '']
for cause in ['label', 'merged differently', 'few without decision']:
    lines += ['', f'#### Label disagreements: {cause}', '']
    for m, c in disagreements:
        if c == cause:
            lines.append(f'- {m}: Kevin {kevin[m][0]} (unit {kevin[m][1]}), LLM {llm[m][0]} (unit {llm[m][1]}). '
                         f'Evidence: `{single.get(m, "")}`. LLM reason: "{why_unit.get(llm[m][1], why_unit.get(m, ""))}"')
open(f'{folder}/compare.md', 'w').write('\n'.join(lines) + '\n')
print('\n'.join(lines[:30]))
