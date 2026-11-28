"""Whether one original cluster holds two neurons: mixture.py SORT A OUT.png   (A: one original Kilosort cluster).

Fits one and two Gaussians to the cluster's spikes in Kilosort's feature space and, if two fit better, tests the two
halves: each half's own foreign spikes (the same measure as a unit's), and the centre test between the halves. Two
neurons: two components clearly preferred, each half cleaner than the whole, and spikes of one half falling within
1 ms of the other about as often as unrelated cells do. One neuron: one component, or halves that share a refractory
gap (seen/expected near 0), which is a cut along amplitude within bursts or along drift.
"""
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from sklearn.mixture import GaussianMixture

from pixelbat.curation.labels import foreign_spikes
from sortdata import RATE_HZ, centre_line, lags_within, rows_of, spike_table, units_of

sort, spec, out = sys.argv[1], sys.argv[2], sys.argv[3]
[cluster] = units_of(spec)
spike_times, spike_clusters = spike_table(sort)
rows = rows_of(spike_clusters, [cluster])
amplitudes = np.load(os.path.join(sort, 'amplitudes.npy')).ravel()[rows]
# Features of the cluster's spikes on its template's channels: the first component on the 4 nearest, the next two on the nearest
features = np.load(os.path.join(sort, 'pc_features.npy'), mmap_mode='r')
picked = np.sort(np.random.default_rng([0, cluster]).choice(len(rows), min(len(rows), 20000), replace=False))
block = np.asarray(features[rows[picked]])
points = np.concatenate([block[:, 0, :4], block[:, 1:3, 0]], axis=1)
one, two = GaussianMixture(1, random_state=0).fit(points), GaussianMixture(2, random_state=0, n_init=3).fit(points)
half = two.predict(points)
times = spike_times[rows[picked]]

seen, expected, foreign = foreign_spikes(times, RATE_HZ)
print(f'{spec}: {len(rows)} spikes, {len(picked)} used; foreign spikes of these {100 * foreign:.1f}% ({seen}/{expected:.1f} pairs)')
print(f'BIC of one component minus two: {one.bic(points) - two.bic(points):.0f} (positive favours two; large clusters favour two easily, so read it with the tests below)')
for k in (0, 1):
    seen, expected, foreign = foreign_spikes(times[half == k], RATE_HZ)
    print(f'half {k}: {np.sum(half == k)} spikes ({np.mean(half == k):.0%}), median amplitude {np.median(amplitudes[picked][half == k]):.1f}, '
          f'own foreign spikes {100 * foreign:.1f}% ({seen}/{expected:.1f} pairs)')
between = lags_within(times[half == 0], times[half == 1], int(0.05 * RATE_HZ))
print('between the halves: ' + centre_line(between))

axis = two.means_[1] - two.means_[0]
along = points @ axis / np.linalg.norm(axis)
fig, axes = plt.subplots(1, 3, figsize=(15, 4), facecolor='white')
for k, colour in [(0, 'tab:blue'), (1, 'tab:orange')]:
    axes[0].hist(along[half == k], bins=80, color=colour, alpha=0.6)
    axes[1].scatter(times[half == k] / RATE_HZ / 60, amplitudes[picked][half == k], s=1, linewidths=0, color=colour)
axes[0].set_xlabel('feature space, along the line joining the halves')
axes[1].set_xlabel('time (min)')
axes[1].set_ylabel('Kilosort amplitude')
edges = np.arange(-150, 151, 7.5)
axes[2].bar(edges[:-1] / RATE_HZ * 1000, np.histogram(between, bins=edges)[0], width=0.25, align='edge', color='gray')
axes[2].set_xlabel('lag between the halves (ms)')
fig.tight_layout()
fig.savefig(out, dpi=100)
