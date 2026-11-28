"""Spike trains and features of a Kilosort sort folder for the investigation tools; everything is read only."""
import os

import numpy as np
from scipy.stats import poisson

RATE_HZ = 30000


def units_of(spec):
    """Original Kilosort clusters named by a unit spec: '257' or '257+827'."""
    return [int(part) for part in spec.split('+')]


def spike_table(sort):
    """Spike samples and clusters of the sort."""
    return np.load(os.path.join(sort, 'spike_times.npy')).ravel().astype(np.int64), np.load(os.path.join(sort, 'spike_clusters.npy')).ravel()


def rows_of(spike_clusters, clusters):
    """Spike rows of original clusters, in time order."""
    return np.flatnonzero(np.isin(spike_clusters, clusters))


def lags_within(a, b, reach):
    """Lags b - a in samples of every pair of spikes up to reach apart."""
    low, high = np.searchsorted(b, a - reach, side='left'), np.searchsorted(b, a + reach, side='right')
    index = np.repeat(np.arange(len(a)), high - low)
    partner = np.arange((high - low).sum()) - np.repeat(np.cumsum(high - low) - (high - low) - low, high - low)
    return b[partner] - a[index]


def centre_test(lags):
    """The evidence's centre test from lags reaching 50 ms: pairs 0.25-1 ms apart seen, the number expected there from
    the busier 2-10 ms flank and from the 10-50 ms rate, and seen over the larger expectation."""
    ms = np.abs(lags) / RATE_HZ * 1000
    seen = int(np.sum((ms >= 0.25) & (ms <= 1)))
    signed = lags / RATE_HZ * 1000
    flank = max(np.sum((signed >= 2) & (signed <= 10)), np.sum((signed <= -2) & (signed >= -10))) / 8 * 1.5
    wide = np.sum(ms >= 10) / 80 * 1.5
    expected = max(flank, wide)
    return seen, flank, wide, (seen / expected if expected else float('nan'))


def centre_line(lags):
    """The centre test in words."""
    seen, flank, wide, share = centre_test(lags)
    return (f'centre pairs (0.25-1 ms either side): seen {seen}; expected {flank:.1f} from the 2-10 ms flank, {wide:.1f} from the 10-50 ms rate; '
            f'seen/expected {share:.2f}; P(this few or fewer | unrelated, no dip) = {poisson.cdf(seen, max(flank, wide)):.4f}')


def footprints(sort):
    """Peak-to-peak amplitude of every cluster's template on every channel, and the channel positions."""
    templates = np.load(os.path.join(sort, 'templates.npy'), mmap_mode='r')
    unwhiten = np.load(os.path.join(sort, 'whitening_mat_inv.npy'))
    return np.stack([np.ptp(template @ unwhiten, axis=0) for template in templates]), np.load(os.path.join(sort, 'channel_positions.npy'))
