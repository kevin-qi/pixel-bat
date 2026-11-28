"""Agent curation of one sort: run.py SORT CURATION OUT CAP_MILLION_TOKENS
(SORT is served by a curation app on port 8796, CURATION an empty curation of it, OUT the results folder).

Each pass: evidence of the open items; small fragments beside a large unit without clear timing stay apart by rule;
three independent reviewers on every other item; an investigator with analysis tools and a challenger on the items
without a confident majority; then the decisions posted to the app as the page posts them, each with its reason.
Every reply and its tokens are saved, so a stopped run resumes; no new pass starts beyond the cap.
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
FRAGMENT_SHARE = 0.1     # a fragment: at most this share of its group's largest unit
FRAGMENT_SPIKES = 1000   # and fewer spikes than this; left apart, it is labelled few
CLEAR_NOTCH = 0.15       # correlogram centre over flank that says one neuron, read from 5 expected pairs
GROUPS_PER_CALL = 4
SHEETS_PER_CALL = 2
SYSTEM = 'You are an expert spike-sorting curator. Follow the instructions in the user message exactly.'

sort, curation, out, cap = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]) * 1e6
asked = f'{urllib.parse.quote(sort, safe="")}&curation={curation}'
rules = open(f'{REFERENCES}/rules.md').read()


def weighted_tokens():
    """Weighted tokens of every call so far: input + 1.25 cache writes + 0.1 cache reads + 5 output."""
    if not os.path.exists(f'{out}/tokens.csv'):
        return 0
    tokens = pd.read_csv(f'{out}/tokens.csv')
    return float((tokens['input'] + 1.25 * tokens['cache_write'] + 0.1 * tokens['cache_read'] + 5 * tokens['output']).sum())


def ask(prompt, model, folder, call, tools):
    """One agent call in folder with the tools named; its reply. The reply and tokens are saved; a saved reply is reused."""
    if os.path.exists(f'{folder}/replies/{call}.txt'):
        return open(f'{folder}/replies/{call}.txt').read().strip()
    started = time.time()
    run = subprocess.run(['claude', '-p', '--model', model, '--tools', *sorted({tool.split('(')[0] for tool in tools}), '--allowedTools', *tools,
                          '--system-prompt', SYSTEM, '--strict-mcp-config', '--disable-slash-commands', '--no-session-persistence',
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


def decide(instructions, texts, expected, model, folder, call, tools):
    """Valid decisions for a batch of items; an invalid reply splits the batch in two, down to single items."""
    reply = ask(instructions + '\n\n'.join(texts[item] for item in expected) + '\n', model, folder, call, tools)
    try:
        return decisions(reply, expected)
    except (ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
        print(f'{call}: invalid reply: {error!r}', flush=True)
        if len(expected) == 1:
            raise RuntimeError(f'{call}: invalid reply for one item')
        names = list(expected)
        halves = [names[:len(names) // 2], names[len(names) // 2:]]
        return {item: d for side, half in zip('ab', halves)
                for item, d in decide(instructions, texts, {i: expected[i] for i in half}, model, folder, call + side, tools).items()}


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


def run_pass(folder):
    """One pass over the open items; the number of items decided."""
    done = subprocess.run([sys.executable, f'{HERE}/evidence.py', sort, curation, folder], capture_output=True, text=True, check=True)
    print(done.stdout.strip().splitlines()[-1], flush=True)
    evidence = json.load(open(f'{folder}/evidence.json'))
    os.makedirs(f'{folder}/replies', exist_ok=True)
    os.makedirs(f'{folder}/cases', exist_ok=True)

    ## Items: text with the figure to read, the units each must decide, and the fragments that stay apart by rule
    texts, expected, batches, fragments = {}, {}, [], {}
    for item in evidence['items']:
        texts[item['item']] = f'Figure: {item["figure"]}\n{item["text"]}'
        expected[item['item']] = item['units']
        small = fragments_of(item, evidence['units'])
        if small:
            fragments[item['item']] = small
            texts[item['item']] += (f'FRAGMENT RULE: units {", ".join(map(str, small))} are small pieces beside a large unit without clear timing '
                                    f'evidence: they stay apart and are labelled few. "merge" is []; decide only the label of the large unit.\n')
    groups = [item['item'] for item in evidence['items'] if item['item'] not in fragments]
    batches += [groups[start:start + GROUPS_PER_CALL] for start in range(0, len(groups), GROUPS_PER_CALL)]
    sheets = []
    for sheet in evidence['sheets']:
        for unit in sheet['units']:
            texts[f'u{unit}'] = f'Figure: {sheet["figure"]} (row of unit {unit})\nu{unit}: {evidence["lines"][str(unit)]}'
            expected[f'u{unit}'] = [unit]
        sheets.append([f'u{unit}' for unit in sheet['units']])
    batches += [sum(sheets[start:start + SHEETS_PER_CALL], []) for start in range(0, len(sheets), SHEETS_PER_CALL)]
    if not expected:
        return 0

    ## Three independent reviewers; a fragment group goes to one, for the large unit's label
    calls = [(role, f'{role}_b{number}', batch) for role in ROLES for number, batch in enumerate(batches)]
    fragment_groups = list(fragments)
    calls += [('whole', f'fragments_b{number}', fragment_groups[start:start + GROUPS_PER_CALL])
              for number, start in enumerate(range(0, len(fragment_groups), GROUPS_PER_CALL))]

    def review(call):
        role, name, batch = call
        instructions = open(f'{REFERENCES}/reviewer_{role}.md').read() + '\n' + rules + '\nITEMS\n'
        return role, decide(instructions, texts, {item: expected[item] for item in batch}, REVIEWER, folder, name, ['Read'])

    reviews = collections.defaultdict(dict)
    with ThreadPoolExecutor(6) as pool:
        for role, decided in pool.map(review, calls):
            for item, d in decided.items():
                reviews[item][role] = d
    json.dump(reviews, open(f'{folder}/reviews.json', 'w'), indent=0)

    ## Fragment groups by rule; elsewhere a confident majority of identical decisions; the rest are hard cases
    final, hard = {}, []
    for item in expected:
        if item in fragments:
            [d] = reviews[item].values()
            labels = {key: 'few' if int(key) in fragments[item] else label for key, label in d['labels'].items() if '+' not in key}
            if d['merge'] or sorted(map(int, labels)) != sorted(expected[item]):
                raise RuntimeError(f'{item}: the reviewer merged a fragment kept apart by rule')
            final[item] = {'merge': [], 'labels': labels, 'confidence': d['confidence'], 'why': d['why'], 'by': 'fragment rule and 1 reviewer'}
            continue
        votes = collections.Counter(partition(d) for d in reviews[item].values())
        winner, count = votes.most_common(1)[0]
        agreeing = [d for d in reviews[item].values() if partition(d) == winner]
        if count >= 2 and sum(d['confidence'] for d in agreeing) / count >= CONFIDENT:
            final[item] = {**agreeing[0], 'by': f'{count} of 3 reviewers'}
        else:
            hard.append(item)

    ## Hard cases: an investigator with the analysis tools writes a case report; a challenger tries to refute it
    python_tools = f'Bash({sys.executable} {TOOLS}/*)'

    def investigate(item):
        os.makedirs(f'{folder}/cases/{item}', exist_ok=True)
        opinions = ''.join(f'REVIEWER {role}: {json.dumps({"item": item, **d})}\n' for role, d in reviews[item].items())
        brief = (open(f'{REFERENCES}/investigator.md').read().replace('SORT', sort).replace('PYTHON', sys.executable).replace('TOOLS', TOOLS)
                 .replace('CASE', f'cases/{item}') + '\n' + open(f'{REFERENCES}/hard_cases.md').read() + '\n' + rules + '\nITEMS\n')
        found = decide(brief, {item: texts[item] + '\n' + opinions}, {item: expected[item]}, INVESTIGATOR, folder, f'investigator_{item}', ['Read', python_tools])[item]
        report = open(f'{folder}/replies/investigator_{item}.txt').read()
        open(f'{folder}/cases/{item}/report.md', 'w').write(report)
        brief = (open(f'{REFERENCES}/challenger.md').read().replace('SORT', sort).replace('PYTHON', sys.executable).replace('TOOLS', TOOLS)
                 .replace('CASE', f'cases/{item}') + '\n' + open(f'{REFERENCES}/hard_cases.md').read() + '\n' + rules + '\nITEMS\n')
        checked = decide(brief, {item: texts[item] + '\nINVESTIGATOR REPORT\n' + report}, {item: expected[item]}, REVIEWER, folder, f'challenger_{item}',
                         ['Read', python_tools])[item]
        open(f'{folder}/cases/{item}/challenge.md', 'w').write(open(f'{folder}/replies/challenger_{item}.txt').read())
        # Agreement stands; otherwise the decision with fewer units merged does, since a wrong merge is the costly error
        if partition(found) == partition(checked):
            return item, {**found, 'by': 'investigator, challenger agrees'}
        kept = min([found, checked], key=lambda d: sum(len(m) for m in d['merge']))
        return item, {**kept, 'by': 'investigator and challenger differ: fewer merges kept'}

    with ThreadPoolExecutor(4) as pool:
        final.update(dict(pool.map(investigate, hard)))
    json.dump(final, open(f'{folder}/final.json', 'w'), indent=0)
    print(f'{folder}: {len(expected)} items: {len(fragments)} fragment groups by rule, {len(expected) - len(fragments) - len(hard)} by majority, '
          f'{len(hard)} investigated; {weighted_tokens() / 1e6:.2f}M weighted tokens so far', flush=True)
    done = subprocess.run([sys.executable, f'{HERE}/apply.py', sort, curation, folder], capture_output=True, text=True, check=True)
    print(done.stdout.strip().splitlines()[-1], flush=True)
    return len(expected)


os.makedirs(out, exist_ok=True)
for pass_number in range(5):
    if weighted_tokens() > cap:
        raise RuntimeError(f'token cap passed: {weighted_tokens() / 1e6:.2f}M weighted')
    if run_pass(f'{out}/pass{pass_number}') == 0:
        shutil.rmtree(f'{out}/pass{pass_number}')
        break
table = json.load(urllib.request.urlopen(f'{SERVER}/table?sort={asked}', timeout=3600))
labels = pd.Series([u['label'] for u in table['units']]).value_counts(dropna=False).to_dict()
print(f'{out}: {len(table["units"])} units, {sum(len(u["members"]) > 1 for u in table["units"])} merged, labels {labels}; '
      f'{weighted_tokens() / 1e6:.2f}M weighted tokens', flush=True)
