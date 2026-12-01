"""Agent curation of one sort: run.py SORT CURATION OUT CAP_MILLION_TOKENS
(SORT is served by a curation app on port 8796, CURATION a curation of it made for this run, OUT the results folder).

Each pass: evidence of the open items and of unproposed pairs with an empty correlogram centre. Every item is read
by a reviewer and by a blinded second (units in another order, without the sorter's proposals); groups of two or
more substantial units always get a second blinded reviewer, and other items get one when the two differ. A
confident majority stands. Unsettled groups of substantial units go to an investigator with analysis tools, other
unsettled items to an adjudicator. Decisions are posted to the app as the page posts them, each with its votes,
confidence and reason. Every valid reply and its tokens are saved, so a stopped run resumes; no new pass starts
beyond the cap.
"""
import collections
import itertools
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

from grading import LEVELS, grouping_caps, keep_without_stake, label_caps, least
from posting import post

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCES = os.path.join(os.path.dirname(HERE), 'references')
TOOLS = os.path.join(HERE, 'tools')
SERVER = 'http://localhost:8796'
REVIEWER, INVESTIGATOR = 'claude-opus-5-5', 'claude-opus-5-5'  # investigator and adjudicator on Opus while Fable usage is used up (Kevin, 2026-11-28)
LABELS = {'good', 'mua', 'noise', 'unstable', 'few'}
SUBSTANTIAL = 1000       # spikes of a substantial unit
GROUPS_PER_CALL = 4
UNITS_PER_CALL = 16
PASSES = 8               # passes at most; pairs the app proposes only after that stay undecided and are listed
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


def ask(prompt, model, call, tools, system, place):
    """One agent call in folder with the tools named; its reply. Its tokens are saved. A call that fails outright
    (no answer, or an error answer) is made again, three times in all."""
    for attempt in range(3):
        started = time.time()
        allowed = ['--tools', *sorted({tool.split('(')[0] for tool in tools}), '--allowedTools', *tools] if tools else ['--tools', '']
        try:
            run = subprocess.run(['claude', '-p', '--model', model, *allowed, '--system-prompt', system, '--strict-mcp-config', '--disable-slash-commands', '--no-session-persistence',
                              '--setting-sources', '', '--output-format', 'json'], input=prompt, cwd=place, capture_output=True, text=True, timeout=7200)
            answer = json.loads(run.stdout) if run.stdout.strip().startswith('{') else {'is_error': True, 'result': run.stderr[-500:]}
        except subprocess.TimeoutExpired:
            answer = {'is_error': True, 'result': 'no answer within 2 hours'}
        answer = {'modelUsage': {}, 'result': '', **answer}
        # An answer given after a tool call was refused does not rest on the analysis it claims: it is asked again
        if answer.get('permission_denials'):
            raise Denied('; '.join(denial['tool_input'].get('command', str(denial['tool_input']))[:200] for denial in answer['permission_denials']))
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


class Denied(Exception):
    """A tool call of an agent was refused; the commands it tried."""


def canonical(key):
    """A decision's key: 'grouping', or a resulting unit as its ids in order joined by '+'."""
    return key if key == 'grouping' else '+'.join(map(str, sorted(map(int, key.split('+')))))


def decisions(reply, expected):
    """Decisions of a reply by item, merged units named in one way; ValueError unless it covers exactly the expected
    items, each unit once, with a confidence level and tags for every decision."""
    decided = {}
    for line in reply.splitlines():
        if line.strip().startswith('{"item"'):
            d = json.loads(line)
            merge = [sorted(map(int, m)) for m in d['merge']]
            labels = {canonical(key): label for key, label in d['labels'].items()}
            if not isinstance(d.get('confidence'), dict) or not isinstance(d.get('tags'), dict):
                raise ValueError(f'{d["item"]}: "confidence" and "tags" must each map every decision to its value')
            confidence = {canonical(key): level for key, level in d['confidence'].items()}
            tags = {canonical(key): sorted(map(str, names)) for key, names in d['tags'].items()}
            decided[d['item']] = {'merge': sorted(merge), 'labels': dict(sorted(labels.items())), 'confidence': confidence, 'tags': tags, 'why': str(d['why'])}
    if sorted(decided) != sorted(expected):
        raise ValueError(f'reply covers {sorted(decided)}, not {sorted(expected)}')
    for item, d in decided.items():
        named = sorted(int(u) for key in d['labels'] for u in key.split('+'))
        merged_keys = sorted(key for key in d['labels'] if '+' in key)
        if named != sorted(expected[item]) or not set(d['labels'].values()) <= LABELS or merged_keys != sorted('+'.join(map(str, m)) for m in d['merge']):
            raise ValueError(f'{item}: units, merged sets or labels do not match')
        keys = sorted([*d['labels'], *(['grouping'] if len(expected[item]) > 1 else [])])
        if sorted(d['confidence']) != keys or sorted(d['tags']) != keys or not set(d['confidence'].values()) <= set(LEVELS):
            raise ValueError(f'{item}: "confidence" and "tags" need exactly the keys {keys}, each confidence one of {LEVELS}')
    return decided


def made(review, key, decision):
    """Whether a review made one decision of another: its grouping, or one resulting unit with its label."""
    return review['merge'] == decision['merge'] if key == 'grouping' else review['labels'].get(key) == decision['labels'][key]


def split(decision, votes):
    """A decision's tags, with 'reviewers split' on each part some reviewer decided otherwise."""
    return {key: names + ['reviewers split'] if not all(made(v, key, decision) for v in votes.values()) else names for key, names in decision['tags'].items()}


def decide(instructions, texts, expected, model, folder, call, tools, system, place):
    """Valid decisions for a batch of items. A valid reply is saved and reused; an invalid one is kept beside it and
    asked again with what was wrong, twice; then the batch is split in two, down to single items."""
    saved = f'{folder}/replies/{call}.txt'
    if os.path.exists(saved):
        try:
            return decisions(open(saved).read(), expected)
        except ValueError:
            os.replace(saved, f'{folder}/replies/{call}.stale.txt')
    prompt = instructions + '\n\n'.join(texts[item] for item in expected) + '\n'
    wrong = ''
    split_before = len(expected) > 1 and any(os.path.exists(f'{folder}/replies/{call}{side}.txt') for side in 'ab')
    for attempt in range(0 if split_before else 3):
        try:
            reply = ask(prompt + wrong, model, f'{call}_try{attempt}' if attempt else call, tools, system, place)
        except Denied as denied:
            print(f'{call}: a tool call was refused (attempt {attempt + 1}): {denied}', flush=True)
            wrong = (f'\nIn your previous attempt this command was refused, so your answer was discarded: {denied}\nA tool command must be one command, '
                     f'written out in full exactly as in the tool list (the full python path, the full tool path, then its arguments): no cd, no variables, '
                     f'no ; or &&, no pipes. Figures go in the current folder under a plain file name.\n')
            continue
        try:
            decided = decisions(reply, expected)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError, json.JSONDecodeError) as error:
            print(f'{call}: invalid reply (attempt {attempt + 1}): {error!r}', flush=True)
            open(f'{folder}/replies/{call}.invalid{attempt}.txt', 'w').write(reply)
            wrong = f'\nYour previous reply could not be used: {error}. Reply again in the reply format, every item, every unit exactly once.\n'
            continue
        open(saved, 'w').write(reply)
        return decided
    if len(expected) == 1:
        raise RuntimeError(f'{call}: three replies for one item that could not be used')
    names = list(expected)
    halves = [names[:len(names) // 2], names[len(names) // 2:]]
    return {item: d for side, half in zip('ab', halves)
            for item, d in decide(instructions, texts, {i: expected[i] for i in half}, model, folder, call + side, tools, system, place).items()}


def partition(decision):
    """The merge sets and labels of a decision, comparable."""
    return (tuple(map(tuple, decision['merge'])), tuple(decision['labels'].items()))


def blinded(text, order):
    """An item's text without the sorter's verdicts and the proposals, its unit lines and pair blocks in another order."""
    text = re.sub(r'^(\w+) \[[^\]]*\]', r'\1 [candidate]', text, flags=re.M)
    text = re.sub(r' (prop|bombcell)=\w+| draws=\[[^\]]*\]| ksR=\S+| \(also similar: [^)]*\)', '', text)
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
    # Agents work in a folder that holds only the figures, so that none can read another's reply or the evidence file
    os.makedirs(f'{folder}/figures', exist_ok=True)
    for figure in [name for name in os.listdir(folder) if name.endswith('.png')]:
        shutil.copy(f'{folder}/{figure}', f'{folder}/figures/{figure}')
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
    new = [sorted([sorted(a), sorted(b)]) for item in evidence['items'] if item['section'] == 'extra' for a, b in itertools.combinations(item['members'].values(), 2)]
    json.dump(pairs + [key for key in new if key not in pairs], open(f'{out}/decided_pairs.json', 'w'))
    open(f'{folder}/applied', 'w').close()
    return len(final)


def decide_pass(folder, evidence, units):
    """The decision of every open item of a pass, and a line of counts."""
    items = {item['item']: item for item in evidence['items']}

    ## Texts of every item: in full, and blinded in two orders
    full, expected = {}, {}
    for name, item in items.items():
        full[name] = f'Figure: {item["figure"]}\n{item["text"]}'
        expected[name] = item['units']
    for sheet in evidence['sheets']:
        for unit in sheet['units']:
            full[f'u{unit}'] = f'Figure: {sheet["figure"]} (row of unit {unit})\nu{unit}: {evidence["lines"][str(unit)]}'
            expected[f'u{unit}'] = [unit]
    if not expected:
        return {}, 'nothing open'
    names = list(expected)
    substantial = [name for name, item in items.items() if sum(units[str(u)]['n_spikes'] >= SUBSTANTIAL for u in item['units']) >= 2]
    shuffled = lambda name: (lambda rows: [rows[k] for k in np.random.default_rng([1, int(name[1:]), ord(name[0])]).permutation(len(rows))])
    texts = {'reviewer': full,
             'blind': {name: blinded(full[name], lambda rows: rows[::-1]) for name in names},
             'blind2': {name: blinded(full[name], shuffled(name)) for name in names}}
    reviews = collections.defaultdict(dict)

    def review(calls):
        """Reviewer calls (kind, call name, items) run together; their decisions join the reviews."""
        def one(call):
            kind, name, batch = call
            instructions = open(f'{REFERENCES}/reviewer_{"reviewer" if kind == "reviewer" else "blind"}.md').read() + '\nITEMS\n'
            return kind, decide(instructions, texts[kind], {item: expected[item] for item in batch}, REVIEWER, folder, name, ['Read'], reviewer_system, f'{folder}/figures')
        with ThreadPoolExecutor(6) as pool:
            for kind, decided in pool.map(one, calls):
                for item, d in decided.items():
                    reviews[item][kind] = d

    def majority(item):
        """The decision most of an item's reviewers made, with each part as sure as its least sure maker and their
        tags joined; how many made it, and how many of those were unsure of none of its parts (it stands when two were)."""
        winner, count = collections.Counter(partition(d) for d in reviews[item].values()).most_common(1)[0]
        agreeing = [d for d in reviews[item].values() if partition(d) == winner]
        confidence = {key: min((d['confidence'][key] for d in agreeing), key=LEVELS.index) for key in agreeing[0]['confidence']}
        tags = {key: sorted({name for d in agreeing for name in d['tags'][key]}) for key in agreeing[0]['tags']}
        confident = sum('unsure' not in d['confidence'].values() for d in agreeing)
        return {**agreeing[0], 'confidence': confidence, 'tags': tags}, count, confident

    def batches(kind, chosen, tag):
        """Calls of one reviewer kind: groups and pairs four to a call, single units sixteen."""
        return ([(kind, f'{kind}_{tag}_groups{k}', batch) for k, batch in enumerate(batched([n for n in chosen if n[0] != 'u'], GROUPS_PER_CALL))]
                + [(kind, f'{kind}_{tag}_units{k}', batch) for k, batch in enumerate(batched([n for n in chosen if n[0] == 'u'], UNITS_PER_CALL))])

    ## First round: the reviewer and the blinded second on everything; the second blinded reviewer on groups of substantial units
    review(batches('reviewer', names, 'first') + batches('blind', names, 'first') + batches('blind2', substantial, 'first'))
    ## Second round: the second blinded reviewer where the two differ or are unsure together
    again = [name for name in names if name not in substantial and majority(name)[2] < 2]
    review(batches('blind2', again, 'second'))
    json.dump(reviews, open(f'{folder}/reviews.json', 'w'), indent=0)

    ## A majority of which at least two are unsure of nothing stands; unsettled groups of substantial units go to the
    ## investigator, the rest to the adjudicator
    votes = lambda item: {kind: {key: d[key] for key in ['merge', 'labels', 'confidence', 'tags']} for kind, d in reviews[item].items()}
    final, deep, light = {}, [], []
    for item in names:
        decision, count, confident = majority(item)
        if confident >= 2:
            final[item] = {**decision, 'tags': split(decision, reviews[item]), 'by': f'{count} of {len(reviews[item])} reviewers', 'votes': votes(item)}
        else:
            (deep if item in substantial else light).append(item)
    opinions = {item: ''.join(f'REVIEWER {kind}: {json.dumps({"item": item, **d})}\n' for kind, d in reviews[item].items()) for item in deep + light}

    def investigate(item):
        os.makedirs(f'{folder}/cases/{item}', exist_ok=True)
        shutil.copy(f'{folder}/{items[item]["figure"]}', f'{folder}/cases/{item}/{items[item]["figure"]}')
        brief = (open(f'{REFERENCES}/investigator.md').read().replace('SORT', sort).replace('PYTHON', sys.executable).replace('TOOLS', TOOLS)
                 .replace('CASE/', '') + '\nITEMS\n')
        found = decide(brief, {item: full[item] + opinions[item]}, {item: expected[item]}, INVESTIGATOR, folder, f'investigator_{item}',
                       ['Read', python_tools], deep_system, f'{folder}/cases/{item}')[item]
        shutil.copy(f'{folder}/replies/investigator_{item}.txt', f'{folder}/cases/{item}/report.md')
        return item, {**found, 'by': 'investigator'}

    def adjudicate(call):
        number, batch = call
        instructions = open(f'{REFERENCES}/adjudicator.md').read() + '\nITEMS\n'
        decided = decide(instructions, {item: full[item] + opinions[item] for item in batch}, {item: expected[item] for item in batch}, INVESTIGATOR, folder,
                         f'adjudicator_b{number}', ['Read'], reviewer_system, f'{folder}/figures')
        return {item: {**d, 'by': 'adjudicator'} for item, d in decided.items()}

    with ThreadPoolExecutor(4) as pool:
        unsettled = dict(pool.map(investigate, deep))
        for decided in pool.map(adjudicate, enumerate(batched(light, GROUPS_PER_CALL))):
            unsettled.update(decided)
    # A decision the reviewers did not settle is at most likely
    for item, d in unsettled.items():
        final[item] = {**d, 'confidence': {key: least([level, 'likely']) for key, level in d['confidence'].items()}, 'tags': split(d, reviews[item]), 'votes': votes(item)}

    ## Each grouping at most as sure as its correlogram centres allow (grading.py)
    for name, item in items.items():
        caps = grouping_caps(item['pairs'], final[name]['merge'])
        final[name]['confidence']['grouping'] = least([final[name]['confidence']['grouping']] + [c[0] for c in caps])
        final[name]['tags']['grouping'] = sorted(set(final[name]['tags']['grouping'] + [c[1] for c in caps]))
        final[name]['why'] += ''.join(f'; {c[2]}' for c in caps)
    missing = sorted(set(expected) - set(final))
    if missing:
        raise RuntimeError(f'{folder}: items without a decision: {missing}')
    return final, (f'{len(final)} items: {len(final) - len(deep) - len(light)} settled by reviewers ({len(substantial)} groups of substantial units read by three, '
                   f'{len(again)} more needed the third), {len(deep)} investigated, {len(light)} adjudicated')


os.makedirs(out, exist_ok=True)
if not os.path.exists(f'{out}/decided_pairs.json'):
    json.dump([], open(f'{out}/decided_pairs.json', 'w'))
for pass_number in range(PASSES):
    folder = f'{out}/pass{pass_number}'
    # A pass already applied is done; one stopped before that resumes from its saved evidence, replies and decisions
    if os.path.exists(f'{folder}/applied'):
        continue
    # The cap stops a new pass from starting, not one already begun
    if weighted_tokens() > cap and not os.path.exists(folder):
        raise RuntimeError(f'token cap passed: {weighted_tokens() / 1e6:.2f}M weighted')
    if run_pass(folder) == 0:
        shutil.rmtree(folder)
        break

## Scan of the finished curation: nothing unlabelled or open; neighbours sharing a refractory gap and the pairs the app
## proposed after the last pass kept apart as possible oversplits; every label checked against the evidence rules
shutil.rmtree(f'{out}/scan', ignore_errors=True)
subprocess.run([sys.executable, f'{HERE}/evidence.py', sort, curation, f'{out}/scan'], check=True)
scan = json.load(open(f'{out}/scan/evidence.json'))
table = json.load(urllib.request.urlopen(f'{SERVER}/table?sort={asked}', timeout=3600))
# Decisions with a confidence already on each unit, so a scan run again posts nothing twice
noted = {u['unit']: u['notes'] for u in table['units']}
for p in scan['oversplit']:
    why = (f'found by the final scan: correlogram centre/flank {p["centre_over_flank"]:.2f} with {p["centre_expected"]:.0f} centre pairs expected, '
           f'footprint r {p["footprint_r"]:.2f}; no decision kept the two apart')
    stake = keep_without_stake([scan['units'][str(u)]['label'] for u in (p['a'], p['b'])])
    table = post(sort, curation, {'kind': 'keep', 'units': [p['a'], p['b']], 'confidence': 'sure' if stake else 'unsure', 'tags': ['possible oversplit'] + ([stake] if stake else []),
                                  'why': why, 'by': 'scan'}, table['version'])
# The app proposes a unit's next possible partner only once its best one is decided, so a few such pairs can remain
# after the last pass
scanned = {frozenset((p['a'], p['b'])) for p in scan['oversplit']}
undecided = [item['units'] for item in scan['items'] if item['section'] == 'possible' and frozenset(item['units']) not in scanned]
for units in undecided:
    if any(n['kind'] == 'keep' and sorted(n['units']) == sorted(units) for n in noted[units[0]]):
        continue
    why = 'proposed by the curation app after the last pass of the agents; no agent read it'
    stake = keep_without_stake([scan['units'][str(u)]['label'] for u in units])
    table = post(sort, curation, {'kind': 'keep', 'units': units, 'confidence': 'sure' if stake else 'unsure', 'tags': ['possible oversplit'] + ([stake] if stake else []),
                                  'why': why, 'by': 'scan'}, table['version'])
# Good units over the foreign-spike limit relabelled mua
for o in scan['over_limit']:
    why = f'found by the final scan: good with foreign {o["foreign"]:.1%} from {o["pairs_expected"]:.1f} pairs expected, over the 20% limit'
    table = post(sort, curation, {'kind': 'label', 'labels': {str(o['unit']): 'mua'}, 'confidence': 'sure', 'tags': ['over foreign limit'], 'why': why, 'by': 'scan'},
                 table['version'])
    scan['units'][str(o['unit'])]['label'] = 'mua'
# Every label checked against the evidence rules (grading.py): a label its refractory period does not decide is
# labelled again, as it is, with the doubts on it
for unit, u in scan['units'].items():
    caps = label_caps(u)
    doubt = {'confidence': least([c[0] for c in caps]), 'tags': sorted({c[1] for c in caps}), 'why': '; '.join(c[2] for c in caps), 'by': 'scan'} if caps else None
    last = [{key: n[key] for key in ['confidence', 'tags', 'why', 'by']} for n in noted[int(unit)] if n['kind'] == 'label'][-1:]
    if caps and last != [doubt]:
        table = post(sort, curation, {'kind': 'label', 'labels': {unit: u['label']}, **doubt}, table['version'])
labels = pd.Series([u['label'] for u in table['units']]).value_counts(dropna=False).to_dict()
summary = {'units': len(table['units']), 'merged': sum(len(u['members']) > 1 for u in table['units']), 'labels': labels, 'weighted_tokens': weighted_tokens(),
           'oversplit': scan['oversplit'], 'over_limit': scan['over_limit'], 'unlabelled': scan['unlabelled'], 'undecided_possible_pairs': undecided}
json.dump(summary, open(f'{out}/summary.json', 'w'), indent=1)
print(f'{out}: {summary["units"]} units, {summary["merged"]} merged, labels {labels}; {weighted_tokens() / 1e6:.2f}M weighted tokens', flush=True)
print(f'scan: {len(scan["oversplit"])} neighbour pairs sharing a refractory gap and {len(undecided)} pairs proposed after the last pass kept apart as possible '
      f'oversplits; {len(scan["over_limit"])} good units over the foreign-spike limit relabelled mua: {[u["unit"] for u in scan["over_limit"]]}', flush=True)
still_open = [item['item'] for item in scan['items'] if item['section'] == 'groups']
if scan['unlabelled'] or still_open:
    raise RuntimeError(f'the curation is not finished: {len(scan["unlabelled"])} units unlabelled, {len(still_open)} proposed groups open')
