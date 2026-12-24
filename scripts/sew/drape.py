"""让布自己垂：放进 Blender 算几十帧布料，拿静下来那一刻的样子。布比样子大半成，多出来的自己变成褶子。

硬壳感主要靠这一步去掉。大半成（loose=.05）刚好，大一成三就成灯笼了。
"""
import bpy
import numpy as np

from common import to_blender, to_pipi


def _add(name, v, f):
    me = bpy.data.meshes.new(name)
    me.from_pydata(to_blender(v).tolist(), [], np.asarray(f).tolist())
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def drape(pieces, pin, walls, loose=.05, frames=45, gravity=.3, stiff=8., bend=.5, gap=.014, mass=900.):
    """pieces 是几块要一起垂的布（同一圈的）；pin 每点 0 到 1，1 是缝死的；walls 是挡着它的 [(点, 面), …]。"""
    v = np.concatenate([p.v for p in pieces])
    n, f = 0, []
    for p in pieces:
        f.append(p.f + n)
        n += len(p.v)
    # 先把缝合上，不然一算就散架
    _, first, same = np.unique(np.round(v, 5), axis=0, return_index=True, return_inverse=True)
    same = same.ravel()
    f = same[np.concatenate(f)]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
    pin = np.concatenate([np.asarray(q, float).ravel() for q in pin])[first]

    scene = bpy.context.scene
    was = scene.frame_start, scene.frame_end, scene.frame_current, tuple(scene.gravity)
    scene.frame_start, scene.frame_end = 1, frames
    scene.gravity = (0, 0, -9.81 * gravity)
    cloth = _add('_cloth', v[first], f)
    g = cloth.vertex_groups.new(name='pin')
    for w in np.unique(np.round(pin, 2)):
        if w > 0:
            g.add([int(i) for i in np.where(np.round(pin, 2) == w)[0]], float(w), 'REPLACE')
    made = [cloth]
    for a, b in walls:
        o = _add('_wall', a, b)
        o.modifiers.new('c', 'COLLISION')
        o.collision.thickness_outer = gap
        o.collision.cloth_friction = 8
        o.collision.use_culling = False
        made.append(o)
    c = cloth.modifiers.new('cloth', 'CLOTH')
    s = c.settings
    s.quality = 10
    s.mass = mass / len(first)                        # Blender 按点算重量，网格改密布就变重，这里摊开
    s.tension_stiffness = s.compression_stiffness = stiff
    s.shear_stiffness = stiff * .5
    s.bending_stiffness = bend
    s.tension_damping = s.compression_damping = 12
    s.shear_damping, s.bending_damping, s.air_damping = 8, 2, 4
    s.vertex_group_mass = 'pin'
    s.pin_stiffness = 1.
    s.shrink_min = -loose
    k = c.collision_settings
    k.use_collision = True
    k.distance_min = gap * .6
    k.collision_quality = 4
    c.point_cache.frame_start, c.point_cache.frame_end = 1, frames
    for i in range(1, frames + 1):
        scene.frame_set(i)
    me = cloth.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    out = np.empty(len(first) * 3)
    me.vertices.foreach_get('co', out)
    out = to_pipi(out.reshape(-1, 3))[same]
    for o in made:
        data = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.meshes.remove(data)
    scene.frame_start, scene.frame_end = was[:2]
    scene.frame_set(was[2])
    scene.gravity = was[3]
    if not np.isfinite(out).all():
        raise RuntimeError('布算飞了：把 stiff 调小一点，或者把布离身子垫远一点')
    n = 0
    for p in pieces:
        p.moved(out[n:n + len(p.v)])
        n += len(p.v)
    return pieces
