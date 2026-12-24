"""自检真拦得住吗？拿一件好衣服，弄坏三种，一种一种试：多一根骨头、贴图没打包、面太多。

  python3 tests/bad_files.py work/my_coat.glb work/bad
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
from check import check


def load(path):
    b = open(path, 'rb').read()
    n = struct.unpack_from('<I', b, 12)[0]
    return json.loads(b[20:20 + n]), b[28 + n:]


def save(path, j, data):
    data += b'\0' * (-len(data) % 4)
    j['buffers'][0]['byteLength'] = len(data)
    s = json.dumps(j, ensure_ascii=False).encode()
    s += b' ' * (-len(s) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546c67, 2, 28 + len(s) + len(data)) + struct.pack('<II', len(s), 0x4e4f534a) + s)
        f.write(struct.pack('<II', len(data), 0x004e4942) + data)


def extra_bone(j, data):
    """尾巴骨头：皮皮没有尾巴。"""
    j['nodes'].append({'name': 'b_tail', 'translation': [0, .3, -.7]})
    root = next(q for q in j['nodes'] if q.get('name') == 'b_root')
    root.setdefault('children', []).append(len(j['nodes']) - 1)
    for s in j['skins']:
        s['joints'].append(len(j['nodes']) - 1)
        a = j['accessors'][s['inverseBindMatrices']]
        v = j['bufferViews'][a['bufferView']]
        at = v.get('byteOffset', 0) + a.get('byteOffset', 0)
        old = data[at:at + 64 * a['count']]
        data += b'\0' * (-len(data) % 4)
        j['bufferViews'].append({'buffer': 0, 'byteOffset': len(data), 'byteLength': len(old) + 64})
        data += old + struct.pack('<16f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, -.3, .7, 1)
        j['accessors'].append({'bufferView': len(j['bufferViews']) - 1, 'componentType': 5126, 'count': a['count'] + 1, 'type': 'MAT4'})
        s['inverseBindMatrices'] = len(j['accessors']) - 1
    return j, data


def loose_picture(j, data):
    """贴图留在自己电脑上，文件里只写了个名字。"""
    j['images'][0] = {'name': 'cloth', 'uri': 'textures/cloth.jpg'}
    return j, data


def too_many_faces(j, data):
    """最大的那块布，同样的面叠上几十遍，叠到四十万以上。"""
    p = max((p for m in j['meshes'] for p in m['primitives']), key=lambda p: j['accessors'][p['indices']]['count'])
    a = j['accessors'][p['indices']]
    v = j['bufferViews'][a['bufferView']]
    size = {5121: 1, 5123: 2, 5125: 4}[a['componentType']]
    at = v.get('byteOffset', 0) + a.get('byteOffset', 0)
    one = data[at:at + size * a['count']]
    k = 400000 * 3 // a['count'] + 1
    data += b'\0' * (-len(data) % 4)
    j['bufferViews'].append({'buffer': 0, 'byteOffset': len(data), 'byteLength': len(one) * k, 'target': 34963})
    j['accessors'].append({**a, 'bufferView': len(j['bufferViews']) - 1, 'byteOffset': 0, 'count': a['count'] * k})
    p['indices'] = len(j['accessors']) - 1
    return j, data + one * k


BAD = {'extra_bone': (extra_bone, 'other_bones'), 'loose_picture': (loose_picture, 'outside'), 'too_many_faces': (too_many_faces, 'too_fine')}

if __name__ == '__main__':
    good, where = sys.argv[-2:]
    os.makedirs(where, exist_ok=True)
    wrong = []
    if check(good).bad:
        sys.exit('这件本来就没过，换一件好的来试')
    for name, (spoil, code) in BAD.items():
        path = os.path.join(where, name + '.glb')
        save(path, *spoil(*load(good)))
        if [c for c, _ in check(path).bad] != [code]:
            wrong.append(name)
    print('✗ 没拦住：' + '、'.join(wrong) if wrong else '✓ 三个坏的都拦下了，好的没误伤。')
    sys.exit(1 if wrong else 0)
