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

SERVER = 'http://localhost:8796'
sort, curation, folder = sys.argv[1:4]
log = f'{sort}/curation/logs/{curation}.jsonl'


def post(event, version):
    """One decision, as the page posts it; the new table."""
    body = json.dumps({**event, 'sort': sort, 'curation': curation, 'version': version, 'user': 'claude'}).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request(f'{SERVER}/', data=body, method='POST'), timeout=3600))


evidence = json.load(open(f'{folder}/evidence.json'))
final = json.load(open(f'{folder}/final.json'))
members = {int(u): sorted(record['members']) for u, record in evidence['units'].items()}
table = json.load(urllib.request.urlopen(f'{SERVER}/table?sort={urllib.parse.quote(sort, safe="")}&curation={curation}', timeout=3600))
merges = labels_posted = kept = 0
for item, d in final.items():
    reason = {'why': d['why'], 'confidence': d['confidence'], 'by': d['by'], 'votes': d['votes']}

    ## Merges: the unit made of the decided original units, posted unless it exists
    for merged in d['merge']:
        now = {tuple(sorted(u['members'])): u['unit'] for u in table['units']}
        whole = tuple(sorted(m for u in merged for m in members[u]))
        if whole not in now:
            table = post({'kind': 'merge', 'units': [now[tuple(members[u])] for u in merged], **reason}, table['version'])
            merges += 1

    ## Labels: each decided unit found by its original units; posted where the curation's label differs
    now = {tuple(sorted(u['members'])): u for u in table['units']}
    decided = {}
    for key, label in d['labels'].items():
        unit = now[tuple(sorted(m for u in key.split('+') for m in members[int(u)]))]
        # A label is posted for a unit that has none; a unit under the spike-count limit is few without a decision, and
        # only noise is said of it. A unit labelled in an earlier pass keeps its label.
        if (unit['label'] is None or unit['auto_few']) and unit['label'] != label and not (unit['auto_few'] and label != 'noise'):
            decided[unit['unit']] = label
    units_now = [now[tuple(sorted(m for u in key.split('+') for m in members[int(u)]))]['unit'] for key in d['labels']]
    # Units of a group or pair left apart are recorded as kept apart, with the first of their labels or by themselves
    apart = {'keep': units_now} if item[0] in 'gx' and len(units_now) > 1 else {}
    for label in dict.fromkeys(decided.values()):
        table = post({'kind': 'label', 'labels': {str(u): label for u, l in decided.items() if l == label}, **apart, **reason}, table['version'])
        labels_posted += 1
        kept += bool(apart)
        apart = {}
    # Kept apart without a label to post: recorded once, by its reason
    recorded = any(sorted(event['units'] if event['kind'] == 'keep' else event.get('keep', [])) == sorted(units_now) for event in map(json.loads, open(log)))
    if apart and not recorded:
        table = post({'kind': 'keep', 'units': units_now, **reason}, table['version'])
        kept += 1
unlabelled = [u['unit'] for u in table['units'] if u['label'] is None]
print(f'{folder}: {len(final)} decisions: {merges} merges, {labels_posted} label events and {kept} kept-apart records posted; '
      f'{len(unlabelled)} units unlabelled; {len(table["units"])} units now')
