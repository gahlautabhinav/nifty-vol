"""Raw SVI fit per slice and Durrleman's butterfly function (pre-registration §5)."""
import itertools
from typing import NamedTuple

import numpy as np
from scipy.optimize import least_squares


class SVIFit(NamedTuple):
    params: tuple  # (a, b, rho, m, s)
    rmse_iv: float
    n: int


def svi_w(k, a, b, rho, m, s):
    x = np.asarray(k, float) - m
    return a + b * (rho * x + np.sqrt(x * x + s * s))


def _unpack(z):
    # z = (c, b, rho, m, s) with c = a + b*s*sqrt(1 - rho^2) >= 0, so the constraint is a bound
    c, b, rho, m, s = z
    return c - b * s * np.sqrt(1 - rho * rho), b, rho, m, s


def fit_svi(k, w, tau) -> SVIFit | None:
    """Unweighted least squares in total variance from a fixed grid of starting points.
    Constraints b >= 0, |rho| < 1, s > 0, a + b*s*sqrt(1 - rho^2) >= 0. None if n < 8.

    Implementation bounds beyond the pre-registration (they can only raise the RMSE):
    |rho| <= 0.999, s in [1e-4, 5], m in [k_min - 1, k_max + 1]. 12 starting points,
    tolerances 1e-10, at most 500 evaluations per start; all fixed before any NSE fit."""
    k, w = np.asarray(k, float), np.asarray(w, float)
    if len(k) < 8:
        return None
    lo = [0.0, 0.0, -0.999, k.min() - 1.0, 1e-4]
    hi = [np.inf, np.inf, 0.999, k.max() + 1.0, 5.0]
    best = None
    for rho, m, s in itertools.product((-0.7, -0.3, 0.3), (0.0, float(np.median(k))), (0.02, 0.1)):
        z0 = [max(w.min(), 1e-6), 0.1, rho, m, s]
        res = least_squares(lambda z: svi_w(k, *_unpack(z)) - w, z0, bounds=(lo, hi), xtol=1e-10, ftol=1e-10, gtol=1e-10, max_nfev=500)
        if best is None or res.cost < best.cost:
            best = res
    p = tuple(float(v) for v in _unpack(best.x))
    wf = np.maximum(svi_w(k, *p), 0.0)
    rmse = float(np.sqrt(np.mean((np.sqrt(wf / tau) - np.sqrt(w / tau)) ** 2)))
    return SVIFit(params=p, rmse_iv=rmse, n=len(k))


def durrleman_g(k, params):
    a, b, rho, m, s = params
    x = np.asarray(k, float) - m
    r = np.sqrt(x * x + s * s)
    w = a + b * (rho * x + r)
    w1 = b * (rho + x / r)
    w2 = b * s * s / r**3
    return (1 - np.asarray(k) * w1 / (2 * w)) ** 2 - w1 * w1 / 4 * (1 / w + 0.25) + w2 / 2
