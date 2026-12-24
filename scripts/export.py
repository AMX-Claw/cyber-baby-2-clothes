"""导出：把 clothes 里的东西做成一个 .glb，贴图打包在里面，绑好十一根骨头，自动加描边。假人和身体不会带出去。

  blender -b -P scripts/export.py -- --in work/my_coat.blend --out work/my_coat.glb

手工做的衣服也走这里：放进 clothes，绑没绑骨头都行，没绑的照名字替你绑（见 SKILL.md「名字」）。
"""
import argparse
import base64
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from common import *
from sew.cut import normals
from sew.finish import ink, weights
from sew.skin import tree

LINE = .0085                                          # 描边多粗


def garments():
    c = bpy.data.collections.get(CLOTHES)
    objs = [o for o in (c.all_objects if c else []) if o.type == 'MESH']
    if not objs:
        raise SystemExit(f'{CLOTHES} 里什么都没有。衣服要放进这个文件夹（collection）里')
    return objs


def see_through(m):
    b = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if m and m.node_tree else None
    return bool(b) and (b.inputs['Alpha'].is_linked or b.inputs['Alpha'].default_value < 1)


def materials(objs, side):
    """没烤成图的花纹导不出去，会变成一片白，先拦下。太大的图缩小。"""
    bad = set()
    for m in {s.material for o in objs for s in o.material_slots if s.material and s.material.node_tree}:
        for n in m.node_tree.nodes:
            if n.type.startswith('TEX_') and n.type != 'TEX_IMAGE' and any(q.is_linked for q in n.outputs):
                bad.add(m.name)
            if n.type == 'TEX_IMAGE' and n.image and max(n.image.size) > side:
                w, h = n.image.size
                k = side / max(w, h)
                n.image = n.image.copy()
                n.image.scale(max(1, round(w * k)), max(1, round(h * k)))
                n.image.pack()
                print(f'  {n.image.name}：{w}×{h} 缩到 {tuple(n.image.size)}')
    if bad:
        raise SystemExit(f'材质 {"、".join(sorted(bad))} 用了算出来的花纹（噪波、砖块这些），导出去会丢。先烤成一张图（Cycles → Bake）')


def settle(o):
    """修改器、缩放旋转都算进网格里，再绑上骨架。"""
    rig = bpy.data.objects[RIG]
    names = [g.name for g in o.vertex_groups]
    for m in list(o.modifiers):
        if m.type == 'ARMATURE':
            o.modifiers.remove(m)
    world = o.matrix_world.copy()
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
    if not me.polygons:
        raise SystemExit(f'{o.name} 是空的，一个面都没有。删掉它，或者看看修改器')
    o.modifiers.clear()
    me.transform(world)
    if world.determinant() < 0:
        me.flip_normals()
    o.data = me
    o.parent = None
    o.matrix_world.identity()
    odd = [n for n in names if n.startswith('b_') and n not in BONES]
    if odd:
        raise SystemExit(f'{o.name} 绑了宝宝没有的骨头：{"、".join(odd)}。只有这几根：{"、".join(BONES)}')
    for g in list(o.vertex_groups):
        if g.name not in BONES:
            o.vertex_groups.remove(g)
    v = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', v)
    v = to_baby(v.reshape(-1, 3))
    loose = [q.index for q in me.vertices if not any(g.weight > 1e-4 for g in q.groups)]
    if len(loose) == len(v):
        bind(o, weights(o.name, v))
        print(f'  {o.name}：没绑骨头，照名字绑到 {"、".join(g.name for g in o.vertex_groups)}')
    elif loose:
        g = o.vertex_groups.get('b_upper') or o.vertex_groups.new(name='b_upper')
        g.add(loose, 1., 'REPLACE')
        print(f'  {o.name}：有 {len(loose)} 个点漏绑了，先跟着身子')
    o.parent = rig
    o.modifiers.new('rig', 'ARMATURE').object = rig
    return v


def outline(o, v, where):
    """描边：整块往外胀一点点，翻个面。游戏里和照片里就露出一圈可可色的细线。"""
    me = o.data
    me.calc_loop_triangles()
    f = np.empty(len(me.loop_triangles) * 3, 'i4')
    me.loop_triangles.foreach_get('vertices', f)
    f = f.reshape(-1, 3)
    _, first, same = np.unique(np.round(v, 5), axis=0, return_index=True, return_inverse=True)
    same = same.ravel()
    n = normals(v, f)[first]
    g = same[f][:, ::-1]
    g = g[(g[:, 0] != g[:, 1]) & (g[:, 1] != g[:, 2]) & (g[:, 0] != g[:, 2])]
    e = add_mesh('ink_' + o.name, v[first] + n * LINE, g, where)
    e.data.materials.append(ink())
    w = {}
    for i, k in enumerate(first):
        for q in me.vertices[k].groups:
            w.setdefault(o.vertex_groups[q.group].name, np.zeros(len(first)))[i] = q.weight
    return bind(e, w)


def room(parts, wide=128, high=64):
    """宝宝有毛。每个方向看一眼布离皮多远，烤成一张小图带上，游戏就知道毛在布底下只能长多长，不会从布里戳出来。"""
    c = np.array([0, .797, .0195])
    u, w = np.meshgrid((np.arange(wide) + .5) / wide, (np.arange(high) + .5) / high)
    a, t = (u - .5) * 2 * np.pi, w * np.pi
    d = np.stack([np.sin(a) * np.sin(t), np.cos(t), np.cos(a) * np.sin(t)], -1).reshape(-1, 3)
    skin, cloth = tree(solids(['dummy_body'])), tree(parts)
    out = np.full(len(d), 255.)
    for i, q in enumerate(d):
        p, n, _, _ = skin.ray_cast(tuple(c + q * 4), tuple(-q))
        if p is None:
            continue
        p, n = np.array(p), np.array(n)
        n = n * np.sign(n @ q)
        for lift, far, k in ((0, .16, 1.), (.35, .075, 1.2)):
            e = n + [0, lift, 0]
            hit = cloth.ray_cast(tuple(p - n * .02), tuple(e / np.linalg.norm(e)), far + .02)[3]
            if hit is not None:
                out[i] = min(out[i], max(0, hit - .02) * 1600 * k)
    g = np.clip(np.round(out), 0, 255).reshape(high, wide)
    e = np.pad(g, 1, mode='edge')
    g = np.min([e[1 + y:high + 1 + y, 1 + x:wide + 1 + x] for y in (-1, 0, 1) for x in (-1, 0, 1)], 0)
    return base64.b64encode(g.astype('u1').tobytes()).decode()


def tidy(path, extras):
    """重排一下清单：衣服都挂在 coat 底下，跟骨头一起挂在 baby 底下。"""
    b = open(path, 'rb').read()
    n = struct.unpack('<I', b[12:16])[0]
    j, rest = json.loads(b[20:20 + n]), b[20 + n:]
    top = next(i for i, q in enumerate(j['nodes']) if q.get('name') == RIG)
    j['nodes'][top]['name'] = 'baby'
    kids = j['nodes'][top]['children']
    worn = [i for i in kids if 'mesh' in j['nodes'][i]]
    j['nodes'].append({'name': 'coat', 'children': worn, 'extras': extras})
    j['nodes'][top]['children'] = [i for i in kids if i not in worn] + [len(j['nodes']) - 1]
    j['asset'] = {'version': '2.0', 'generator': 'cyber-baby-2-clothes'}
    for q in j['nodes'] + j.get('meshes', []):
        if q.get('name') != 'coat':
            q.pop('extras', None)
    s = json.dumps(j, ensure_ascii=False, separators=(',', ':')).encode()
    s += b' ' * (-len(s) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546c67, 2, 20 + len(s) + len(rest)) + struct.pack('<II', len(s), 0x4e4f534a) + s + rest)


def export(path, side=1024, line=True, quality=85):
    objs = garments()
    materials(objs, side)
    where, shapes = objs[0].users_collection[0], {}
    for o in objs:
        shapes[o.name] = settle(o), o
    have = {o.name for o in objs}
    if line:
        for name, (v, o) in list(shapes.items()):
            if name.startswith('ink') or 'ink_' + name in have or any(see_through(s.material) for s in o.material_slots):
                continue
            objs.append(outline(o, v, where))
    solid = [(name, mesh_of(o)) for name, (_, o) in shapes.items() if not name.startswith('ink')]
    extras = {'furgap': room([m for _, m in solid])}
    no_hat = [m for name, m in solid if 'hat' not in name]
    extras['furgap_nohat'] = room(no_hat) if no_hat else base64.b64encode(b'\xff' * 8192).decode()

    bpy.ops.object.select_all(action='DESELECT')
    for o in objs + [bpy.data.objects[RIG]]:
        o.hide_set(False)
        o.hide_select = False
        o.select_set(True)
    clear = any(see_through(s.material) for o in objs for s in o.material_slots)
    want = dict(filepath=path, export_format='GLB', use_selection=True, export_yup=True, export_apply=False, export_skins=True,
                export_animations=False, export_morph=False, export_extras=False, export_cameras=False, export_lights=False,
                export_def_bones=False, export_rest_position_armature=True, export_draco_mesh_compression_enable=False,
                export_image_format='AUTO' if clear else 'JPEG', export_image_quality=quality, export_jpeg_quality=quality)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in want.items() if k in known})
    tidy(path, extras)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--in', dest='src', required=True, help='衣服在哪个 .blend 里')
    ap.add_argument('--out', default='clothes.glb')
    ap.add_argument('--tex', type=int, default=1024, help='贴图长边最多多少，建议 1024，最多 4096')
    ap.add_argument('--no-line', action='store_true', help='不要自动描边')
    a = parse(ap)
    open_blend(a.src)
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    export(out, a.tex, not a.no_line)
    print(f'导出好了：{a.out}，{os.path.getsize(out) / 1048576:.2f}MB。接着跑 check.py')
