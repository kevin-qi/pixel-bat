"""Agent curation of one sort: run.py SORT CURATION OUT CAP_MILLION_TOKENS
(SORT is served by a curation app on port 8796, CURATION an empty curation of it, OUT the results folder).

Each pass: evidence of the open items and of unproposed pairs with an empty correlogram centre. Small fragments
beside a large unit without clear timing stay apart by rule. Groups get two independent reviewers and a third when
those differ; single units one reviewer, and two more when it departs from the proposal, is unsure, or the unit was
proposed mua. Large groups, merges that worsen contamination, and unsettled items with a merge of substantial units
or a good-or-mua call at stake go to an investigator with analysis tools, checked by a challenger when it merges;
other unsettled items to one adjudicator. Decisions are posted to the app as the page posts them, each with its
reason. Every reply and its tokens are saved, so a stopped run resumes; no new pass starts beyond the cap.
"""
import collections
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCES = os.path.join(os.path.dirname(HERE), 'references')
TOOLS = os.path.join(HERE, 'tools')
SERVER = 'http://localhost:8796'
REVIEWER, INVESTIGATOR = 'claude-opus-5-5', 'claude-fable-5-2'
ROLES = ['timing', 'waveform', 'whole']
LABELS = {'good', 'mua', 'noise', 'unstable', 'few'}
CONFIDENT = 0.7          # mean confidence of an agreeing majority
SURE = 0.8               # confidence of a single reviewer that needs no second
LARGE = 5                # a group of more units goes to the investigator
WORSE = 0.05             # foreign spikes a merge may add to its cleanest piece
FRAGMENT_SHARE = 0.1     # a fragment: at most this share of its group's largest unit
FRAGMENT_SPIKES = 1000   # and fewer spikes than this; left apart, it is labelled few
CLEAR_NOTCH = 0.15       # correlogram centre over flank that says one neuron, read from 5 expected pairs
GROUPS_PER_CALL = 4
SHEETS_PER_CALL = 2
SYSTEM = 'You are an expert spike-sorting curator. Follow the instructions in the user message exactly.'

sort, curation, out, cap = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]) * 1e6
asked = f'{urllib.parse.quote(sort, safe="")}&curation={curation}'
rules = open(f'{REFERENCES}/rules.md').read()
hard_cases = open(f'{REFERENCES}/hard_cases.md').read()


def weighted_tokens():
    """Weighted tokens of every call so far: input + 1.25 cache writes + 0.1 cache reads + 5 output."""
    if not os.path.exists(f'{out}/tokens.csv'):
        return 0
    tokens = pd.read_csv(f'{out}/tokens.csv')
    return float((tokens['input'] + 1.25 * tokens['cache_write'] + 0.1 * tokens['cache_read'] + 5 * tokens['output']).sum())


def ask(prompt, model, folder, call, tools, system):
    """One agent call in folder with the tools named; its reply. The reply and tokens are saved; a saved reply is reused.
    The system text is the same for every call of a kind, so it is read from the cache after the first."""
    if os.path.exists(f'{folder}/replies/{call}.txt'):
        return open(f'{folder}/replies/{call}.txt').read().strip()
    started = time.time()
    run = subprocess.run(['claude', '-p', '--model', model, '--tools', *sorted({tool.split('(')[0] for tool in tools}), '--allowedTools', *tools,
                          '--system-prompt', system, '--strict-mcp-config', '--disable-slash-commands', '--no-session-persistence',
                          '--setting-sources', '', '--output-format', 'json'], input=prompt, cwd=folder, capture_output=True, text=True, timeout=7200)
    answer = json.loads(run.stdout)
    rows = [{'call': call, 'model': used, 'input': u['inputTokens'], 'cache_write': u['cacheCreationInputTokens'],
             'cache_read': u['cacheReadInputTokens'], 'output': u['outputTokens'], 'seconds': time.time() - started,
             'time': time.strftime('%Y-%m-%dT%H:%M:%S')} for used, u in answer['modelUsage'].items()]
    pd.DataFrame(rows).to_csv(f'{out}/tokens.csv', mode='a', header=not os.path.exists(f'{out}/tokens.csv'), index=False)
    if answer['is_error']:
        raise RuntimeError(f'{call}: {answer["result"][:500]}')
    open(f'{folder}/replies/{call}.txt', 'w').write(answer['result'])
    return answer['result'].strip()


def decisions(reply, expected):
    """Decisions of a reply by item; ValueError unless it covers exactly the expected items, each unit once."""
    decided = {}
    for line in reply.splitlines():
        if line.strip().startswith('{"item"'):
            d = json.loads(line)
            decided[d['item']] = {'merge': [sorted(map(int, m)) for m in d['merge']], 'labels': d['labels'],
                                  'confidence': float(d['confidence']), 'why': d['why']}
    if sorted(decided) != sorted(expected):
        raise ValueError('reply does not cover the items')
    for item, d in decided.items():
        named = sorted(int(u) for key in d['labels'] for u in key.split('+'))
        merged = sorted(int(u) for key in d['labels'] if '+' in key for u in key.split('+'))
        if named != sorted(expected[item]) or not set(d['labels'].values()) <= LABELS or merged != sorted(u for m in d['merge'] for u in m):
            raise ValueError(f'{item}: units or labels do not match')
    return decided


def decide(instructions, texts, expected, model, folder, call, tools, system):
    """Valid decisions for a batch of items; an invalid reply splits the batch in two, down to single items."""
    reply = ask(instructions + '\n\n'.join(texts[item] for item in expected) + '\n', model, folder, call, tools, system)
    try:
        return decisions(reply, expected)
    except (ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
        print(f'{call}: invalid reply: {error!r}', flush=True)
        if len(expected) == 1:
            raise RuntimeError(f'{call}: invalid reply for one item')
        names = list(expected)
        halves = [names[:len(names) // 2], names[len(names) // 2:]]
        return {item: d for side, half in zip('ab', halves)
                for item, d in decide(instructions, texts, {i: expected[i] for i in half}, model, folder, call + side, tools, system).items()}


def partition(decision):
    """The merge sets and labels of a decision, comparable."""
    return (tuple(sorted(map(tuple, decision['merge']))), tuple(sorted(decision['labels'].items())))


def fragments_of(item, units):
    """The small fragments of a group that stay apart by rule: every unit but the largest is a fragment, and no
    fragment's correlogram with the largest clearly says one neuron."""
    spikes = {u: units[str(u)]['n_spikes'] for u in item['units']}
    largest = max(spikes, key=spikes.get)
    small = [u for u in item['units'] if u != largest]
    if not all(spikes[u] <= FRAGMENT_SHARE * spikes[largest] and spikes[u] < FRAGMENT_SPIKES for u in small):
        return []
    with_largest = [p for p in item['pairs'] if largest in (p['a'], p['b'])]
    clear = any(p['notch'] is not None and p['notch'] <= CLEAR_NOTCH for p in with_largest)
    return [] if clear else small


def batched(names, size):
    """Names in lists of at most size."""
    return [names[start:start + size] for start in range(0, len(names), size)]


def run_pass(folder):
    """One pass over the open items; the number of items decided."""
    if not os.path.exists(f'{folder}/evidence.json'):
        done = subprocess.run([sys.executable, f'{HERE}/evidence.py', sort, curation, folder], capture_output=True, text=True, check=True)
        print(done.stdout.strip().splitlines()[-1], flush=True)
    evidence = json.load(open(f'{folder}/evidence.json'))
    units = evidence['units']
    os.makedirs(f'{folder}/replies', exist_ok=True)
    os.makedirs(f'{folder}/cases', exist_ok=True)
    reviewer_system = SYSTEM + '\n\n' + rules
    deep_system = SYSTEM + '\n\n' + hard_cases + '\n' + rules

    ## Items: text with the figure to read, the units each must decide; fragment groups and large groups set aside
    texts, expected, fragments, large, groups = {}, {}, {}, [], []
    for item in evidence['items']:
        name = item['item']
        texts[name] = f'Figure: {item["figure"]}\n{item["text"]}'
        expected[name] = item['units']
        small = fragments_of(item, units)
        if small:
            fragments[name] = small
            texts[name] += (f'FRAGMENT RULE: units {", ".join(map(str, small))} are small pieces beside a large unit without clear timing '
                            f'evidence: they stay apart and are labelled few. "merge" is []; decide only the label of the large unit.\n')
        elif len(item['units']) > LARGE:
            large.append(name)
        else:
            groups.append(name)
    singles = []
    for sheet in evidence['sheets']:
        for unit in sheet['units']:
            texts[f'u{unit}'] = f'Figure: {sheet["figure"]} (row of unit {unit})\nu{unit}: {evidence["lines"][str(unit)]}'
            expected[f'u{unit}'] = [unit]
            singles.append(f'u{unit}')
    if not expected:
        return 0
    reviews = collections.defaultdict(dict)

    def review(calls):
        """Reviewer calls (role, call name, items) run together; their decisions join the reviews."""
        def one(call):
            role, name, batch = call
            instructions = open(f'{REFERENCES}/reviewer_{role}.md').read() + '\nITEMS\n'
            return role, decide(instructions, texts, {item: expected[item] for item in batch}, REVIEWER, folder, name, ['Read'], reviewer_system)
        with ThreadPoolExecutor(6) as pool:
            for role, decided in pool.map(one, calls):
                for item, d in decided.items():
                    reviews[item][role] = d

    def settled(item):
        """The decision a confident majority of an item's reviewers made, or None."""
        votes = collections.Counter(partition(d) for d in reviews[item].values())
        winner, count = votes.most_common(1)[0]
        agreeing = [d for d in reviews[item].values() if partition(d) == winner]
        if count >= 2 and sum(d['confidence'] for d in agreeing) / count >= CONFIDENT:
            return {**agreeing[0], 'by': f'{count} of {len(reviews[item])} reviewers'}

    ## First round: two reviewers on groups, one on single units and on fragment groups
    unit_batches = batched(singles, 8 * SHEETS_PER_CALL)
    review([(role, f'{role}_b{k}', batch) for role in ROLES[:2] for k, batch in enumerate(batched(groups, GROUPS_PER_CALL))]
           + [('whole', f'whole_units_b{k}', batch) for k, batch in enumerate(unit_batches)]
           + [('whole', f'fragments_b{k}', batch) for k, batch in enumerate(batched(list(fragments), GROUPS_PER_CALL))])

    ## Second round: a third reviewer where two differ; two more on a unit whose first departs from the proposal, is unsure, or was proposed mua
    third = [item for item in groups if settled(item) is None]
    again = [item for item in singles if units[item[1:]]['proposed'] == 'mua' or reviews[item]['whole']['confidence'] < SURE
             or reviews[item]['whole']['labels'][item[1:]] != units[item[1:]]['proposed']]
    review([('whole', f'whole_third_b{k}', batch) for k, batch in enumerate(batched(third, GROUPS_PER_CALL))]
           + [(role, f'{role}_units_b{k}', batch) for role in ROLES[:2] for k, batch in enumerate(batched(again, 8 * SHEETS_PER_CALL))])
    json.dump(reviews, open(f'{folder}/reviews.json', 'w'), indent=0)

    ## Decisions so far: fragment groups by rule, single units one sure reviewer left as proposed, confident majorities
    final, unsettled = {}, list(large)
    for item in fragments:
        [d] = reviews[item].values()
        labels = {key: 'few' if int(key) in fragments[item] else label for key, label in d['labels'].items() if '+' not in key}
        if d['merge'] or sorted(map(int, labels)) != sorted(expected[item]):
            raise RuntimeError(f'{item}: the reviewer merged a fragment kept apart by rule')
        final[item] = {'merge': [], 'labels': labels, 'confidence': d['confidence'], 'why': d['why'], 'by': 'fragment rule and 1 reviewer'}
    for item in groups + singles:
        if item in singles and item not in again:
            final[item] = {**reviews[item]['whole'], 'by': '1 reviewer, as proposed'}
        elif settled(item):
            final[item] = settled(item)
        else:
            unsettled.append(item)

    ## A merge must not add foreign spikes to its cleanest piece: one that does is examined again
    checked = {}
    for item in [item for item, d in final.items() if d['merge']]:
        for merged in final[item]['merge']:
            answer = json.load(urllib.request.urlopen(f'{SERVER}/merged?sort={asked}&units={",".join(map(str, merged))}', timeout=3600))
            cleanest = min(units[str(u)]['rp_contamination'] or 0 for u in merged)
            if (answer['rp_contamination'] or 0) - cleanest > WORSE:
                checked[item] = checked.get(item, '') + (f'MERGE CHECK: reviewers merged {"+".join(map(str, merged))}, but the merged unit has '
                                                         f'{100 * answer["rp_contamination"]:.1f}% foreign spikes against {100 * cleanest:.1f}% in its cleanest piece.\n')
    for item, note in checked.items():
        texts[item] += note
        del final[item]
        unsettled.append(item)

    ## Unsettled items: the investigator where a merge of substantial units or a good-or-mua call is at stake, else one adjudicator
    def at_stake(item):
        if item in large or item in checked:
            return True
        if item in singles:
            given = {d['labels'][item[1:]] for d in reviews[item].values()} | {units[item[1:]]['proposed']}
            return 'good' in given and len(given) > 1
        return sum(units[str(u)]['n_spikes'] >= FRAGMENT_SPIKES for u in expected[item]) >= 2

    for item in unsettled:
        texts[item] += ''.join(f'REVIEWER {role}: {json.dumps({"item": item, **d})}\n' for role, d in reviews[item].items())
    deep = [item for item in unsettled if at_stake(item)]
    light = [item for item in unsettled if item not in deep]
    python_tools = f'Bash({sys.executable} {TOOLS}/*)'

    def brief(role, item):
        return (open(f'{REFERENCES}/{role}.md').read().replace('SORT', sort).replace('PYTHON', sys.executable).replace('TOOLS', TOOLS)
                .replace('CASE', f'cases/{item}') + '\nITEMS\n')

    def investigate(item):
        os.makedirs(f'{folder}/cases/{item}', exist_ok=True)
        one = {item: expected[item]}
        found = decide(brief('investigator', item), texts, one, INVESTIGATOR, folder, f'investigator_{item}', ['Read', python_tools], deep_system)[item]
        report = open(f'{folder}/replies/investigator_{item}.txt').read()
        open(f'{folder}/cases/{item}/report.md', 'w').write(report)
        if not found['merge']:
            return item, {**found, 'by': 'investigator'}
        # A merge is checked by a challenger; where they differ, the decision with fewer units merged stands
        checked = decide(brief('challenger', item), {item: texts[item] + '\nINVESTIGATOR REPORT\n' + report}, one, REVIEWER, folder, f'challenger_{item}',
                         ['Read', python_tools], deep_system)[item]
        open(f'{folder}/cases/{item}/challenge.md', 'w').write(open(f'{folder}/replies/challenger_{item}.txt').read())
        if partition(found) == partition(checked):
            return item, {**found, 'by': 'investigator, challenger agrees'}
        kept = min([found, checked], key=lambda d: sum(len(m) for m in d['merge']))
        return item, {**kept, 'by': 'investigator and challenger differ: fewer merges kept'}

    def adjudicate(call):
        number, batch = call
        instructions = open(f'{REFERENCES}/adjudicator.md').read() + '\nITEMS\n'
        return decide(instructions, texts, {item: expected[item] for item in batch}, INVESTIGATOR, folder, f'adjudicator_b{number}', ['Read'], reviewer_system)

    with ThreadPoolExecutor(4) as pool:
        final.update(dict(pool.map(investigate, deep)))
        for decided in pool.map(adjudicate, enumerate(batched(light, GROUPS_PER_CALL))):
            final.update({item: {**d, 'by': 'adjudicator'} for item, d in decided.items()})
    json.dump(final, open(f'{folder}/final.json', 'w'), indent=0)

    ## Unproposed pairs decided in this pass are not searched again
    pairs = json.load(open(f'{out}/decided_pairs.json'))
    pairs += [sorted(sorted(members) for members in item['members'].values()) for item in evidence['items'] if item['section'] == 'extra']
    json.dump(pairs, open(f'{out}/decided_pairs.json', 'w'))
    print(f'{folder}: {len(expected)} items: {len(fragments)} fragment groups by rule, {len(expected) - len(fragments) - len(unsettled)} by reviewers '
          f'({len(third)} groups needed a third, {len(again)} units two more), {len(deep)} investigated, {len(light)} adjudicated; '
          f'{weighted_tokens() / 1e6:.2f}M weighted tokens so far', flush=True)
    done = subprocess.run([sys.executable, f'{HERE}/apply.py', sort, curation, folder], capture_output=True, text=True, check=True)
    print(done.stdout.strip().splitlines()[-1], flush=True)
    open(f'{folder}/applied', 'w').close()
    return len(expected)


os.makedirs(out, exist_ok=True)
if not os.path.exists(f'{out}/decided_pairs.json'):
    json.dump([], open(f'{out}/decided_pairs.json', 'w'))
for pass_number in range(5):
    folder = f'{out}/pass{pass_number}'
    # A pass already applied is done; one stopped before that resumes from its saved evidence and replies
    if os.path.exists(f'{folder}/applied'):
        continue
    if weighted_tokens() > cap:
        raise RuntimeError(f'token cap passed: {weighted_tokens() / 1e6:.2f}M weighted')
    if run_pass(folder) == 0:
        shutil.rmtree(folder)
        break
table = json.load(urllib.request.urlopen(f'{SERVER}/table?sort={asked}', timeout=3600))
labels = pd.Series([u['label'] for u in table['units']]).value_counts(dropna=False).to_dict()
print(f'{out}: {len(table["units"])} units, {sum(len(u["members"]) > 1 for u in table["units"])} merged, labels {labels}; '
      f'{weighted_tokens() / 1e6:.2f}M weighted tokens', flush=True)
