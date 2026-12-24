"""起底子：一副骨架，一个假人，一个空的 clothes 文件夹。衣服往 clothes 里做。

  blender -b -P scripts/base.py -- --out work/base.blend
  blender -b -P scripts/base.py -- --out work/base.blend --body 身体文件.glb

--body 是「身体文件放这儿」：用游戏 MCP 的 body_file 拿到的那一个。有了它，假人就换成真的身子。
⛔ 身体文件只留在自己电脑上，别传给别人，别放进仓库。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from common import *

SKIP = ('ink', 'coat', 'fur', 'raincoat', 'collar', 'hem_', 'duck', 'pocket', 'toggles', 'icosphere')


def rig():
    """十一根骨头，个个朝上、不带转。名字、位置、谁挂在谁底下，都⛔ 改。"""
    data = bpy.data.armatures.new(RIG)
    obj = bpy.data.objects.new(RIG, data)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    for name, b in SIZES['bones'].items():
        e = data.edit_bones.new(name)
        e.head = to_blender(b['at'])
        e.tail = to_blender(np.add(b['at'], [0, .12, 0]))
        e.roll = 0
        if b['up']:
            e.parent = data.edit_bones[b['up']]
    bpy.ops.object.mode_set(mode='OBJECT')
    obj.show_in_front = True
    return obj


def ball(nu=48, nv=24):
    """一个圆球的点和面，半径 1。"""
    a = np.linspace(0, 2 * np.pi, nu, endpoint=False)
    e = np.linspace(-np.pi / 2, np.pi / 2, nv + 1)[1:-1]
    ring = [[np.sin(x) * np.cos(y), np.sin(y), np.cos(x) * np.cos(y)] for y in e for x in a]
    v = np.array([[0, -1, 0]] + ring + [[0, 1, 0]])
    f, last = [], len(v) - 1
    for i in range(nu):
        j = (i + 1) % nu
        f.append([0, 1 + j, 1 + i])
        for k in range(len(e) - 1):
            p, q = 1 + k * nu, 1 + (k + 1) * nu
            f.append([p + i, p + j, q + j, q + i])
        top = 1 + (len(e) - 1) * nu
        f.append([last, top + i, top + j])
    return v, f


def egg():
    """身子：一颗下面胖的鸡蛋，一条公式。"""
    s = SIZES['egg']
    v, f = ball(96, 64)
    y = np.where(v[:, 1] > 0, s['fat_y'] + v[:, 1] * (s['top_y'] - s['fat_y']), s['fat_y'] + v[:, 1] * (s['fat_y'] - s['bottom_y']))
    r = np.maximum(0, 1 - np.abs(v[:, 1]) ** s['round']) ** (1 / s['round'])
    flat = np.hypot(v[:, 0], v[:, 2])
    k = r / np.maximum(flat, 1e-9)
    return np.stack([v[:, 0] * k * s['wide'], y, s['mid_z'] + v[:, 2] * k * s['deep']], 1), f


def dummy(where):
    """没有身体文件的时候用的假人。"""
    linen = paint_plain('linen', (.90, .81, .69))
    v, f = egg()
    out = [bind(add_mesh('dummy_body', v, f, where), {'b_upper': 1.})]
    for name, s in SIZES['balls'].items():
        t = np.radians(s['tilt'])
        turn = np.array([[np.cos(t), -np.sin(t), 0], [np.sin(t), np.cos(t), 0], [0, 0, 1]])
        v, f = ball()
        v = (v * s['half']) @ turn.T + s['at']
        for side, sign in (('r', 1), ('l', -1)):
            face = f if sign > 0 else [q[::-1] for q in f]
            w = {s['bone'] + '_' + side: 1.}
            p = v * [sign, 1, 1]
            if name == 'arm':
                k = arm_share(p)
                w = {'b_arm_' + side: k, 'b_upper': 1 - k}
            out.append(bind(add_mesh(f'dummy_{name}_{side}', p, face, where), w))
    a = SIZES['antenna']
    v, f = ball(24, 12)
    p, q = np.array(a['from']), np.array(a['to'])
    stick = (p + q) / 2 + v * [.022, np.linalg.norm(q - p) / 2 + .03, .022] + np.outer(v[:, 1], [q[0] - p[0], 0, 0]) / 2
    out.append(bind(add_mesh('dummy_antenna', stick, f, where), {'b_antenna': 1.}))
    out.append(bind(add_mesh('dummy_antenna_ball', v * a['ball'] + q, f, where), {'b_antenna': 1.}))
    for o in out:
        o.data.materials.append(linen)
    return out


def real_body(path, where):
    """把下来的身体摆进来，绑到咱们这副骨架上。只留身子本身，描边、旧衣服不要。"""
    had = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glb_path(path))
    new = [o for o in bpy.data.objects if o not in had]
    keep = []
    for o in new:
        if o.type != 'MESH' or o.name.lower().startswith(SKIP):
            continue
        v, f = mesh_of(o)
        name, side = o.name, o.name[-1]
        parent, up = o.parent_bone, o.parent
        while not parent and up is not None:
            parent, up = up.parent_bone, up.parent
        copy = add_mesh('dummy_' + name.split('.')[0], v, f, where)
        if name.startswith(('hand_', 'arm_')):
            k = arm_share(v)
            bind(copy, {'b_arm_' + side: k, 'b_upper': 1 - k})
        elif parent in BONES:
            bind(copy, {parent: 1.})
        else:
            bind(copy, {'b_upper': 1.})
        for m in o.data.materials:
            copy.data.materials.append(m)
        if o.data.uv_layers and len(o.data.loops) == len(copy.data.loops):
            uv = np.empty(len(o.data.loops) * 2, 'f4')
            o.data.uv_layers[0].data.foreach_get('uv', uv)
            copy.data.uv_layers.new(name='UVMap').data.foreach_set('uv', uv)
        for c in o.data.color_attributes:                     # 身上的颜色是一点一点描在点上的，不带过来会变成黑的
            n = len(o.data.loops) if c.domain == 'CORNER' else len(o.data.vertices)
            if n != (len(copy.data.loops) if c.domain == 'CORNER' else len(copy.data.vertices)):
                continue
            rgb = np.empty(n * 4, 'f4')
            c.data.foreach_get('color', rgb)
            copy.data.color_attributes.new(c.name, c.data_type, c.domain).data.foreach_set('color', rgb)
        keep.append(copy)
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    if not any(o.name.startswith('dummy_body') for o in keep):
        raise SystemExit('这个文件里没找到叫 body 的身子，是不是下错了？')
    return keep


def build(body=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig()
    where = collection(DUMMY)
    parts = real_body(body, where) if body else dummy(where)
    for o in parts:
        o.hide_select = True
    collection(CLOTHES)
    return parts


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='base.blend', help='存到哪')
    ap.add_argument('--body', default=None, help='身体文件放这儿（.glb 或 .glb.gz），没有就用假人')
    a = parse(ap)
    n = build(a.body)
    save_blend(a.out)
    print(f"底子好了：{a.out}，{'真身体' if a.body else '假人'} {len(n)} 块，骨头 {len(BONES)} 根。衣服做在 {CLOTHES} 里。")
