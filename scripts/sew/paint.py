"""画布料：布纹、针脚、软影子、磨白，一层一层叠上去，要哪层用哪层。

每块布摊平了画，尺寸跟身上一样，所以一针多长、线多粗都是真的。颜色一律 0 到 1。
"""
import numpy as np
from mathutils.bvhtree import BVHTree

from .skin import tree, unit

SHADOW = np.array([.77, .60, .47])                    # 暗处偏什么颜色，这里是暖棕，想换改这一行
WARM = np.array([1., .99, .95])


def color(s):
    return np.array([int(s[i:i + 2], 16) for i in (1, 3, 5)], float) / 255


def mix(a, b, t):
    return a + (b - a) * np.asarray(t)[..., None]


def ease(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def blur(a, r, r2=None):
    """揉开。r 是左右揉几个点，r2 是上下。"""
    a = np.asarray(a, float)
    r, r2 = max(r, .3), max(r2 or r, .3)
    py, px = (min(int(q * 3) + 2, s - 1) for q, s in ((r2, a.shape[0]), (r, a.shape[1])))
    b = np.pad(a, ((py, py), (px, px)), mode='reflect')
    fy, fx = np.fft.fftfreq(b.shape[0])[:, None], np.fft.rfftfreq(b.shape[1])[None]
    k = np.exp(-2 * np.pi ** 2 * ((fy * r2) ** 2 + (fx * r) ** 2))
    out = np.fft.irfft2(np.fft.rfft2(b) * k, b.shape)
    return out[py:py + a.shape[0], px:px + a.shape[1]]


def bigger(a, h, w):
    """小图放大，中间补匀。"""
    y = np.clip((np.arange(h) + .5) / h * a.shape[0] - .5, 0, a.shape[0] - 1.001)
    x = np.clip((np.arange(w) + .5) / w * a.shape[1] - .5, 0, a.shape[1] - 1.001)
    i, j = y.astype(int), x.astype(int)
    u, v = y - i, x - j
    if a.ndim == 3:
        u, v = u[:, None, None], v[None, :, None]
    else:
        u, v = u[:, None], v[None]
    i2, j2 = np.minimum(i + 1, a.shape[0] - 1), np.minimum(j + 1, a.shape[1] - 1)
    top = a[i][:, j] * (1 - v) + a[i][:, j2] * v
    low = a[i2][:, j] * (1 - v) + a[i2][:, j2] * v
    return top * (1 - u) + low * u


class Cloth:
    """一块摊平的布。x 往右、y 往上，都是皮皮的单位；bump 是布面高低，最后变成凹凸图。"""

    def __init__(self, piece, dens, low=70):
        self.p, self.d = piece, dens
        pad = 5 / dens
        self.lo, self.hi = piece.flat.min(0) - pad, piece.flat.max(0) + pad
        self.w, self.h = (int(np.ceil(q * dens)) for q in self.hi - self.lo)
        self.x, self.y = np.meshgrid(self.lo[0] + (np.arange(self.w) + .5) / dens, self.hi[1] - (np.arange(self.h) + .5) / dens)
        self.bump = np.zeros((self.h, self.w))
        self._where(min(low, dens))

    def _where(self, low):
        """每一点穿在身上是在哪儿、朝哪。先粗算一遍再放大。"""
        size = self.hi - self.lo
        w, h = (max(6, int(np.ceil(q * low))) for q in size)
        x, y = np.meshgrid(self.lo[0] + (np.arange(w) + .5) / w * size[0], self.hi[1] - (np.arange(h) + .5) / h * size[1])
        flat, f = self.p.flat, self.p.f
        t = BVHTree.FromPolygons(np.c_[flat, 0 * flat[:, 0]].tolist(), f.tolist())
        at, tri = np.empty((h * w, 2)), np.empty(h * w, int)
        for k, (a, b) in enumerate(zip(x.ravel(), y.ravel())):
            q, _, i, _ = t.find_nearest((a, b, 0))
            at[k], tri[k] = q[:2], i
        a, b, c = (flat[f[tri, i]] for i in range(3))
        cross = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        area = cross(b - a, c - a)
        area = np.where(np.abs(area) < 1e-14, 1e-14, area)
        k1, k2 = cross(at - a, c - a) / area, cross(b - a, at - a) / area
        k0 = 1 - k1 - k2
        put = lambda q: sum(k[:, None] * q[f[tri, i]] for i, k in enumerate((k0, k1, k2)))
        self.low_p, self.low_n, self.low = put(self.p.v), unit(put(self.p.n)), (h, w)
        self.pos = bigger(self.low_p.reshape(h, w, 3), self.h, self.w)
        self.out = unit(bigger(self.low_n.reshape(h, w, 3), self.h, self.w))

    def shade(self, solid, rays=40, far=.20):
        """软影子：每一点往外面半圈打光线，挡得越多越近，就越暗。再看哪儿拱起来、哪儿凹下去。"""
        i = np.arange(rays) + .5
        ph, th = np.arccos(1 - i / rays), np.pi * (1 + 5 ** .5) * i
        half = np.stack([np.sin(ph) * np.cos(th), np.sin(ph) * np.sin(th), np.cos(ph)], 1)
        n, p = self.low_n, self.low_p
        side = unit(np.cross(n, np.where(np.abs(n[:, 1:2]) < .9, [[0, 1., 0]], [[1., 0, 0]])))
        up = np.cross(n, side)
        lit = np.zeros(len(p))
        for h in half:
            d = side * h[0] + up * h[1] + n * h[2]
            hit = np.array([solid.ray_cast(a, b, far)[3] or far for a, b in zip((p + n * .005).tolist(), d.tolist())])
            lit += (1 - (1 - hit / far) ** .8) * h[2]
        self.light = np.clip(bigger(blur((lit / half[:, 2].sum()).reshape(self.low), .8), self.h, self.w), 0, 1)
        self.ridge = np.zeros((self.h, self.w))
        for r, k in ((.022, 160), (.06, 80)):
            soft = np.dstack([blur(self.pos[..., c], r * self.d) for c in range(3)])
            self.ridge += ((self.pos - soft) * self.out).sum(-1) * k
        return self

    def noise(self, size, seed, wide=1, tall=1):
        n = np.random.default_rng(seed).normal(size=(self.h, self.w))
        n = blur(n, size * self.d * wide, size * self.d * tall)
        return n / (n.std() + 1e-9)


# ── 一样一样的画法 ──
def cotton(c, base, seed=1, bold=1.):
    """棉布：一上一下的纱，几根粗细不匀，一片一片洗得深浅不一。"""
    step = .0115
    a, b = np.sin(c.x / step * np.pi), np.sin(c.y / step * np.pi)
    weave = .5 + .5 * a * b
    yarn = c.noise(.004, seed, .4, 7) * .5 + c.noise(.004, seed + 1, 7, .4) * .5
    wash = c.noise(.09, seed + 2) * .5 + c.noise(.03, seed + 3) * .3
    t = np.clip(.16 * (1 - weave) + .07 * yarn + .06 * wash, -.2, .7) * bold
    c.bump += (weave * .5 + yarn * .15) * .0009
    rgb = np.broadcast_to(base, (c.h, c.w, 3))
    rgb = rgb * mix(np.ones(3), np.array([.84, .78, .64]), np.clip(t, 0, 1))
    return np.clip(rgb * (1 + np.clip(-t, 0, 1) * .3)[..., None], 0, 1)


def stitches(c, rgb, along, off, thread, step=.032, size=.0055, fill=.6, deep=1.):
    """一道针脚。along 是沿着线走了多远，off 是离线多远。每一针圆头圆脑，布在针眼那儿陷下去一点。"""
    f = (along / step) % 1 - .5
    dx = np.maximum(np.abs(f * step) - (step * fill / 2 - size), 0)
    d = np.hypot(dx, off)
    soft = 1.1 / c.d
    k = ease(size + soft, size - soft, d)
    rgb = rgb * mix(np.ones(3), SHADOW, np.exp(-(d / (size * 2.2)) ** 2) * .55 * deep)
    line = np.clip(thread * (1 + .16 * np.clip(-off / size, -1, 1))[..., None], 0, 1)
    c.bump += -.0035 * deep * np.exp(-(off / (size * 3)) ** 2) + .004 * np.sqrt(np.clip(1 - (d / size) ** 2, 0, 1)) * k
    return mix(rgb, line, k * .96)


def seam(c, rgb, off, wide=.0045, dark=.5):
    """两片布缝在一起的那道缝：一条细暗线，两边微微鼓起来。"""
    k = np.exp(-(off / wide) ** 2)
    c.bump += -.005 * k + .003 * np.exp(-((np.abs(off) - wide * 3.2) / (wide * 2)) ** 2)
    return rgb * mix(np.ones(3), SHADOW * .8, k * dark)


def satin(c, rgb, d, along, col):
    """绣上去的一小块：密密的线。d 是离边多远，里面是负的；along 是线往哪边排。"""
    a = 1.2 / c.d
    rgb = rgb * mix(np.ones(3), SHADOW, np.exp(-(np.maximum(d, 0) / .008) ** 2) * .5)
    k = ease(a, -a, d)
    thread = np.sin(along / .0058 * 2 * np.pi)
    c.bump += k * (.004 * ease(0, -.008, d) + .0006 * thread)
    return mix(rgb, np.clip(col * (1 + .07 * thread + 2. * np.clip(-d, 0, .02))[..., None], 0, 1), k)


def finish(c, rgb, deep=.8, worn=.5):
    """最后一层：软影子，凹的地方暗一点，拱起来的地方磨得发白。deep、worn 是画多重。"""
    rgb = rgb * mix(np.ones(3), SHADOW, np.clip((1 - c.light) * deep, 0, 1))
    r = np.clip(c.ridge, -1.6, 1.6)
    rgb = rgb * mix(np.ones(3), SHADOW, np.clip(-r * .2, 0, .26))
    return np.clip(mix(rgb, WARM, np.clip(r * .26 * worn, 0, .4)), 0, 1)


def edge_of(c, edge):
    """补丁、口袋用：每一点离边多远（里面是正的），沿着边走了多远，一圈一共多长。"""
    a, b = edge, np.roll(edge, -1, 0)
    ab = b - a
    long = np.linalg.norm(ab, axis=1)
    s = np.concatenate([[0], np.cumsum(long)])
    q = np.stack([c.x.ravel(), c.y.ravel()], 1)
    best, along, inside = np.full(len(q), 9.), np.zeros(len(q)), np.zeros(len(q), bool)
    for i in range(len(a)):
        t = np.clip(((q - a[i]) @ ab[i]) / (long[i] ** 2 + 1e-12), 0, 1)
        d = np.linalg.norm(q - a[i] - t[:, None] * ab[i], axis=1)
        near = d < best
        best, along = np.where(near, d, best), np.where(near, s[i] + t * long[i], along)
        cut = (a[i, 1] > q[:, 1]) != (b[i, 1] > q[:, 1])
        inside ^= cut & (q[:, 0] < a[i, 0] + (q[:, 1] - a[i, 1]) / np.where(ab[i, 1] == 0, 1e-12, ab[i, 1]) * ab[i, 0])
    shape = c.x.shape
    return np.where(inside, best, -best).reshape(shape), along.reshape(shape), s[-1]


def fit(length, step):
    """把针脚长短调一点点，一圈下来正好收尾。"""
    return length / max(1, round(length / step))


def blocks(pieces, skins):
    """挡光的东西：身子和所有的布。"""
    return tree(list(skins) + [(p.v, p.f) for p in pieces])
