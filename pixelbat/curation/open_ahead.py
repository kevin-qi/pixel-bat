"""One sort opened ahead of the app, so that the app only reads it: python -m pixelbat.curation.open_ahead SORT [CURATION].

Saves <SORT>/curation/opened with the evidence of every merge group, possible pair and neighbour computed, for the units
of a curation when one is named, else for Kilosort's.
"""
import os
import sys
import time

from pixelbat.curation.opened import load, neighbour_evidence, save_caches, unit_table
from pixelbat.curation.state import current_state, not_undone, read_log, unmerged_units

t0 = time.time()
sort = sys.argv[1]
data = load(sort)
logged = read_log(os.path.join(sort, 'curation', 'logs', f'{sys.argv[2]}.jsonl')) if len(sys.argv) > 2 else []
state = current_state(data['units'].index, not_undone(logged))
unit_table(data, state, unmerged_units(not_undone(logged)))
members, _, _, _, floors, _ = state
for unit in members:
    neighbour_evidence(data, members, floors, unit)
save_caches(data)
print(f'{sort}: {len(data["units"])} units opened ahead; {time.time() - t0:.0f} s')
