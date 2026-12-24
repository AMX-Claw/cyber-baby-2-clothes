"""量身子：从身子正中往外打光线，记下每个方向的皮在哪。往后每块布都说「绕到哪、多高、往外垫多少」，就不会穿进肉里。

az 是绕身子的角度：0 正前方，+90 度是画面右边，180 度是背后。单位跟皮皮一样，皮皮大约一米六高。
"""
import numpy as np
from mathutils.bvhtree import BVHTree

from common import solids


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(1e-9, np.linalg.norm(v, axis=-1, keepdims=True))


def smooth_rows(a, r, wrap=False, axis=0):
    """顺着一个方向揉平，r 是揉多宽（格子数）。"""
    if r <= 0:
        return np.asarray(a, float)
    n = int(np.ceil(r * 3))
    k = np.exp(-.5 * (np.arange(-n, n + 1) / r) ** 2)
    k /= k.sum()
    a = np.moveaxis(np.asarray(a, float), axis, 0)
    at = np.arange(len(a))
    pick = (lambda i: i % len(a)) if wrap else (lambda i: np.clip(i, 0, len(a) - 1))
    return np.moveaxis(sum(w * a[pick(at + d)] for w, d in zip(k, range(-n, n + 1))), 0, axis)


def join(pieces):
    """几块网格并成一块。"""
    v, f, n = [], [], 0
    for a, b in pieces:
        v.append(np.asarray(a, float))
        f.append(np.asarray(b, int) + n)
        n += len(a)
    return np.concatenate(v), np.concatenate(f)


def tree(pieces):
    v, f = join(pieces)
    return BVHTree.FromPolygons(v.tolist(), f.tolist())


class Skin:
    """身子的两张表：绕着量的一张（做衣服），从头中间往外量的一张（做帽子）。"""
    MID = np.array([0, 0, .02])
    HEAD = np.array([0, .95, .02])
    NA, NY, NE = 240, 160, 120

    def __init__(self):
        self.body = solids(['dummy_body'])
        t = tree(self.body)
        a = np.arange(self.NA) / self.NA * 2 * np.pi
        self.y = np.linspace(.06, 1.5, self.NY)
        out = np.stack([np.sin(a), 0 * a, np.cos(a)], 1)
        self.r = self._table([[(self.MID + [0, y, 0], d) for y in self.y] for d in out], t)
        e = np.linspace(0, np.pi / 2, self.NE)
        up = [[(self.HEAD, d * np.cos(q) + np.array([0, np.sin(q), 0])) for q in e] for d in out]
        self.h = self._table(up, t)
        self.h[:, -1] = self.h[:, -1].mean()

    @staticmethod
    def _table(rays, t, far=4.):
        """从外面往里打，碰到的第一层就是皮。"""
        r = np.array([[far - (t.ray_cast(tuple(o + d * far), tuple(-d))[3] or far) for o, d in row] for row in rays])
        return smooth_rows(smooth_rows(r, 1.5, wrap=True), 1.2, axis=1)

    def _look(self, table, az, k):
        a = np.mod(np.asarray(az, float), 2 * np.pi) / (2 * np.pi) * self.NA
        k = np.clip(np.asarray(k, float), 0, table.shape[1] - 1.001)
        a, k = np.broadcast_arrays(a, k)
        i, j = a.astype(int), k.astype(int)
        u, v = a - i, k - j
        i, i2 = i % self.NA, (i + 1) % self.NA
        return (table[i, j] * (1 - u) + table[i2, j] * u) * (1 - v) + (table[i, j + 1] * (1 - u) + table[i2, j + 1] * u) * v

    def _spot(self, az, y):
        k = (np.asarray(y, float) - self.y[0]) / (self.y[1] - self.y[0])
        r = self._look(self.r, az, k)
        return np.stack(np.broadcast_arrays(r * np.sin(az), y, self.MID[2] + r * np.cos(az)), -1)

    def at(self, az, y, lift=0.):
        """衣服用：绕到 az、离地 y 的那一点，往外垫 lift。回 位置、朝外的方向。"""
        az, y = np.broadcast_arrays(np.asarray(az, float), np.asarray(y, float))
        s = .02
        n = unit(np.cross(self._spot(az, y + s) - self._spot(az, y - s), self._spot(az - s, y) - self._spot(az + s, y)))
        out = np.stack([np.sin(az), 0 * az, np.cos(az)], -1)
        n = n * np.sign((n * out).sum(-1, keepdims=True))
        return self._spot(az, y) + n * np.asarray(lift, float)[..., None], n

    def dome(self, az, el, lift=0.):
        """帽子用：el 从 0（平着往外）到 pi/2（头顶正上方）。"""
        az, el = np.broadcast_arrays(np.asarray(az, float), np.asarray(el, float))
        r = self._look(self.h, az, el / (np.pi / 2) * (self.NE - 1)) + np.asarray(lift, float)
        d = np.stack([np.sin(az) * np.cos(el), np.sin(el), np.cos(az) * np.cos(el)], -1)
        return self.HEAD + d * r[..., None], d

    def az_at(self, x, y):
        """正面看过去想放在 x 的位置，角度该是多少。"""
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
        lo, hi = np.zeros(x.shape), np.full(x.shape, np.pi / 2)
        for _ in range(24):
            m = (lo + hi) / 2
            less = self._spot(m, y)[..., 0] < np.abs(x)
            lo, hi = np.where(less, m, lo), np.where(less, hi, m)
        return np.sign(x) * lo

    def front(self, x, y, lift=0.):
        """衣服用：正面看过去的 (x, y)，往外垫 lift。贴口袋、扣子用这个。"""
        return self.at(self.az_at(x, y), y, lift)
