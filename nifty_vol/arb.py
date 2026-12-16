"""Static-arbitrage checks (pre-registration §5). Callers convert OTM puts to calls first:
C = P + D*(F - K)."""
import numpy as np

from nifty_vol.svi import durrleman_g, svi_w

TICK = 0.05
GRID_N = 201


def butterfly_raw(K, C, tick=TICK) -> tuple[int, int]:
    """(monotonicity, convexity) breaches over strikes sorted ascending; uneven spacing allowed."""
    o = np.argsort(K)
    K, C = np.asarray(K, float)[o], np.asarray(C, float)[o]
    mono = int(np.sum(np.diff(C) > tick))
    if len(K) < 3:
        return mono, 0
    chord = C[:-2] + (C[2:] - C[:-2]) * (K[1:-1] - K[:-2]) / (K[2:] - K[:-2])
    return mono, int(np.sum(C[1:-1] - chord > tick))


def overlap_grid(kr1, kr2, n=GRID_N):
    lo, hi = max(kr1[0], kr2[0]), min(kr1[1], kr2[1])
    return np.linspace(lo, hi, n) if hi > lo else np.empty(0)


def calendar_raw(k1, w1, k2, w2, grid, tol=1e-6) -> int:
    """Grid points where the later expiry's total variance (linear in k) is below the earlier's."""
    i1, i2 = np.argsort(k1), np.argsort(k2)
    a = np.interp(grid, np.asarray(k1)[i1], np.asarray(w1)[i1])
    b = np.interp(grid, np.asarray(k2)[i2], np.asarray(w2)[i2])
    return int(np.sum(b < a - tol))


def calendar_svi(p1, p2, grid, tol=1e-6) -> int:
    return int(np.sum(svi_w(grid, *p2) < svi_w(grid, *p1) - tol))


def butterfly_svi(params, grid) -> int:
    return int(np.sum(durrleman_g(grid, params) < -1e-10))
