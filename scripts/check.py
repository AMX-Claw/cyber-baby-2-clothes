"""自检：交出去之前先过一遍，规矩跟游戏收件的那一套一样。只用 Python 自带的东西，什么都不用装。

  python3 scripts/check.py work/my_coat.glb
  没有 python3 就用 Blender 的：blender -b -P scripts/check.py -- work/my_coat.glb

✗ 游戏不收，一定要改    ! 收，可是穿上会怪    ✓ 没事
有 ✗ 就退出码 1。
"""
import gzip
import json
import os
import re
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guess import CALL, parts_of, sort_out

MB = 1048576
MAX_SEND, MAX_OPEN, MAX_LIST = 6 * MB, 40 * MB, 2 * MB
MAX_FACES, GOOD_FACES = 400000, 100000
MAX_TEX, GOOD_TEX = 4096, 1024
MAX_PARTS, MAX_PIECES, MAX_NAMES = 200, 6, 700
AT = {k: v['at'] for k, v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pipi.json'), encoding='utf-8'))['bones'].items()}
BONES = list(AT)
FLESH = re.compile(r'^(ink_|fur_)?(dummy_.*|body|face|mouth|blush|antenna|(eye|hand|foot|ear|wing)_[lr](_fluff)?)([._]\d+)?$', re.I)
HOW = 'Blender 里用 scripts/export.py 导出就对了（手动导：文件 → 导出 → glTF 2.0，格式选 glTF Binary）'


class Stop(Exception):
    """不收，后面也不用看了。"""


class Report:
    def __init__(self):
        self.bad, self.odd = [], []

    def no(self, code, text):
        self.bad.append((code, text))
        print(f'✗ [{code}] {text}')

    def hmm(self, text):
        self.odd.append(text)
        print(f'! {text}')

    @staticmethod
    def ok(text):
        print(f'✓ {text}')


def open_up(raw, name):
    """压过的先解开，一段一段解，大过头就停。"""
    if not raw:
        raise Stop('empty', '文件是空的')
    if raw[:2] == b'\x1f\x8b':
        d = zlib.decompressobj(31)
        try:
            raw = d.decompress(raw, MAX_OPEN + 1)
        except zlib.error:
            raise Stop('broken', '压缩包坏了，重新导出一次')
    if len(raw) > MAX_OPEN:
        raise Stop('too_big', f'解开以后超过 {MAX_OPEN // MB}MB。贴图缩到 1024，面数减一半')
    ext = os.path.splitext(name)[1].lower()
    if raw[:4] == b'PK\x03\x04':
        raise Stop('zipped', '这是压缩包，手机上拆不开。直接给里面那一个 .glb')
    if raw[:7] == b'BLENDER' or raw[:4] == b'\x28\xb5\x2f\xfd' or ext == '.blend':
        raise Stop('raw_project', f'这是 .blend 工程，游戏打不开。{HOW}')
    if raw[:4] != b'glTF':
        raise Stop('not_glb', f'不是 .glb（{ext or "没有后缀"}）。{HOW}')
    return raw


def read(raw):
    try:
        n, kind = struct.unpack_from('<II', raw, 12)
        version, whole = struct.unpack_from('<II', raw, 4)
        if version != 2 or kind != 0x4e4f534a or 20 + n > len(raw) or whole > len(raw):
            raise ValueError
        j = json.loads(raw[20:20 + n])
        if not isinstance(j, dict):
            raise ValueError
    except (ValueError, struct.error):
        raise Stop('broken', '打不开，像是没导完或者没传完，重新导出一次')
    if n > MAX_LIST:
        raise Stop('broken', '零件清单大过 2MB，多半是零件太碎了，合一合')
    return j, raw[28 + n:]


def pic_size(b):
    """只看图片开头几个字节，回 (宽, 高)。"""
    if b[:8] == b'\x89PNG\r\n\x1a\n':
        return struct.unpack('>II', b[16:24])
    if b[:4] == b'RIFF' and b[8:12] == b'WEBP':
        k = b[12:16]
        if k == b'VP8X':
            return 1 + int.from_bytes(b[24:27], 'little'), 1 + int.from_bytes(b[27:30], 'little')
        if k == b'VP8L':
            n = int.from_bytes(b[21:25], 'little')
            return 1 + (n & 0x3fff), 1 + (n >> 14 & 0x3fff)
        return struct.unpack('<H', b[26:28])[0] & 0x3fff, struct.unpack('<H', b[28:30])[0] & 0x3fff
    i = 2
    while b[:3] == b'\xff\xd8\xff' and i + 9 < len(b) and b[i] == 0xff:
        if b[i + 1] == 0xff:
            i += 1
            continue
        if 0xc0 <= b[i + 1] <= 0xcf and b[i + 1] not in (0xc4, 0xc8, 0xcc):
            h, w = struct.unpack('>HH', b[i + 5:i + 9])
            return w, h
        i += 2 + struct.unpack('>H', b[i + 2:i + 4])[0]
    return None


def look_file(r, raw, sent):
    if sent > MAX_SEND:
        r.no('too_big', f'压过以后还有 {sent / MB:.1f}MB，最多 {MAX_SEND // MB}MB。贴图缩到 1024、存成 JPG，面数减一减')
    else:
        r.ok(f'大小：手机压过传 {sent / MB:.2f}MB（最多 6），解开 {len(raw) / MB:.2f}MB（最多 40）')


def look_inside(r, j, data):
    rows = lambda k: j.get(k) if isinstance(j.get(k), list) else []
    out = [q['uri'][:40] for k in ('buffers', 'images') for q in rows(k) if isinstance(q.get('uri'), str) and not q['uri'].startswith('data:')]
    if out:
        r.no('outside', f'贴图或数据没打包进来，引着外面的文件：{"、".join(out[:4])}。{HOW}')
    else:
        r.ok('贴图都打包在里面')
    need = [q for q in rows('extensionsRequired') if re.search('draco|meshopt|basisu', q, re.I)]
    if need:
        r.no('packed', f'用了游戏不认的压缩：{"、".join(need)}。导出时把压缩关掉')

    acc, faces = rows('accessors'), 0
    for m in rows('meshes'):
        for p in m.get('primitives', []):
            k = p.get('indices', p.get('attributes', {}).get('POSITION'))
            faces += acc[k]['count'] // 3 if k is not None else 0
    if not faces:
        r.no('nothing', '文件里一个面都没有。导出时是不是只选了骨头？')
    elif faces > MAX_FACES:
        r.no('too_fine', f'一共 {faces} 个三角面，最多 {MAX_FACES}。用「精简」（Decimate）减到 10 万以下')
    elif faces > GOOD_FACES:
        r.hmm(f'{faces} 个三角面，收是收，手机会吃力，建议 10 万以下')
    else:
        r.ok(f'{faces} 个三角面')

    views, big = rows('bufferViews'), 0
    for im in rows('images'):
        if im.get('bufferView') is None:
            continue
        v = views[im['bufferView']]
        size = pic_size(data[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']])
        big = max(big, *size) if size else big
    if big > MAX_TEX:
        r.no('big_texture', f'贴图长边 {big}，最多 {MAX_TEX}，一般 {GOOD_TEX} 就够')
    elif big > GOOD_TEX:
        r.hmm(f'贴图长边 {big}，建议 {GOOD_TEX}')
    elif big:
        r.ok(f'贴图长边 {big}')
    else:
        r.hmm('一张贴图都没有。纯色的布看着像塑料，画点布纹和针脚吧')


def look_bones(r, j):
    nodes, skins = j.get('nodes', []), j.get('skins', [])
    used = [str(nodes[k].get('name', '')) for s in skins for k in s.get('joints', [])]
    odd = sorted(set(used) - set(BONES))
    if odd:
        r.no('other_bones', f'绑了皮皮没有的骨头：{"、".join(odd[:6])}。只有这几根，别改名别另加：{"、".join(BONES)}')
        return
    if not skins:
        r.hmm('没绑骨头。收是收，皮皮一动，衣服就留在原地了')
        return
    up = {c: i for i, q in enumerate(nodes) for c in q.get('children', [])}
    moved = []
    for i, q in enumerate(nodes):
        if q.get('name') in AT:
            p, k = [0, 0, 0], i
            while k is not None:
                p, k = [a + b for a, b in zip(p, nodes[k].get('translation', [0, 0, 0]))], up.get(k)
            if max(abs(a - b) for a, b in zip(p, AT[q['name']])) > .02:
                moved.append(q['name'])
    if moved:
        r.hmm(f'骨头挪了地方：{"、".join(moved)}。用 base.py 起的那副，别动它')
    else:
        r.ok(f'骨头对得上，绑了 {len(set(used))} 根')


def look_parts(r, parts):
    if len(parts) > MAX_PARTS:
        r.hmm(f'有 {len(parts)} 块零件，超过 {MAX_PARTS} 块游戏就认不出哪件是哪件了，合一合')
    flesh = [p['name'] for p in parts if FLESH.match(p['name'])]
    if flesh:
        r.no('body_inside', f'把假人或者皮皮的身子也带出来了：{"、".join(flesh[:6])}。只导出衣服')
    odd = [p['name'] for p in parts if not re.match(r'^[A-Za-z0-9_.\-]{1,40}$', p['name'])]
    if odd:
        r.hmm(f'零件名字只用英文、数字、下划线，40 个字以内，不然整套拆不开：{"、".join(odd[:4])}')
    lo = [min(p['min'][k] for p in parts) for k in range(3)]
    hi = [max(p['max'][k] for p in parts) for k in range(3)]
    if hi[1] - lo[1] > 4 or max(hi[k] - lo[k] for k in range(3)) < .05:
        r.hmm(f'大小不对劲（高 {hi[1] - lo[1]:.2f}）。皮皮连耳朵高 1.9，单位是米，看看缩放')
    elif lo[1] < -.15 or hi[1] > 2.6 or max(-lo[0], hi[0], -lo[2], hi[2]) > 2:
        r.hmm(f'衣服不在皮皮身上（高 {lo[1]:.2f} 到 {hi[1]:.2f}）。看看是不是躺倒了，或者挪开了')
    if any(p['name'].startswith('ink_') for p in parts):
        r.ok('有描边')
    else:
        r.hmm('没有描边，站在皮皮身上会像没画完')


def look_pieces(r, parts):
    """游戏会把它当成什么。"""
    got = sort_out(parts)
    said = '、'.join(CALL[g['slot']] + (f"（{CALL[g['spot']]}）" if g['spot'] else '') + ('？' if not g['sure'] else '') for g in got)
    r.ok(f'游戏会认成 {len(got)} 件：{said}')
    for g in got:
        if not g['sure']:
            r.hmm(f'「{"、".join(g["parts"][:4])}」拿不准是什么，妈妈传完要在图标上点一下改对')
        if len(','.join(g['parts'])) > MAX_NAMES:
            r.hmm(f'{CALL[g["slot"]]}的零件名字加起来太长了（最多 {MAX_NAMES} 个字），合掉几块，不然整套拆不开')
        for word, slot in (('hat', 'head'), ('acc', 'acc')):
            wrong = [n for n in g['parts'] if word in n]
            if wrong and g['slot'] != slot:
                r.hmm(f'{CALL[g["slot"]]}的零件名字里碰巧有 {word}：{"、".join(wrong[:4])}，会被当成{CALL[slot]}，改个名')
        if g['slot'] == 'head' and not any('hat' in n for n in g['parts']):
            r.hmm('像是帽子，零件名字里要带 hat')
        if g['slot'] == 'acc' and not all('acc' in n for n in g['parts']):
            r.hmm(f'像是配饰，零件名字里要带 acc：{"、".join(g["parts"][:4])}')
    if len(got) > MAX_PIECES:
        r.hmm(f'一个文件里最多 {MAX_PIECES} 件，多的拆成两个文件')


def check(path):
    r = Report()
    print(f'── {os.path.basename(path)}')
    raw = open(path, 'rb').read()
    try:
        sent = len(raw)
        if raw[:4] == b'glTF' and sent >= 65536:
            sent = min(sent, len(gzip.compress(raw, 6)))
        body = open_up(raw, path)
        look_file(r, body, sent)
        j, data = read(body)
        look_inside(r, j, data)
        look_bones(r, j)
        parts = parts_of(j, data)
        if parts:
            look_parts(r, parts)
            look_pieces(r, parts)
    except Stop as e:
        r.no(*e.args)
    except (KeyError, IndexError, TypeError, struct.error) as e:
        r.no('broken', f'清单里有对不上的地方（{type(e).__name__}: {e}），重新导出一次')
    print('没过，照上面的 ✗ 改。' if r.bad else f'全过。{f"有 {len(r.odd)} 处建议看看。" if r.odd else "可以交给妈妈去传了。"}')
    return r


if __name__ == '__main__':
    files = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if not files:
        sys.exit(__doc__)
    sys.exit(1 if any([check(f).bad for f in files]) else 0)
