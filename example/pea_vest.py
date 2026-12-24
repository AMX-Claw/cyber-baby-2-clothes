"""小例子：豌豆小棉背心。绗缝的豆绿背心，底下一圈会自己垂的荷叶边，胸口三颗豆子扣，兜上绣一只豆荚。

  blender -b -P example/pea_vest.py -- --in work/base.blend --out work/pea_vest.blend

原创的，随便拿去改。先看 make()：一件衣服就是 前片、后片、荷叶边、包边、扣子、口袋 这几样。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import numpy as np
from common import open_blend, parse, save_blend, solids
from sew.cut import bean, patch, ribbon, rounded, run, sheet
from sew.drape import drape
from sew.finish import dress
from sew.paint import color, cotton, ease, edge_of, finish, fit, mix, satin, seam, stitches
from sew.skin import Skin, smooth_rows

# ── 颜色 ──
PEA, LEAF, CREAM, MILK = color('#bdd09d'), color('#8fb163'), color('#fbf1dd'), color('#fff9ec')
HONEY, POD, BEAN = color('#d6a163'), color('#7da352'), color('#a3c86a')

# ── 尺寸，都是照宝宝量着写的 ──
HEM = .355                                             # 背心下摆离地多高
POCKET = np.array([.420, .522])                        # 口袋的正中
CELL = .150                                            # 绗缝的菱形格子多大
WIDE = .87                                             # 摊平的时候，一弧度算多宽


def bell(x):
    return np.exp(-np.asarray(x, float) ** 2)


def neck(a):
    """领口多高：前面从腮红底下走，肩膀上抬过胳膊根，背后从翅膀根底下过。"""
    s = np.abs(np.mod(np.asarray(a) + np.pi, 2 * np.pi) - np.pi)
    return .685 + .155 * bell((s - 1.22) / .44) + .03 * ease(1.9, 2.6, s)


def quilt(x, y):
    """离最近的那道绗线多远（菱形格子），和格子里鼓多高（0 到 1）。"""
    a, b = (x + y) / CELL, (x - y) / CELL
    u, v = (np.abs(q - np.round(q)) * CELL / np.sqrt(2) for q in (a, b))
    return u, v, np.sqrt(np.clip(np.minimum(u, v) / (CELL * .354), 0, 1))


def bodice(skin):
    """背心的前片、后片：贴着身子一圈，绗线那儿陷下去，格子里鼓起来。两片在胳膊底下缝。"""
    out = []
    for mid in (0, np.pi):
        a = np.linspace(-np.pi / 2, np.pi / 2, 145)
        v = np.linspace(0, 1, 22)
        A, V = np.meshgrid(a + mid, v, indexing='ij')
        y = HEM + (neck(A) - HEM) * V
        flat = np.stack([(A - mid) * WIDE, y], -1)
        puff = quilt(A * WIDE, y)[2]
        edge = ease(.05, .24, V) * ease(.96, .84, V) * ease(np.pi / 2, np.pi / 2 - .06, np.abs(A - mid))
        if mid == 0:
            edge = edge * ease(.075, .115, np.abs(A))  # 门襟底下压平，不然会顶出来
        lift = .020 + .024 * puff * (.12 + .88 * edge) + .005 * np.sin(A * 5 + 1) * edge
        g, _ = skin.at(A, y, lift)
        out.append(sheet('vest', g, flat, 'quilted', mid=mid).face_from([0, .5, .02]))
    return out


def frill(skin):
    """荷叶边：上口缝死在背心里，底下的布多裁一点，让它自己垂。"""
    out, pins = [], []
    for k in range(4):                                 # 四片拼一圈，摊平了才摆得进一张小图
        a = np.linspace(k, k + 1, 73) * np.pi / 2 + np.pi / 4
        v = np.linspace(0, 1, 13)
        A, V = np.meshgrid(a, v, indexing='ij')
        y = HEM + .035 - .205 * V
        wave = np.sin(A * 22 + 1.2 * np.sin(A * 3))
        lift = .026 + .125 * V ** .8 + .030 * wave * ease(.05, .8, V)
        g, _ = skin.at(A, np.maximum(y, .10), lift)
        g[..., 1] = y
        flat = np.stack([(A - A[36, 0]) * 1.02, -run(g, 1)], -1)
        out.append(sheet('frill', g, flat, 'dotted').face_from([0, .3, .02]))
        pins.append(ease(.14, .02, V))
    drape(out, pins, solids(['body', 'foot']), loose=.05)
    # 垂好了，再沿着底边卷一道窄边，布才有厚度
    rim = np.concatenate([p.v.reshape(*p.shape, 3)[:-1, -1] for p in out])
    way = np.concatenate([p.n.reshape(*p.shape, 3)[:-1, -1] for p in out])
    rim, way = smooth_rows(rim, 1, wrap=True), smooth_rows(way, 2, wrap=True)
    return out + strips('frill_hem', rim - way * .004, way, .026, .013, 'rolled', k=4)


def loop(skin, y, lift, n=180):
    """绕身子一圈的路线。y 可以是一个数，也可以跟着角度变。"""
    a = np.arange(n) / n * 2 * np.pi - np.pi / 2
    return skin.at(a, y(a) if callable(y) else y + 0 * a, lift)


def strips(name, path, out, wide, thick, look, k=2):
    """一整圈的包边太长，摊平了摆不下，切成 k 条。从胳膊底下开始切，接头不显眼。"""
    r = ribbon(name, path, out, wide, thick, look, closed=True, rows=7)
    nu, nv = r.shape
    g, flat, n = (q.reshape(nu, nv, -1) for q in (r.v, r.flat, r.n))
    cuts = np.linspace(0, nu - 1, k + 1).astype(int)
    made = []
    for i, j in zip(cuts[:-1], cuts[1:]):
        q = sheet(name, g[i:j + 1], flat[i:j + 1], look, length=r.length)
        made.append(q if (q.n * n[i:j + 1].reshape(-1, 3)).sum() > 0 else q.flip())
    return made


def armholes(skin):
    """袖窿：胳膊从背心里伸出来，根上绕一圈奶油包边。"""
    out = []
    t = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    for name, sg in (('r', 1), ('l', -1)):
        x, y = .168 * np.cos(t), .632 + .160 * np.sin(t)
        p, n = skin.at(sg * (1.215 + x / .90), y, .036)
        p, n = smooth_rows(p, 1.5, wrap=True), smooth_rows(n, 3, wrap=True)
        out.append(ribbon(f'arm_bind_{name}', p, n, .048, .024, 'binding', closed=True))
    return out


def placket(skin):
    """门襟：前面正中一条奶油色的，上面三颗豆子扣。"""
    y = np.linspace(HEM + .008, neck(0.) - .006, 40)
    p, n = skin.at(0 * y, y, .031)
    out = [ribbon('placket', p, n, .104, .012, 'placket', line=True)]
    for i, h in enumerate(np.linspace(HEM + .075, neck(0.) - .068, 3)):
        p, n = skin.at(0., h, .046)
        out.append(bean(f'pea_{i + 1}', p, n, .036, .036, 'bean'))
    return out


def pocket(skin):
    """口袋：斜斜地贴在画面右边，兜上绣一只豆荚。"""
    e = rounded([(-.122, .096), (.122, .096), (.128, -.03), (.088, -.100), (-.088, -.100), (-.128, -.03)], 90, .03)
    return patch('pocket', e + POCKET, lambda x, y: skin.front(x, y, .046), .016, 'pocket', puff=.014, lip=.018, sink=.035)


def make(skin):
    p, n = loop(skin, neck, .024)
    top = strips('neck_bind', p, n, .046, .024, 'binding')
    p, n = loop(skin, HEM + .004, .030)
    low = strips('hem_bind', p, n, .050, .026, 'binding')
    return bodice(skin) + frill(skin) + top + low + armholes(skin) + placket(skin) + [pocket(skin)]


# ── 画 ──
def quilted(c):
    rgb = cotton(c, PEA, 11)
    x = c.x + c.p.mid * WIDE
    u, v, _ = quilt(x, c.y)
    for d, along in ((u, x - c.y), (v, x + c.y)):
        rgb = stitches(c, rgb, along / np.sqrt(2), d, mix(PEA, CREAM, .75), step=.0265, size=.0042, fill=.62, deep=.8)
        # 绗线旁边一小截一小截被线拽出来的皱
        pull = np.sin(along / np.sqrt(2) / .0265 * 2 * np.pi + c.noise(.03, 5)) * np.exp(-((d - .012) / .011) ** 2)
        rgb = rgb * (1 - .05 * pull)[..., None]
        c.bump += pull * .0016
    side = np.pi / 2 * WIDE
    for sg in (-1, 1):
        rgb = seam(c, rgb, c.x - sg * side)
    return finish(c, rgb, .85, .8)


def dotted(c):
    """荷叶边：奶油棉布，撒一把小豆点。"""
    rgb = cotton(c, CREAM, 21, .7)
    q = .062
    row = np.round(c.y / (q * .8))
    x = c.x + (row % 2) * q / 2
    d = np.hypot(x - np.round(x / q) * q, c.y - row * q * .8) + c.noise(.01, 8) * .0006
    a = 1.2 / c.d
    rgb = mix(rgb, rgb * PEA * 1.02, ease(.0105 + a, .0105 - a, d))
    return finish(c, rgb, .6, .25)


def rolled(c):
    """荷叶边底下那道窄边：奶油布，上面一排小针脚。"""
    rgb = cotton(c, CREAM, 25, .6)
    step = fit(c.p.length, .028)
    return finish(c, stitches(c, rgb, c.x, c.y - .001, HONEY, step=step, size=.0036, fill=.55, deep=.6), .5, .2)


def binding(c):
    rgb = cotton(c, CREAM, 31, .7)
    tuck = np.sin(c.x / fit(c.p.length, .030) * 2 * np.pi + .8 * np.sin(c.x * 9))
    c.bump += tuck * .0007
    return finish(c, stitches(c, rgb, c.x, c.y + .0135, HONEY, step=fit(c.p.length, .030), size=.0040, deep=.7), .7, .3)


def strip(c):
    rgb = cotton(c, CREAM, 41, .7)
    for sg in (-1, 1):
        rgb = stitches(c, rgb, c.x, c.y - sg * .036, HONEY, step=.029, size=.0042)
    return finish(c, rgb, .8, .4)


def peas(c):
    """豆子扣：布包的，顶上收一个小十字线。"""
    r = np.hypot(c.x, c.y)
    rgb = cotton(c, BEAN, 51, .6) * mix(np.ones(3), np.array([.66, .74, .52]), ease(.022, .066, r) * .75)
    rgb = mix(rgb, color('#dcedb2'), .55 * np.exp(-((c.x + .015) ** 2 + (c.y - .018) ** 2) / .0005))
    for t in (np.pi / 4, -np.pi / 4):
        off = c.x * np.sin(t) - c.y * np.cos(t)
        rgb = stitches(c, rgb, c.x * np.cos(t) + c.y * np.sin(t) + .008, np.where(r < .010, off, 1.), CREAM, step=.016, size=.0030, fill=.95)
    return finish(c, rgb, .8, .5)


def pod(c):
    """口袋：两圈针脚，中间斜着一只绣出来的豆荚，露三颗豆。"""
    d, s, total = edge_of(c, c.p.edge)
    rgb = cotton(c, MILK, 61, .7)
    rgb = stitches(c, rgb, s, d - .017, HONEY, step=fit(total, .029), size=.0044)
    t = np.radians(24)
    x, y = c.x - POCKET[0], c.y - POCKET[1] + .002
    x, y = x * np.cos(t) + y * np.sin(t), -x * np.sin(t) + y * np.cos(t)
    half = .086
    fat = .034 * np.sqrt(np.clip(1 - (x / half) ** 2, 0, 1)) ** 1.3 + .001
    bend = .010 * (x / half) ** 2
    shell = np.maximum(np.abs(y - bend) - fat, np.abs(x) - half) * .8
    rgb = satin(c, rgb, shell, y * 1.0 + x * .5, POD)
    for i in (-1, 0, 1):
        r = .0195 if i == 0 else .0165
        rgb = satin(c, rgb, np.hypot(x - i * .036, y - .002) - r, x - y, BEAN if i else color('#bcd98a'))
    tail = np.hypot(np.maximum(np.abs(x + half + .008) - .012, 0), y - .010) - .0045
    return finish(c, satin(c, rgb, tail, x, POD), .8, .5)


LOOKS = {'quilted': quilted, 'dotted': dotted, 'rolled': rolled, 'binding': binding, 'placket': strip, 'bean': peas, 'pocket': pod}

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--in', dest='src', required=True, help='base.py 起好的底子')
    ap.add_argument('--out', default='pea_vest.blend')
    ap.add_argument('--width', type=int, default=1024, help='贴图多宽')
    a = parse(ap)
    open_blend(a.src)
    dress(make(Skin()), LOOKS, width=a.width, dens=a.width * .33)
    save_blend(a.out)
    print(f'缝好了：{a.out}')
