"""Agent curation of one sort: run.py SORT CURATION OUT CAP_MILLION_TOKENS
(SORT is served by a curation app on port 8796, CURATION a curation of it made for this run, OUT the results folder).

Each pass: evidence of the open items and of unproposed pairs with an empty correlogram centre. Clearly clean units
proposed good are labelled by rule. Every other item is read by a reviewer and by a blinded second (units in another
order, without the sorter's verdicts and proposals); groups of two or more substantial units always get a third, who
reads the numbers alone, and other items get the third when the two differ. A confident majority stands. What stays
unsettled, large groups, and merges without timing evidence or that add foreign spikes go to an investigator with
analysis tools; every merge it makes, and every merge of substantial units whose timing is not clear-cut, must
survive a challenger. Decisions are posted to the app as the page posts them, each with its reason.
Every valid reply and its tokens are saved, so a stopped run resumes; no new pass starts beyond the cap.
"""
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCES = os.path.join(os.path.dirname(HERE), 'references')
TOOLS = os.path.join(HERE, 'tools')
SERVER = 'http://localhost:8796'
REVIEWER, INVESTIGATOR = 'claude-opus-5-5', 'claude-fable-5-2'
LABELS = {'good', 'mua', 'noise', 'unstable', 'few'}
CONFIDENT = 0.8          # mean confidence of an agreeing majority
SURE_MERGE = 0.85        # confidence under which a merge of substantial units is challenged
SUBSTANTIAL = 1000       # spikes of a substantial unit
FRAGMENT_SHARE = 0.1     # a fragment: at most this share of its group's largest unit, and not substantial
FEW = 500                # spikes under which a unit is few
CLEAR_NOTCH = 0.15       # correlogram centre over flank that says one neuron
TESTABLE = 5             # centre pairs expected for the centre to be read
MEASURED = 10            # refractory pairs expected for a unit's foreign spikes to be compared
LARGE = 5                # a group of more units goes to the investigator
WORSE = 0.05             # foreign spikes a merge may add to its cleanest measured piece
GROUPS_PER_CALL = 4
UNITS_PER_CALL = 16
PASSES = 6
SYSTEM = 'You are an expert spike-sorting curator. Follow the instructions in the user message exactly.'

sort, curation, out, cap = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]) * 1e6
asked = f'{urllib.parse.quote(sort, safe="")}&curation={curation}'
rules = open(f'{REFERENCES}/rules.md').read()
hard_cases = open(f'{REFERENCES}/hard_cases.md').read()
reviewer_system = SYSTEM + '\n\n' + rules
deep_system = SYSTEM + '\n\n' + hard_cases + '\n' + rules
python_tools = f'Bash({sys.executable} {TOOLS}/*)'
token_lock = threading.Lock()


def weighted_tokens():
    """Weighted tokens of every call so far: input + 1.25 cache writes + 0.1 cache reads + 5 output."""
    if not os.path.exists(f'{out}/tokens.csv'):
        return 0
    tokens = pd.read_csv(f'{out}/tokens.csv')
    return float((tokens['input'] + 1.25 * tokens['cache_write'] + 0.1 * tokens['cache_read'] + 5 * tokens['output']).sum())


def ask(prompt, model, folder, call, tools, system):
    """One agent call in folder with the tools named; its reply. Its tokens are saved. A call that fails outright
    (no answer, or an error answer) is made again, three times in all."""
    for attempt in range(3):
        started = time.time()
        allowed = ['--tools', *sorted({tool.split('(')[0] for tool in tools}), '--allowedTools', *tools] if tools else ['--tools', '']
        run = subprocess.run(['claude', '-p', '--model', model, *allowed, '--system-prompt', system, '--strict-mcp-config', '--disable-slash-commands', '--no-session-persistence',
                              '--setting-sources', '', '--output-format', 'json'], input=prompt, cwd=folder, capture_output=True, text=True, timeout=7200)
        answered = run.stdout.strip().startswith('{')
        answer = json.loads(run.stdout) if answered else {'is_error': True, 'result': run.stderr[-500:], 'modelUsage': {}}
        rows = [{'call': call, 'model': used, 'input': u['inputTokens'], 'cache_write': u['cacheCreationInputTokens'],
                 'cache_read': u['cacheReadInputTokens'], 'output': u['outputTokens'], 'seconds': time.time() - started,
                 'time': time.strftime('%Y-%m-%dT%H:%M:%S')} for used, u in answer['modelUsage'].items()]
        with token_lock:
            pd.DataFrame(rows, columns=['call', 'model', 'input', 'cache_write', 'cache_read', 'output', 'seconds', 'time']).to_csv(
                f'{out}/tokens.csv', mode='a', header=not os.path.exists(f'{out}/tokens.csv'), index=False)
        if not answer['is_error']:
            return answer['result'].strip()
        print(f'{call}: call failed (attempt {attempt + 1}): {answer["result"][:300]}', flush=True)
        time.sleep(60)
    raise RuntimeError(f'{call}: three calls failed')


def decisions(reply, expected, apart):
    """Decisions of a reply by item, merged units named in one way; ValueError unless it covers exactly the expected
    items, each unit once, with nothing merged in the items that must stay apart."""
    decided = {}
    for line in reply.splitlines():
        if line.strip().startswith('{"item"'):
            d = json.loads(line)
            merge = [sorted(map(int, m)) for m in d['merge']]
            labels = {'+'.join(map(str, sorted(map(int, key.split('+'))))): label for key, label in d['labels'].items()}
            decided[d['item']] = {'merge': sorted(merge), 'labels': dict(sorted(labels.items())), 'confidence': float(d['confidence']), 'why': d['why']}
    if sorted(decided) != sorted(expected):
        raise ValueError(f'reply covers {sorted(decided)}, not {sorted(expected)}')
    for item, d in decided.items():
        named = sorted(int(u) for key in d['labels'] for u in key.split('+'))
        merged_keys = sorted(key for key in d['labels'] if '+' in key)
        if named != sorted(expected[item]) or not set(d['labels'].values()) <= LABELS or merged_keys != sorted('+'.join(map(str, m)) for m in d['merge']):
            raise ValueError(f'{item}: units, merged sets or labels do not match')
        if item in apart and d['merge']:
            raise ValueError(f'{item}: merged units that the fragment rule keeps apart')
    return decided


def decide(instructions, texts, expected, model, folder, call, tools, system, apart):
    """Valid decisions for a batch of items. A valid reply is saved and reused; an invalid one is kept beside it and
    asked again with what was wrong, twice; then the batch is split in two, down to single items."""
    saved = f'{folder}/replies/{call}.txt'
    if os.path.exists(saved):
        return decisions(open(saved).read(), expected, apart)
    prompt = instructions + '\n\n'.join(texts[item] for item in expected) + '\n'
    wrong = ''
    for attempt in range(3):
        reply = ask(prompt + wrong, model, folder, f'{call}_try{attempt}' if attempt else call, tools, system)
        try:
            decided = decisions(reply, expected, apart)
        except (ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
            print(f'{call}: invalid reply (attempt {attempt + 1}): {error!r}', flush=True)
            open(f'{folder}/replies/{call}.invalid{attempt}.txt', 'w').write(reply)
            wrong = f'\nYour previous reply could not be used: {error}. Reply again in the reply format, every item, every unit exactly once.\n'
            continue
        open(saved, 'w').write(reply)
        return decided
    if len(expected) == 1:
        raise RuntimeError(f'{call}: three invalid replies for one item')
    names = list(expected)
    halves = [names[:len(names) // 2], names[len(names) // 2:]]
    return {item: d for side, half in zip('ab', halves)
            for item, d in decide(instructions, texts, {i: expected[i] for i in half}, model, folder, call + side, tools, system, apart).items()}


def partition(decision):
    """The merge sets and labels of a decision, comparable."""
    return (tuple(map(tuple, decision['merge'])), tuple(decision['labels'].items()))


def blinded(text, order):
    """An item's text without the sorter's verdicts and the proposals, its unit lines and pair blocks in another order."""
    text = re.sub(r'^(\w+) \[[^\]]*\]', r'\1 [candidate]', text, flags=re.M)
    text = re.sub(r' (prop|bombcell)=\w+| draws=\[[^\]]*\]| ksR=\S+\([^)]*\)', '', text)
    lines = text.split('\n')
    unit_rows = [k for k, line in enumerate(lines) if line.startswith('  unit ')]
    for k, line in zip(unit_rows, order([lines[k] for k in unit_rows])):
        lines[k] = line
    # A pair block is its line and the indented lines under it
    starts = [k for k, line in enumerate(lines) if line.startswith('  pair ')]
    if starts:
        ends = starts[1:] + [next((k for k in range(starts[-1] + 1, len(lines)) if not lines[k].startswith('    ')), len(lines))]
        blocks = [lines[start:end] for start, end in zip(starts, ends)]
        lines[starts[0]:ends[-1]] = [line for block in order(blocks) for line in block]
    return '\n'.join(lines)


def clean(record):
    """Whether a unit proposed good is clean beyond question, by its numbers."""
    thirds = [value for value in record['amp_thirds'] if value is not None]
    return (record['proposed'] == 'good' and not record['failed'] and not record['flips'] and record['n_spikes'] >= SUBSTANTIAL
            and record['rp_contamination'] is not None and record['rp_contamination'] <= 0.1 and record['presence'] >= 0.9
            and len(thirds) == 3 and min(thirds) >= 0.8 and max(thirds) <= 1.25)


def centre_share(pair):
    """Centre pairs seen over those expected (the larger of the two estimates), and that expectation."""
    expected = max(pair['centre_expected'], pair['centre_wide'])
    return (pair['centre_seen'] / expected if expected else float('nan')), expected


def fragments_of(item, units):
    """The small fragments of a group that stay apart by rule: every unit but the largest is a fragment, and no
    fragment's correlogram with the largest clearly says one neuron."""
    spikes = {u: units[str(u)]['n_spikes'] for u in item['units']}
    largest = max(spikes, key=spikes.get)
    small = [u for u in item['units'] if u != largest]
    if not all(spikes[u] <= FRAGMENT_SHARE * spikes[largest] and spikes[u] < SUBSTANTIAL for u in small):
        return []
    clear = any(centre_share(p)[1] >= TESTABLE and centre_share(p)[0] <= CLEAR_NOTCH for p in item['pairs'] if largest in (p['a'], p['b']))
    return [] if clear else small


def merge_doubts(item, merged, confidence, units):
    """Why a merge of units of an item needs more than reviewers: no timing evidence for one of its units, foreign
    spikes added to its cleanest measured piece, or substantial units whose timing is not clear-cut."""
    inside = [p for p in item['pairs'] if p['a'] in merged and p['b'] in merged]
    doubts = []
    tested = {u for p in inside if centre_share(p)[1] >= TESTABLE for u in (p['a'], p['b'])}
    if set(merged) - tested:
        doubts.append(f'no timing evidence for {", ".join(map(str, sorted(set(merged) - tested)))}: under {TESTABLE} centre pairs expected with every other unit of the merge')
    whole = json.load(urllib.request.urlopen(f'{SERVER}/merged?sort={asked}&units={",".join(map(str, merged))}', timeout=3600))
    measured = [units[str(u)]['rp_contamination'] for u in merged if (units[str(u)]['rp_expected'] or 0) >= MEASURED]
    if measured and (whole['rp_expected'] or 0) >= MEASURED and whole['rp_contamination'] - min(measured) > WORSE:
        doubts.append(f'the merged unit has {100 * whole["rp_contamination"]:.1f}% foreign spikes against {100 * min(measured):.1f}% in its cleanest measured piece')
    if sum(units[str(u)]['n_spikes'] >= SUBSTANTIAL for u in merged) >= 2:
        weak = [p for p in inside if not (centre_share(p)[1] >= TESTABLE and centre_share(p)[0] <= CLEAR_NOTCH) or (p['footprint'] or 0) < 0.9]
        if weak or confidence < SURE_MERGE:
            doubts.append('substantial units whose timing is not clear-cut for every pair, or a footprint correlation under 0.9, or reviewers under 0.85 confidence')
    return doubts


def batched(names, size):
    """Names in lists of at most size."""
    return [names[start:start + size] for start in range(0, len(names), size)]


def run_pass(folder):
    """One pass over the open items; the number of items decided."""
    if not os.path.exists(f'{folder}/evidence.json'):
        subprocess.run([sys.executable, f'{HERE}/evidence.py', sort, curation, folder], check=True)
    evidence = json.load(open(f'{folder}/evidence.json'))
    os.makedirs(f'{folder}/replies', exist_ok=True)
    os.makedirs(f'{folder}/cases', exist_ok=True)
    if not os.path.exists(f'{folder}/final.json'):
        final, counts = decide_pass(folder, evidence, evidence['units'])
        if not final:
            return 0
        json.dump(final, open(f'{folder}/final.json.partial', 'w'), indent=0)
        os.replace(f'{folder}/final.json.partial', f'{folder}/final.json')
        print(f'{folder}: {counts}; {weighted_tokens() / 1e6:.2f}M weighted tokens so far', flush=True)
    final = json.load(open(f'{folder}/final.json'))
    subprocess.run([sys.executable, f'{HERE}/apply.py', sort, curation, folder], check=True)
    # Unproposed pairs decided in this pass are not searched again
    pairs = json.load(open(f'{out}/decided_pairs.json'))
    new = [sorted(sorted(members) for members in item['members'].values()) for item in evidence['items'] if item['section'] == 'extra']
    json.dump(pairs + [key for key in new if key not in pairs], open(f'{out}/decided_pairs.json', 'w'))
    open(f'{folder}/applied', 'w').close()
    return len(final)


def decide_pass(folder, evidence, units):
    """The decision of every open item of a pass, and a line of counts."""
    items = {item['item']: item for item in evidence['items']}
    final = {}

    ## Texts of every item; clearly clean units labelled by rule
    full, expected, singles = {}, {}, []
    for name, item in items.items():
        full[name] = f'Figure: {item["figure"]}\n{item["text"]}'
        expected[name] = item['units']
    for sheet in evidence['sheets']:
        for unit in sheet['units']:
            r = units[str(unit)]
            if clean(r):
                final[f'u{unit}'] = {'merge': [], 'labels': {str(unit): 'good'}, 'confidence': 1.0, 'by': 'rule: clean unit',
                                     'why': (f'proposed good, no failed test, foreign {100 * r["rp_contamination"]:.1f}% ({r["rp_seen"]}/{r["rp_expected"]:.0f} pairs), '
                                             f'present {r["presence"]:.2f}, amplitude by thirds {"/".join(f"{v:.2f}" for v in r["amp_thirds"])}, {r["n_spikes"]} spikes')}
            else:
                full[f'u{unit}'] = f'Figure: {sheet["figure"]} (row of unit {unit})\nu{unit}: {evidence["lines"][str(unit)]}'
                expected[f'u{unit}'] = [unit]
                singles.append(f'u{unit}')
    n_clean = len(final)
    if not expected:
        return final, f'{n_clean} clean units by rule'

    ## Fragment groups, large groups, groups of substantial units, other groups
    fragments = {name: fragments_of(item, units) for name, item in items.items()}
    fragments = {name: small for name, small in fragments.items() if small}
    for name, small in fragments.items():
        full[name] += (f'FRAGMENT RULE: units {", ".join(map(str, small))} are small pieces beside a large unit without clear timing evidence: '
                       f'they stay apart ("merge" is []). Label the large unit, and each piece by its own numbers.\n')
    large = [name for name, item in items.items() if len(item['units']) > LARGE and name not in fragments]
    substantial = [name for name, item in items.items() if name not in large and name not in fragments
                   and sum(units[str(u)]['n_spikes'] >= SUBSTANTIAL for u in item['units']) >= 2]
    reviewed = [name for name in items if name not in large] + singles
    shuffled = lambda name: (lambda rows: [rows[k] for k in np.random.default_rng([1, int(name[1:]), ord(name[0])]).permutation(len(rows))])
    texts = {'reviewer': full,
             'blind': {name: blinded(full[name], lambda rows: rows[::-1]) for name in reviewed},
             'numbers': {name: blinded(full[name].split('\n', 1)[1], shuffled(name)) for name in reviewed}}
    reviews = collections.defaultdict(dict)

    def normal(item, d):
        """A decision with the fragment rule's labels: a piece left apart keeps a label of good with 500 spikes or more, and is few otherwise."""
        if item not in fragments:
            return d
        return {**d, 'labels': {key: label if int(key) not in fragments[item] or (label == 'good' and units[key]['n_spikes'] >= FEW) else 'few'
                                for key, label in d['labels'].items()}}

    def review(calls):
        """Reviewer calls (kind, call name, items) run together; their decisions join the reviews."""
        def one(call):
            kind, name, batch = call
            instructions = open(f'{REFERENCES}/reviewer_{kind}.md').read() + '\nITEMS\n'
            return kind, decide(instructions, texts[kind], {item: expected[item] for item in batch}, REVIEWER, folder, name,
                                [] if kind == 'numbers' else ['Read'], reviewer_system, fragments)
        with ThreadPoolExecutor(6) as pool:
            for kind, decided in pool.map(one, calls):
                for item, d in decided.items():
                    reviews[item][kind] = normal(item, d)

    def majority(item):
        """The decision most of an item's reviewers made, how many made it and their mean confidence."""
        winner, count = collections.Counter(partition(d) for d in reviews[item].values()).most_common(1)[0]
        agreeing = [d for d in reviews[item].values() if partition(d) == winner]
        return agreeing[0], count, sum(d['confidence'] for d in agreeing) / count

    def batches(kind, names, tag):
        """Calls of one reviewer kind: groups and pairs four to a call, single units sixteen."""
        return ([(kind, f'{kind}_{tag}_groups{k}', batch) for k, batch in enumerate(batched([n for n in names if n[0] != 'u'], GROUPS_PER_CALL))]
                + [(kind, f'{kind}_{tag}_units{k}', batch) for k, batch in enumerate(batched([n for n in names if n[0] == 'u'], UNITS_PER_CALL))])

    ## First round: the reviewer and the blinded second on everything; the third on groups of substantial units
    review(batches('reviewer', reviewed, 'first') + batches('blind', reviewed, 'first') + batches('numbers', substantial, 'first'))
    ## Second round: the third where the two differ or are unsure together
    again = [name for name in reviewed if name not in substantial and (majority(name)[1] < 2 or majority(name)[2] < CONFIDENT)]
    review(batches('numbers', again, 'second'))
    json.dump(reviews, open(f'{folder}/reviews.json', 'w'), indent=0)

    def at_stake(item):
        """A merge of substantial units, or a unit between good and another label."""
        if item[0] == 'u':
            given = {d['labels'][item[1:]] for d in reviews[item].values()} | {units[item[1:]]['proposed']}
            return 'good' in given and len(given) > 1
        return item in substantial

    ## Settled by reviewers: a confident majority; or all agreeing without confidence where little is at stake
    settled, deep, light = {}, {name: 'it has more than 5 units, so reviewers were not asked' for name in large}, []
    for item in reviewed:
        decision, count, confidence = majority(item)
        if count >= 2 and confidence >= CONFIDENT:
            settled[item] = {**decision, 'confidence': round(confidence, 2), 'by': f'{count} of {len(reviews[item])} reviewers'}
        elif at_stake(item):
            deep[item] = 'the reviewers differed or were unsure, and a merge of substantial units or a good-or-not call is at stake'
        elif count == len(reviews[item]):
            settled[item] = {**decision, 'confidence': round(confidence, 2), 'by': f'{count} of {count} reviewers, low confidence'}
        else:
            light.append(item)

    ## Merges the reviewers settled are examined: without timing evidence or adding foreign spikes, to the investigator;
    ## of substantial units and not clear-cut, to a challenger
    challenged = {}
    for item in [item for item, d in settled.items() if d['merge']]:
        doubts = [doubt for merged in settled[item]['merge'] for doubt in merge_doubts(items[item], merged, settled[item]['confidence'], units)]
        if any(doubt.startswith(('no timing evidence', 'the merged unit')) for doubt in doubts):
            deep[item] = 'the reviewers merged, but ' + '; '.join(doubts)
            del settled[item]
        elif doubts:
            challenged[item] = settled.pop(item)

    def brief(role, item, reason):
        return (open(f'{REFERENCES}/{role}.md').read().replace('SORT', sort).replace('PYTHON', sys.executable).replace('TOOLS', TOOLS)
                .replace('CASE', f'cases/{item}').replace('REASON', reason) + '\nITEMS\n')

    def challenge(item, decision, basis, author):
        """A merge decision put to a challenger; where the merges differ, the decision with fewer units merged stands."""
        os.makedirs(f'{folder}/cases/{item}', exist_ok=True)
        shown = json.dumps({'item': item, **{k: decision[k] for k in ['merge', 'labels', 'confidence', 'why']}})
        checked = normal(item, decide(brief('challenger', item, ''), {item: f'{full[item]}\n{basis}\nDECISION UNDER CHALLENGE: {shown}\n'}, {item: expected[item]},
                                      REVIEWER, folder, f'challenger_{item}', ['Read', python_tools], deep_system, fragments)[item])
        shutil.copy(f'{folder}/replies/challenger_{item}.txt', f'{folder}/cases/{item}/challenge.md')
        if checked['merge'] == decision['merge']:
            return {**decision, 'by': f'{author}, challenger agrees'}
        kept = min([decision, checked], key=lambda d: sum(len(m) for m in d['merge']))
        return {**{k: kept[k] for k in ['merge', 'labels', 'confidence', 'why']}, 'by': f'{author}, challenger objects: fewer merges kept'}

    def investigate(case):
        item, reason = case
        os.makedirs(f'{folder}/cases/{item}', exist_ok=True)
        opinions = ''.join(f'REVIEWER {kind}: {json.dumps({"item": item, **d})}\n' for kind, d in reviews[item].items())
        found = normal(item, decide(brief('investigator', item, reason), {item: full[item] + opinions}, {item: expected[item]}, INVESTIGATOR, folder,
                                    f'investigator_{item}', ['Read', python_tools], deep_system, fragments)[item])
        report = open(f'{folder}/replies/investigator_{item}.txt').read()
        open(f'{folder}/cases/{item}/report.md', 'w').write(report)
        if not found['merge']:
            return item, {**found, 'by': 'investigator'}
        return item, challenge(item, found, 'INVESTIGATOR REPORT\n' + report, 'investigator')

    def adjudicate(call):
        number, batch = call
        instructions = open(f'{REFERENCES}/adjudicator.md').read() + '\nITEMS\n'
        decided = decide(instructions, texts['blind'], {item: expected[item] for item in batch}, INVESTIGATOR, folder, f'adjudicator_b{number}', ['Read'],
                         reviewer_system, fragments)
        return {item: {**normal(item, d), 'by': 'adjudicator'} for item, d in decided.items()}

    with ThreadPoolExecutor(4) as pool:
        final.update(settled)
        final.update(dict(pool.map(investigate, deep.items())))
        final.update(dict(pool.map(lambda item: (item, challenge(item, challenged[item], '', challenged[item]['by'])), challenged)))
        for decided in pool.map(adjudicate, enumerate(batched(light, GROUPS_PER_CALL))):
            final.update(decided)
    missing = sorted(set(expected) - set(final))
    if missing:
        raise RuntimeError(f'{folder}: items without a decision: {missing}')
    return final, (f'{len(final)} items: {n_clean} clean units by rule, {len(settled)} settled by reviewers ({len(again)} needed the third; '
                   f'{len(fragments)} fragment groups), {len(challenged)} reviewer merges challenged, {len(deep)} investigated, {len(light)} adjudicated')


os.makedirs(out, exist_ok=True)
if not os.path.exists(f'{out}/decided_pairs.json'):
    json.dump([], open(f'{out}/decided_pairs.json', 'w'))
for pass_number in range(PASSES):
    folder = f'{out}/pass{pass_number}'
    # A pass already applied is done; one stopped before that resumes from its saved evidence, replies and decisions
    if os.path.exists(f'{folder}/applied'):
        continue
    if weighted_tokens() > cap:
        raise RuntimeError(f'token cap passed: {weighted_tokens() / 1e6:.2f}M weighted')
    if run_pass(folder) == 0:
        shutil.rmtree(folder)
        break
    if pass_number == PASSES - 1:
        raise RuntimeError(f'{PASSES} passes and items were still open')

## Scan of the finished curation: nothing unlabelled or open; good neighbours sharing a refractory gap; good units over the limit
shutil.rmtree(f'{out}/scan', ignore_errors=True)
subprocess.run([sys.executable, f'{HERE}/evidence.py', sort, curation, f'{out}/scan'], check=True)
scan = json.load(open(f'{out}/scan/evidence.json'))
table = json.load(urllib.request.urlopen(f'{SERVER}/table?sort={asked}', timeout=3600))
labels = pd.Series([u['label'] for u in table['units']]).value_counts(dropna=False).to_dict()
summary = {'units': len(table['units']), 'merged': sum(len(u['members']) > 1 for u in table['units']), 'labels': labels, 'weighted_tokens': weighted_tokens(),
           'double_counts': scan['double_counts'], 'over_limit': scan['over_limit'], 'unlabelled': scan['unlabelled']}
json.dump(summary, open(f'{out}/summary.json', 'w'), indent=1)
print(f'{out}: {summary["units"]} units, {summary["merged"]} merged, labels {labels}; {weighted_tokens() / 1e6:.2f}M weighted tokens', flush=True)
print(f'scan: {len(scan["double_counts"])} pairs of good neighbours sharing a refractory gap: {[(p["a"], p["b"]) for p in scan["double_counts"]]}; '
      f'{len(scan["over_limit"])} good units over the foreign-spike limit: {[u["unit"] for u in scan["over_limit"]]}', flush=True)
if scan['unlabelled'] or scan['items']:
    raise RuntimeError(f'the curation is not finished: {len(scan["unlabelled"])} units unlabelled, {len(scan["items"])} items open')
