"""猜游戏会把每块零件当成什么：帽子、衣服，还是配饰，配饰戴在哪。

跟游戏后台用的是同一套尺子：看在哪、多大、绑在哪几根骨头上。这里只是先让你心里有数，最后以妈妈那边显示的为准。
"""
import re
import struct

HEAD_Y, NECK, FOOT_Y = 1.0, (.5, .8), .4               # 中间比 1.0 高算头上的；脖子那一段；整件都比 .4 低算脚上的
WRAP, CAP, SMALL, THIN = (1.5, 1.4), (.7, .7), .75, .22  # 左右前后这么宽算绕身子一圈；算盖住头顶；算小件；薄薄一圈
HAND_X, FRONT_Z, BACK_Z, BACK_TOP, GAP = .68, .6, -.35, 1.3, .06
SHOE = (.36, .50)
CALL = {'head': '帽子', 'body': '衣服', 'acc': '配饰', 'side': '头侧', 'neck': '领口', 'back': '背后', 'sling': '斜挎',
        'hand': '手', 'foot': '脚', 'shoe': '鞋', 'other': '别处'}
KIND = {5120: ('b', 1, 127), 5121: ('B', 1, 255), 5122: ('h', 2, 32767), 5123: ('H', 2, 65535), 5125: ('I', 4, 1), 5126: ('f', 4, 1)}


def pick(j, data, i, wide, most=300):
    """隔着取几个点就够看了。"""
    a = j['accessors'][i]
    v = j['bufferViews'][a['bufferView']]
    t, size, full = KIND[a['componentType']]
    step = v.get('byteStride') or size * wide
    at = v.get('byteOffset', 0) + a.get('byteOffset', 0)
    n = min(most, a['count'])
    out = []
    for k in range(n):
        q = struct.unpack_from(f'<{wide}{t}', data, at + step * (0 if n == 1 else k * (a['count'] - 1) // (n - 1)))
        out.append([c / full for c in q] if a.get('normalized') else list(q))
    return out


def turn(n):
    """节点自己的位置、转向、大小，写成 4×4，一行一行放。"""
    if 'matrix' in n:
        m = n['matrix']
        return [[m[r + 4 * c] for c in range(4)] for r in range(4)]
    x, y, z, w = n.get('rotation', [0, 0, 0, 1])
    s, t = n.get('scale', [1, 1, 1]), n.get('translation', [0, 0, 0])
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[r[i][c] * s[c] for c in range(3)] + [t[i]] for i in range(3)] + [[0, 0, 0, 1]]


def times(a, b):
    return [[sum(a[i][k] * b[k][c] for k in range(4)) for c in range(4)] for i in range(4)]


def parts_of(j, data):
    """每块零件：名字、占多大地方、绑在哪几根骨头上各几成。"""
    nodes, out, been = j.get('nodes', []), [], set()
    one = turn({})
    scenes = j.get('scenes') or [{}]
    todo = [(i, one) for i in scenes[j.get('scene', 0)].get('nodes', range(len(nodes)))]
    while todo:
        i, up = todo.pop()
        if i in been:
            continue
        been.add(i)
        n = nodes[i]
        world = times(up, turn(n))
        todo += [(c, world) for c in n.get('children', [])]
        if 'mesh' not in n:
            continue
        skin = j['skins'][n['skin']]['joints'] if 'skin' in n else None
        for p in j['meshes'][n['mesh']]['primitives']:
            m, at = one if skin else world, p['attributes']
            dots = [[sum(m[r][c] * q[c] for c in range(3)) + m[r][3] for r in range(3)] for q in pick(j, data, at['POSITION'], 3)]
            bones = {}
            if skin and 'JOINTS_0' in at and 'WEIGHTS_0' in at:
                for four, ws in zip(pick(j, data, at['JOINTS_0'], 4), pick(j, data, at['WEIGHTS_0'], 4)):
                    for b, w in zip(four, ws):
                        if w > 0:
                            name = nodes[skin[int(b)]].get('name', '')
                            bones[name] = bones.get(name, 0) + w
            whole = sum(bones.values()) or 1
            out.append({'name': str(n.get('name', '')), 'bones': {k: w / whole for k, w in bones.items()},
                        'min': [min(q[r] for q in dots) for r in range(3)], 'max': [max(q[r] for q in dots) for r in range(3)]})
    return out


mid = lambda g, r: (g['min'][r] + g['max'][r]) / 2
wide = lambda g, r: g['max'][r] - g['min'][r]
join = lambda ps: {'min': [min(p['min'][r] for p in ps) for r in range(3)], 'max': [max(p['max'][r] for p in ps) for r in range(3)]}
near = lambda a, b, gap: all(a['min'][r] - gap <= b['max'][r] and b['min'][r] - gap <= a['max'][r] for r in range(3))
around = lambda g: wide(g, 0) >= WRAP[0] and wide(g, 2) >= WRAP[1]


def caps(g):
    over = all(g['min'][r] < 0 < g['max'][r] for r in (0, 2))
    return mid(g, 1) >= HEAD_Y and over and wide(g, 0) >= CAP[0] and wide(g, 2) >= CAP[1]


def bones_of(ps):
    own, all_ = [p for p in ps if p['bones']], {}
    for p in own:
        for k, w in p['bones'].items():
            all_[k] = all_.get(k, 0) + w / len(own)
    return all_


def held_by(bones):
    if not bones:
        return None
    sums = {k: sum(w for b, w in bones.items() if re.search(p, b)) for k, p in (('foot', 'foot'), ('side', 'ear|antenna'), ('back', 'wing'), ('hand', 'arm'))}
    for k, least in (('foot', .6), ('side', .6), ('back', .6), ('hand', .85)):
        if sums[k] > least:
            return k
    return 'trunk'


def spot_of(g):
    x, y, z = (mid(g, r) for r in range(3))
    if g['max'][1] <= FOOT_Y:
        return 'foot'
    if g['max'][2] < BACK_Z and y < BACK_TOP:
        return 'back'
    if y >= HEAD_Y:
        return 'side'
    if abs(x) >= HAND_X and FOOT_Y < y < HEAD_Y:
        return 'hand'
    if NECK[0] <= y <= NECK[1] and (z > FRONT_Z or around(g) or wide(g, 0) >= WRAP[0]):
        return 'neck'
    return 'other'


def look(ps):
    """一堆零件合起来是什么：归哪一排、戴在哪、拿不拿得准。"""
    g, bone = join(ps), held_by(bones_of(ps))
    y = mid(g, 1)
    place = 'up' if g['min'][1] >= NECK[1] else 'down' if g['max'][1] <= HEAD_Y else 'both'
    little = max(wide(g, r) for r in range(3)) <= SMALL or (y >= HEAD_Y and min(wide(g, 0), wide(g, 2)) <= SMALL)
    size = 'head' if caps(g) else 'body' if around(g) and y < HEAD_Y else 'acc' if little else None
    if size == 'head':
        slot, sure = 'head', place == 'up' and bone in ('trunk', 'side', None)
    elif size == 'body':
        slot, sure = 'body', place == 'down' and bone in ('trunk', None)
        if wide(g, 1) <= THIN and y >= NECK[0]:
            slot, sure = 'acc', False                 # 薄薄一圈贴着脖子：围巾还是小披肩，光看形状分不清
    else:
        slot, sure = 'acc', size == 'acc' or (bone == 'foot' and g['max'][1] <= FOOT_Y)
    if slot != 'acc' and all('acc' in p['name'] for p in ps):
        small = [p for p in ps if not around(p)]
        spot = spot_of(join(small) if small else g)
        if small and len(small) < len(ps) and wide(g, 1) > THIN and spot != 'back':
            spot = 'sling'                            # 带子绕身子一圈，又挂着个小东西的，是挎包
        return {'slot': 'acc', 'spot': spot, 'sure': True}
    spot = None
    if slot == 'acc':
        seen = spot_of(g)
        spot = bone if bone in CALL else seen
        if bone in CALL and seen not in (bone, 'other'):
            sure, spot = False, 'other'
    return {'slot': slot, 'spot': spot, 'sure': sure}


def judge(ps):
    r = look(ps)
    if r['spot'] == 'foot':
        say = lambda p: any(re.search(p, q['name'], re.I) for q in ps)
        g = join(ps)
        big = wide(g, 0) > SHOE[0] or wide(g, 2) > SHOE[1]
        r['spot'] = 'shoe' if say('shoe|boot') else 'foot' if say('sock') else 'shoe' if big else 'foot'
    return r


def sort_out(parts):
    """先认大件，挨着大件的扣子、口袋算它身上的；剩下的，挨在一起的算一件，左右一对算一件。"""
    head = [p for p in parts if caps(p)]
    body = [p for p in parts if p not in head and around(p)]
    left = [p for p in parts if p not in head and p not in body]
    sets = []
    for big in (head, body):
        if big:
            box, mine = join(big), list(big)
            for p in list(left):
                own = any(re.search('foot|ear|wing', k) and w > .6 for k, w in p['bones'].items())
                if near(p, box, GAP) and not own:
                    mine.append(p)
                    left.remove(p)
            sets.append(mine)
    loose = []
    for p in left:
        mates = [q for q in loose if any(near(p, o, GAP / 2) for o in q)]
        for m in mates:
            loose.remove(m)
        loose.append([p] + [o for m in mates for o in m])
    while loose:
        a = loose.pop(0)
        g = join(a)
        flip = {'min': [-g['max'][0]] + g['min'][1:], 'max': [-g['min'][0]] + g['max'][1:]}
        twin = next((b for b in loose if near(flip, join(b), 0) and all(abs(wide(g, r) - wide(join(b), r)) < GAP for r in range(3))), None)
        if twin:
            loose.remove(twin)
        sets.append(a + (twin or []))
    out = []
    for ps in sets:
        r = judge(ps)
        lefts, rights = [p for p in ps if p['max'][0] <= 0], [p for p in ps if p['min'][0] >= 0]
        if r['slot'] == 'acc' and lefts and rights and len(lefts) + len(rights) == len(ps):
            one, two = judge(rights), judge(lefts)
            if one['slot'] == 'acc' and one['spot'] == two['spot']:
                r = {'slot': 'acc', 'spot': one['spot'], 'sure': one['sure'] and two['sure']}
        out.append({**r, 'parts': sorted(p['name'] for p in ps)})
    return out
