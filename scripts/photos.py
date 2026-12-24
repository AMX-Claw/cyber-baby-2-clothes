"""拍照：打开做好的 .glb 给假人穿上，正面、侧面、背面、另一侧各一张，拼在一起。

  blender -b -P scripts/photos.py -- work/my_coat.glb --out work/photos
  加 --move   再拍两张动着的：招手、迈步，看袖口裤脚有没有穿帮
  加 --close  再凑近拍一张正面，看针脚和布纹
  加 --body 身体文件.glb   穿在真的宝宝身上拍（照片别外传）

拍完一定自己打开看：有没有戳出来、露馅、透空的地方。好不好看，拿给妈妈看。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from base import build
from common import *
from mathutils import Quaternion, Vector

SIDES = [('front', 0), ('left', 90), ('back', 180), ('right', 270)]


def one_sided(m):
    """描边只画背面，照片里也得照办。"""
    t = m.node_tree
    end = next((n for n in t.nodes if n.type == 'OUTPUT_MATERIAL'), None)
    if not m.use_backface_culling or end is None or not end.inputs['Surface'].links:
        return
    was = end.inputs['Surface'].links[0].from_socket
    hole, pick, geo = (t.nodes.new(k) for k in ('ShaderNodeBsdfTransparent', 'ShaderNodeMixShader', 'ShaderNodeNewGeometry'))
    t.links.new(geo.outputs['Backfacing'], pick.inputs[0])
    t.links.new(was, pick.inputs[1])
    t.links.new(hole.outputs[0], pick.inputs[2])
    t.links.new(pick.outputs[0], end.inputs['Surface'])


def wear(path):
    """把 .glb 里的衣服绑到假人这副骨架上。用的就是导出的那个文件，照片里什么样，别人收到就什么样。"""
    had, stuff = set(bpy.data.objects), set(bpy.data.materials)
    bpy.ops.import_scene.gltf(filepath=glb_path(path))
    rig = bpy.data.objects[RIG]
    new = [o for o in bpy.data.objects if o not in had]
    worn = [o for o in new if o.type == 'MESH' and o.vertex_groups or o.type == 'MESH' and o.name.lower() != 'icosphere']
    for o in worn:
        place = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = place
        for m in o.modifiers:
            if m.type == 'ARMATURE':
                m.object = rig
        if o.name.startswith('ink'):                  # 描边只给镜头看，不挡光，不然布全黑了
            o.visible_shadow = o.visible_diffuse = o.visible_glossy = o.visible_transmission = False
    for o in new:
        if o not in worn:
            bpy.data.objects.remove(o, do_unlink=True)
    for m in set(bpy.data.materials) - stuff:
        if m.node_tree:
            one_sided(m)
    if not worn:
        raise SystemExit('文件里没有衣服')


def backdrop():
    """一张纸，从地上弯到背后，没有墙角线。"""
    t = np.linspace(0, np.pi / 2, 24)
    y = np.concatenate([[-12], 3 + 4 * np.sin(t), [7]])
    z = np.concatenate([[0], 4 - 4 * np.cos(t), [14]])
    v = [(x, a, b) for a, b in zip(y, z) for x in (-16, 16)]
    f = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(y) - 1)]
    me = bpy.data.meshes.new('paper')
    me.from_pydata(v, [], f)
    me.polygons.foreach_set('use_smooth', np.ones(len(f), bool))
    me.materials.append(paint_plain('paper', (.76, .66, .55), 1.))
    return bpy.data.objects.new('paper', me)


def studio(size, samples):
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.samples = samples
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 5
    s.cycles.transparent_max_bounces = 16
    s.render.resolution_x = s.render.resolution_y = size
    s.view_settings.view_transform = 'Standard'
    for k in dir(s.render):                           # 照片里别夹带文件路径、日期这些
        if k.startswith('use_stamp_'):
            setattr(s.render, k, False)
    s.world = bpy.data.worlds.new('room')
    s.world.use_nodes = True
    back = next(n for n in s.world.node_tree.nodes if n.type == 'BACKGROUND')
    back.inputs[0].default_value = (1., .93, .84, 1)
    back.inputs[1].default_value = .62
    floor = backdrop()
    s.collection.objects.link(floor)
    eye = bpy.data.objects.new('eye', bpy.data.cameras.new('eye'))
    s.collection.objects.link(eye)
    s.camera = eye
    lamps = []
    for at, power, wide in (((-2.6, -3.2, 3.6), 120, 2.6), ((3.4, -2.2, 2.0), 40, 3.), ((1.5, 2.6, 3.4), 60, 2.)):
        d = bpy.data.lights.new('lamp', 'AREA')
        d.energy, d.size, d.color = power, wide, (1, .95, .88)
        o = bpy.data.objects.new('lamp', d)
        s.collection.objects.link(o)
        o.location = at
        o.rotation_euler = (Vector((0, 0, .7)) - o.location).to_track_quat('-Z', 'Y').to_euler()
        lamps.append(o)
    turn = bpy.data.objects.new('turn', None)
    s.collection.objects.link(turn)
    for o in lamps + [eye, floor]:
        o.parent = turn
    return eye, turn


def shoot(eye, turn, yaw, path, high=.75, look=.98, far=6.2, lens=74, x=0):
    """镜头和灯一起绕着宝宝转，四面的光就一样。"""
    eye.data.lens = lens
    eye.location = (x, -far, look + high)
    eye.rotation_euler = (Vector((x, 0, look)) - eye.location).to_track_quat('-Z', 'Y').to_euler()
    turn.rotation_euler = (0, 0, np.radians(yaw))
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def pose(**turns):
    """turns：{骨头: (绕哪根轴, 多少度, 抬多高)}，轴是宝宝的坐标。空着就是站好。"""
    rig = bpy.data.objects[RIG]
    for b in rig.pose.bones:
        axis, deg, up = turns.get(b.name, ((0, 1, 0), 0, 0))
        b.rotation_mode = 'QUATERNION'
        b.rotation_quaternion = Quaternion(axis, np.radians(deg))
        b.location = (0, up, 0)
    bpy.context.view_layer.update()


def sheet(paths, out, cols):
    """几张拼成一张。"""
    pics = []
    for p in paths:
        im = bpy.data.images.load(p)
        w, h = im.size
        a = np.empty(w * h * 4, 'f4')
        im.pixels.foreach_get(a)
        pics.append(a.reshape(h, w, 4)[::-1])
        bpy.data.images.remove(im)
    while len(pics) % cols:
        pics.append(np.ones_like(pics[0]))
    a = np.concatenate([np.concatenate(pics[i:i + cols], 1) for i in range(0, len(pics), cols)])
    im = bpy.data.images.new('sheet', a.shape[1], a.shape[0], alpha=False)
    im.pixels.foreach_set(a[::-1].ravel())
    im.filepath_raw, im.file_format = out, 'JPEG'
    im.save(filepath=out, quality=92)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('glb')
    ap.add_argument('--out', default='photos', help='放哪个文件夹')
    ap.add_argument('--body', default=None, help='身体文件放这儿，没有就用假人')
    ap.add_argument('--move', action='store_true')
    ap.add_argument('--close', action='store_true')
    ap.add_argument('--size', type=int, default=640)
    ap.add_argument('--samples', type=int, default=32, help='越多越细，越慢')
    a = parse(ap)
    out, glb = os.path.abspath(a.out), os.path.abspath(a.glb)
    os.makedirs(out, exist_ok=True)
    at = lambda n: os.path.join(out, n)
    build(a.body)
    wear(glb)
    eye, turn = studio(a.size, a.samples)
    for name, yaw in SIDES:
        shoot(eye, turn, yaw, at(name + '.png'))
    sheet([at(n + '.png') for n, _ in SIDES], at('four_sides.jpg'), 2)
    if a.close:
        shoot(eye, turn, -14, at('close.png'), high=.35, look=.50, far=3.4, lens=78, x=.05)
    if a.move:
        pose(b_arm_r=((0, 0, 1), 100, .04), b_arm_l=((0, 0, 1), 20, 0))
        shoot(eye, turn, 20, at('wave.png'))
        pose(b_foot_r=((1, 0, 0), -25, .15), b_upper=((0, 0, 1), 5, 0))
        shoot(eye, turn, -25, at('step.png'))
        sheet([at('wave.png'), at('step.png')], at('moving.jpg'), 2)
    print(f'拍好了，在 {a.out}：{"、".join(sorted(n for n in os.listdir(out)))}')
