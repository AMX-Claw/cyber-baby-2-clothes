"""裁布：一片布、一条带子、一块补丁、一颗包扣。带子、补丁的边是卷圆的，厚多少、鼓多少都能调。

每块布都带着自己摊平的样子（flat，单位跟身上一样大），画的时候照真实大小画，针脚才不会忽大忽小。
"""
import numpy as np

from .skin import smooth_rows, unit


class Piece:
    """name 零件名（几块布同名，最后并成一个零件）；look 用哪种画法；line 要不要沿边另铺一条描边。"""

    def __init__(self, name, verts, faces, flat, look, **more):
        self.name, self.look = name, look
        self.v, self.f, self.flat = np.asarray(verts, float), np.asarray(faces, int), np.asarray(flat, float)
        self.lines = []
        self.weights = None
        self.__dict__.update(more)
        self.n = normals(self.v, self.f)

    def flip(self):
        self.f = self.f[:, ::-1]
        self.n = -self.n
        return self

    def face_from(self, c):
        """让正面背着 c 点。"""
        return self if (self.n * (self.v - np.asarray(c))).sum(1).mean() > 0 else self.flip()

    def moved(self, v):
        self.v = np.asarray(v, float)
        self.n = normals(self.v, self.f)
        return self


def normals(v, f):
    """点在同一个地方的，朝向也合成一样的，不然接缝那儿会有一道棱。"""
    same = np.unique(np.round(v, 5), axis=0, return_inverse=True)[1].ravel()
    n = np.zeros((same.max() + 1, 3))
    c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    for i in range(3):
        np.add.at(n, same[f[:, i]], c)
    return unit(n)[same]


def grid_faces(nu, nv):
    i, j = np.meshgrid(np.arange(nu - 1), np.arange(nv - 1), indexing='ij')
    a = (i * nv + j).ravel()
    return np.concatenate([np.stack([a, a + nv, a + 1], 1), np.stack([a + nv, a + nv + 1, a + 1], 1)])


def facing(g, out):
    """沿边那条细描边：点和面，正面朝外。"""
    v, f = g.reshape(-1, 3), grid_faces(*g.shape[:2])
    c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    return (v, f) if (c * np.asarray(out)[f[:, 0] // 2]).sum() > 0 else (v, f[:, ::-1])


def run(p, axis=0):
    """沿着一串点走了多远。"""
    d = np.linalg.norm(np.diff(p, axis=axis), axis=-1)
    return np.concatenate([np.zeros_like(np.take(d, [0], axis)), np.cumsum(d, axis)], axis)


def sheet(name, grid, flat, look, **more):
    """一片布。grid [横, 竖, 3] 是每个格点在哪，flat [横, 竖, 2] 是摊平了在哪。"""
    nu, nv = grid.shape[:2]
    return Piece(name, grid.reshape(-1, 3), grid_faces(nu, nv), flat.reshape(-1, 2), look, shape=(nu, nv), **more)


def ribbon(name, path, out, wide, thick, look, closed=False, rows=9, taper=0., line=False, **more):
    """一条带子、一道包边：沿 path 走，out 是朝外的方向。taper 是两头多长一段收圆。"""
    p, o = np.asarray(path, float), unit(out)
    t = np.roll(p, -1, 0) - np.roll(p, 1, 0) if closed else np.gradient(p, axis=0)
    t = unit(t)
    side = unit(np.cross(o, t))
    o = unit(np.cross(t, side))
    if closed:
        p, o, side = (np.concatenate([a, a[:1]]) for a in (p, o, side))
    s = run(p)
    q = np.linspace(-1, 1, rows)
    q = np.sign(q) * np.abs(q) ** .72
    high = (1 - np.abs(q) ** 3) ** (1 / 3)
    w = np.full(len(p), wide / 2)
    h = np.full(len(p), thick)
    if taper and not closed:
        e = np.clip(np.minimum(s, s[-1] - s) / taper, 0, 1)
        e = np.sqrt(np.maximum(0, 1 - (1 - e) ** 2))
        w, h = w * (.12 + .88 * e), h * (.05 + .95 * e)
    g = p[:, None] + side[:, None] * (w[:, None] * q)[..., None] + o[:, None] * (h[:, None] * high)[..., None]
    flat = np.stack(np.broadcast_arrays(s[:, None], (q * wide / 2)[None]), -1)
    r = sheet(name, g, flat, look, length=s[-1], wide=wide, **more)
    if (r.n.reshape(g.shape)[:, rows // 2] * o).sum() < 0:
        r.flip()
    if line:
        for sg in (-1, 1):
            e = p + side * (sg * w)[:, None] + o * thick * .22
            r.lines.append(facing(np.stack([e - side * sg * .003, e + side * sg * .007], 1), o))
    return r


def rounded(corners, n=96, r=.02):
    """几个角连成一圈，角磨圆。"""
    c = np.asarray(corners, float)
    c = np.concatenate([c, c[:1]])
    s = run(c)
    g = np.arange(n) / n * s[-1]
    p = np.stack([np.interp(g, s, c[:, i]) for i in range(2)], 1)
    return smooth_rows(p, r / s[-1] * n, wrap=True)


def patch(name, edge, surface, thick, look, puff=0., lip=.014, sink=.02, line=True, **more):
    """一块补丁、一个口袋：edge 是平面上的外形，surface(x, y, 垫多高) 说落在哪。边上卷圆，中间鼓起 puff。"""
    e = np.asarray(edge, float)
    c = e.mean(0)
    far = np.linalg.norm(e - c, axis=1).mean()
    k = min(lip * 1.35 / far, .6)
    t = np.concatenate([np.linspace(0, 1 - k, 7), 1 - np.array([.8, .55, .3, .12, 0]) * lip / far])
    flat = c + (e - c) * t[:, None, None]
    edge_far = (1 - t) * far
    h = thick * np.sqrt(np.maximum(0, 1 - (1 - np.clip(edge_far / lip, 0, 1)) ** 2)) + puff * (1 - t ** 2)
    p, n = surface(flat[..., 0], flat[..., 1])
    g = np.concatenate([p + n * h[:, None, None], (p[-1] - n[-1] * sink)[None]])
    flat = np.concatenate([flat, (c + (e - c) * (1 + (thick + sink) / far))[None]])
    g, flat = (np.concatenate([a, a[:, :1]], 1) for a in (g, flat))
    r = sheet(name, g, flat, look, edge=e, **more)
    if (r.n.reshape(g.shape)[1:5, :-1] * n[1:5]).sum() < 0:
        r.flip()
    if line:
        u = unit(e - c)
        rim = []
        for d in (-.003, .007):
            q, m = surface(e[:, 0] + u[:, 0] * d, e[:, 1] + u[:, 1] * d)
            rim.append(q + m * thick * .25)
        rim = np.stack(rim, 1)
        r.lines.append(facing(np.concatenate([rim, rim[:1]]), np.concatenate([m, m[:1]])))
    return r


def bean(name, at, out, size, high, look, wide=1., **more):
    """一颗布包的小圆扣，像颗豆子。at 是贴在哪，out 朝哪。"""
    n = unit(out)
    x = unit(np.cross([0, 1., 0], n))
    y = np.cross(n, x)
    a = np.linspace(0, 2 * np.pi, 33)
    e = np.linspace(0, np.pi * .80, 14)
    ring = np.sin(e)[:, None]
    up = (np.cos(e) + .35)[:, None]
    dent = 1 - .10 * np.exp(-(e / .35) ** 2)[:, None]
    g = np.asarray(at) + ((np.cos(a) * ring * wide)[..., None] * x + (np.sin(a) * ring)[..., None] * y) * size + (up * dent)[..., None] * n * high
    flat = np.stack([np.cos(a) * e[:, None], np.sin(a) * e[:, None]], -1) * size
    return sheet(name, g, flat, look, size=size, **more).face_from(np.asarray(at))
