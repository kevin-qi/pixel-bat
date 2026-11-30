"""Final decisions of one pass posted to the curation app as the page posts them, each with its reason:
apply.py SORT CURATION FOLDER.

Each decision is compared with the curation as it stands, by the original units of every unit, and only what is
missing is posted; so running it again after a stop posts nothing twice. A decision that can no longer be made
(a unit it names is gone and not merged as decided) stops the run.
"""
import json
import sys
import urllib.parse
import urllib.request

from posting import post

SERVER = 'http://localhost:8796'
sort, curation, folder = sys.argv[1:4]
log = f'{sort}/curation/logs/{curation}.jsonl'

evidence = json.load(open(f'{folder}/evidence.json'))
final = json.load(open(f'{folder}/final.json'))
members = {int(u): sorted(record['members']) for u, record in evidence['units'].items()}
table = json.load(urllib.request.urlopen(f'{SERVER}/table?sort={urllib.parse.quote(sort, safe="")}&curation={curation}', timeout=3600))
merges = labels_posted = kept = 0
for item, d in final.items():
    reason = {'why': d['why'], 'by': d['by'], 'votes': d['votes']}

    ## Merges: the unit made of the decided original units, posted unless it exists
    for merged in d['merge']:
        now = {tuple(sorted(u['members'])): u['unit'] for u in table['units']}
        whole = tuple(sorted(m for u in merged for m in members[u]))
        if whole not in now:
            table = post(sort, curation, {'kind': 'merge', 'units': [now[tuple(members[u])] for u in merged], 'confidence': d['confidence']['grouping'], 'tags': d['tags']['grouping'], **reason},
                         table['version'])
            merges += 1

    ## Labels: each decided unit found by its original units; posted where the curation's label differs, one event per
    ## label, confidence and tags
    now = {tuple(sorted(u['members'])): u for u in table['units']}
    decided = {}
    for key, label in d['labels'].items():
        unit = now[tuple(sorted(m for u in key.split('+') for m in members[int(u)]))]
        # A label is posted for a unit that has none; a unit under the spike-count limit is few without a decision, and
        # only noise is said of it. A unit labelled in an earlier pass keeps its label.
        if (unit['label'] is None or unit['auto_few']) and unit['label'] != label and not (unit['auto_few'] and label != 'noise'):
            decided[unit['unit']] = (label, d['confidence'][key], tuple(d['tags'][key]))
    for label, confidence, tags in dict.fromkeys(decided.values()):
        table = post(sort, curation, {'kind': 'label', 'labels': {str(u): label for u, said in decided.items() if said == (label, confidence, tags)}, 'confidence': confidence, 'tags': list(tags), **reason},
                     table['version'])
        labels_posted += 1

    ## Units of a group or pair left apart: kept apart as a possible oversplit, recorded once
    units_now = [now[tuple(sorted(m for u in key.split('+') for m in members[int(u)]))]['unit'] for key in d['labels']]
    recorded = any(sorted(event['units'] if event['kind'] == 'keep' else event.get('keep', [])) == sorted(units_now) for event in map(json.loads, open(log)))
    if len(units_now) > 1 and not recorded:
        table = post(sort, curation, {'kind': 'keep', 'units': units_now, 'confidence': d['confidence']['grouping'], 'tags': d['tags']['grouping'] + ['possible oversplit'], **reason},
                     table['version'])
        kept += 1
unlabelled = [u['unit'] for u in table['units'] if u['label'] is None]
print(f'{folder}: {len(final)} decisions: {merges} merges, {labels_posted} label events and {kept} kept-apart records posted; '
      f'{len(unlabelled)} units unlabelled; {len(table["units"])} units now')
