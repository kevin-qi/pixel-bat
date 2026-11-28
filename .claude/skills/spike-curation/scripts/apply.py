"""Final decisions of one pass posted to the 8796 server as the page posts them, each with its reason: apply.py SORT CURATION FOLDER."""
import json
import sys
import urllib.parse
import urllib.request

SERVER = 'http://localhost:8796'
sort, curation, folder = sys.argv[1:4]
log = f'{sort}/curation/logs/{curation}.jsonl'


def post(event, version):
    """One decision, as the page posts it; the new table."""
    body = json.dumps({**event, 'sort': sort, 'curation': curation, 'version': version, 'user': 'claude_v2'}).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request(f'{SERVER}/', data=body, method='POST'), timeout=3600))


evidence = json.load(open(f'{folder}/evidence.json'))
final = json.load(open(f'{folder}/final.json'))
expected = {item['item']: sorted(item['units']) for item in evidence['items']} | {f'u{u}': [u] for u in evidence['single']}
assert set(final) == set(expected), sorted(set(final) ^ set(expected))

table = json.load(urllib.request.urlopen(f'{SERVER}/table?sort={urllib.parse.quote(sort, safe="")}&curation={curation}', timeout=3600))
merges, skipped = 0, []
for item, d in final.items():
    record = {u['unit']: u for u in table['units']}
    # An item the page no longer lists as open (a unit labelled few without a decision) needs no decision
    if item.startswith('g') and not any(sorted(g['units']) == expected[item] and not g['kept'] and (
            any(record[u]['label'] is None for u in g['units']) if g['section'] == 'groups' else all(record[u]['label'] is None for u in g['units']))
            for g in table['groups']):
        skipped.append(item)
        # Without a merge, its units' labels still stand
        if d['merge']:
            continue
    labels = dict(d['labels'])
    reason = {'why': d['why'], 'confidence': d['confidence'], 'by': d['by']}
    for merged in d['merge']:
        table = post({'kind': 'merge', 'units': [int(u) for u in merged], **reason}, table['version'])
        new_id = json.loads(open(log).readlines()[-1])['id']
        labels[str(new_id)] = labels.pop('+'.join(map(str, merged)))
        merges += 1
    # Units under 500 spikes are few without a decision
    record = {u['unit']: u for u in table['units']}
    labels = {u: label for u, label in labels.items() if not record[int(u)]['auto_few'] and record[int(u)]['label'] is None}
    for label in dict.fromkeys(labels.values()):
        chosen = [int(u) for u, l in labels.items() if l == label]
        # A label on a whole open merge group also keeps it apart, as in the page
        whole = any(g['section'] == 'groups' and not g['kept'] and len(g['units']) > 1 and sorted(g['units']) == sorted(chosen)
                    and any(record[u]['label'] is None for u in chosen) for g in table['groups'])
        table = post({'kind': 'label', 'labels': {str(u): label for u in chosen}, **({'keep': chosen} if whole else {}), **reason}, table['version'])
unlabelled = [u['unit'] for u in table['units'] if u['label'] is None]
print(f'{folder}: {len(final) - len(skipped)}/{len(final)} decisions applied ({len(skipped)} groups/pairs no longer open), {merges} merges; '
      f'{len(unlabelled)} units unlabelled; {len(table["units"])} units now')
