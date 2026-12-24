"""几个脚本共用的小东西：读参数、换坐标、搭网格、认身体。只用 Blender 自带的 bpy 和 numpy。

坐标有两套，别弄混：
  宝宝的（也是 .glb 里的）：y 朝上，z 朝前。这里的代码都用这一套。
  Blender 的：z 朝上，脸朝 -y。只在存进 Blender 那一下换过去。
"""
import argparse
import gzip
import json
import os
import sys
import tempfile

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = json.load(open(os.path.join(HERE, 'baby.json'), encoding='utf-8'))
BONES = list(SIZES['bones'])
RIG, DUMMY, CLOTHES = 'baby_rig', 'dummy', 'clothes'


def parse(parser: argparse.ArgumentParser):
    """blender -b -P 某.py -- 参数 和 python3 某.py 参数，两种写法都认。"""
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    return parser.parse_args(argv)


def open_blend(path):
    if not os.path.exists(path):
        raise SystemExit(f'没有这个文件：{path}')
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path))
    if CLOTHES not in bpy.data.collections or RIG not in bpy.data.objects:
        raise SystemExit(f'{path} 不是起好的底子。先跑 scripts/base.py，衣服做在那个 .blend 里')


def save_blend(path):
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)


def to_blender(p):
    p = np.asarray(p, float)
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)


def to_baby(p):
    p = np.asarray(p, float)
    return np.stack([p[..., 0], p[..., 2], -p[..., 1]], -1)


def collection(name):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


def add_mesh(name, verts, faces, where, uv=None, smooth=True):
    """verts、uv 按宝宝的坐标给；uv 一个点一个。"""
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    me = bpy.data.meshes.new(name)
    me.from_pydata(to_blender(verts).tolist(), [], [[int(i) for i in f] for f in faces])
    if uv is not None:
        layer = me.uv_layers.new(name='UVMap')
        corner = np.empty(len(me.loops), 'i4')
        me.loops.foreach_get('vertex_index', corner)
        layer.data.foreach_set('uv', np.asarray(uv, 'f4')[corner].ravel())
    if smooth:
        me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool))
    me.update()
    obj = bpy.data.objects.new(name, me)
    where.objects.link(obj)
    return obj


def bind(obj, weights):
    """weights：{骨头名: 每个点占几成}。"""
    for bone, w in weights.items():
        g = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
        w = np.broadcast_to(np.asarray(w, float), (len(obj.data.vertices),))
        for i in np.where(w > 1e-4)[0]:
            g.add([int(i)], float(w[i]), 'REPLACE')
    rig = bpy.data.objects.get(RIG)
    if rig is not None:
        obj.parent = rig
        if not any(m.type == 'ARMATURE' for m in obj.modifiers):
            obj.modifiers.new('rig', 'ARMATURE').object = rig
    return obj


def arm_share(p):
    """袖子上的点：靠身子那头跟身子，往指尖慢慢全归胳膊。游戏里就是照这条线重算袖子的。"""
    a = SIZES['arm_line']
    root, tip = np.array(a['root']), np.array(a['tip'])
    d = tip - root
    q = np.asarray(p, float) * 1.
    q[..., 0] = np.abs(q[..., 0])
    s = ((q - root) @ d) / (d @ d)
    t = np.clip((s - a['from']) / (a['to'] - a['from']), 0, 1)
    return t * t * (3 - 2 * t)


def mesh_of(obj, pose=False):
    """拿到一件东西最后的样子（修改器都算上，骨架不算）：点、三角面，宝宝的坐标。"""
    off = [m for m in obj.modifiers if m.type == 'ARMATURE' and m.show_viewport and not pose]
    for m in off:
        m.show_viewport = False
    e = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = e.to_mesh()
    me.calc_loop_triangles()
    v = np.empty(len(me.vertices) * 3)
    f = np.empty(len(me.loop_triangles) * 3, 'i4')
    me.vertices.foreach_get('co', v)
    me.loop_triangles.foreach_get('vertices', f)
    e.to_mesh_clear()
    for m in off:
        m.show_viewport = True
    v = np.c_[v.reshape(-1, 3), np.ones(len(v) // 3)] @ np.array(obj.matrix_world).T
    return to_baby(v[:, :3]), f.reshape(-1, 3)


def solids(names=None):
    """假人（或者真身体）身上的每一块，回 [(点, 面), …]。names 只要哪几块。"""
    c = bpy.data.collections.get(DUMMY)
    objs = [o for o in (c.objects if c else []) if o.type == 'MESH']
    if names:
        objs = [o for o in objs if any(n in o.name for n in names)]
    return [mesh_of(o) for o in objs]


def glb_path(path):
    """.glb.gz 先解开，回一个能直接导入的 .glb 路径。"""
    raw = open(path, 'rb').read()
    if raw[:2] != b'\x1f\x8b':
        return path
    out = os.path.join(tempfile.mkdtemp(), 'body.glb')
    with open(out, 'wb') as f:
        f.write(gzip.decompress(raw))
    return out


def paint_plain(name, rgb, rough=.9):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*rgb, 1)
    b.inputs['Roughness'].default_value = rough
    m.diffuse_color = (*rgb, 1)
    return m
