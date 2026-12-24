"""把画好的布拼成一张图，做成 Blender 里的零件，绑好骨头。做完就能导出了。"""
import os
import tempfile

import bpy
import numpy as np

from common import CLOTHES, add_mesh, arm_share, bind, collection, solids, to_blender

from .cut import normals
from .paint import Cloth, blocks
from .skin import join, unit

INK = 'Cocoa • outline'                               # 描边的材质名里要有 outline，游戏认得它


def pack(cloths, width):
    """从高到矮一排排摆。回每块摆在哪、一共多高。"""
    x = y = row = 0
    at = {}
    for i in sorted(range(len(cloths)), key=lambda i: -cloths[i].h):
        c = cloths[i]
        if c.w > width:
            raise SystemExit(f'{c.p.name} 摊平了比整张图还宽，裁成几片，或者把 dens 调小')
        if x + c.w > width:
            x, y, row = 0, y + row, 0
        at[i] = x, y
        x, row = x + c.w, max(row, c.h)
    return at, y + row


def bumps(c):
    """布面高低变成凹凸图。"""
    gx, gy = np.gradient(c.bump, axis=1) * c.d, -np.gradient(c.bump, axis=0) * c.d
    return unit(np.dstack([-gx, -gy, np.ones_like(gx)])) * .5 + .5


def picture(name, rgb, plain=False, quality=88):
    """存成 JPG 打包进工程里。plain 是凹凸图，不能当颜色读。"""
    h, w = rgb.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=False, is_data=plain)
    px = np.ones((h, w, 4), 'f4')
    px[..., :3] = np.clip(rgb, 0, 1)[::-1]
    im.pixels.foreach_set(px.ravel())
    path = os.path.join(tempfile.mkdtemp(), 'cloth.jpg')
    im.filepath_raw, im.file_format = path, 'JPEG'
    im.save(filepath=path, quality=quality)
    bpy.data.images.remove(im)
    im = bpy.data.images.load(path)
    im.name = name
    if plain:
        im.colorspace_settings.name = 'Non-Color'
    im.pack()
    im.filepath_raw = '//' + name + '.jpg'            # 别把自己电脑的路径留在文件里
    os.remove(path)
    return im


def fabric(name, base, bump=None):
    """布的材质：不亮、不滑、两面都看得见。"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = False
    t = m.node_tree
    b = next(n for n in t.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Roughness'].default_value = .92
    b.inputs['Specular IOR Level'].default_value = .1
    b.inputs['Sheen Weight'].default_value = .25
    b.inputs['Sheen Roughness'].default_value = .7
    pic = t.nodes.new('ShaderNodeTexImage')
    pic.image = base
    t.links.new(pic.outputs['Color'], b.inputs['Base Color'])
    if bump is not None:
        pic = t.nodes.new('ShaderNodeTexImage')
        pic.image = bump
        n = t.nodes.new('ShaderNodeNormalMap')
        t.links.new(pic.outputs['Color'], n.inputs['Color'])
        t.links.new(n.outputs['Normal'], b.inputs['Normal'])
    return m


def ink():
    """描边：深可可色，只画背面，所以只在轮廓那儿露一条。"""
    m = bpy.data.materials.get(INK)
    if m is None:
        m = bpy.data.materials.new(INK)
        m.use_nodes = True
        b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        b.inputs['Base Color'].default_value = (0, 0, 0, 1)
        b.inputs['Roughness'].default_value = 1
        b.inputs['Emission Color'].default_value = (.068, .023, .012, 1)
        b.inputs['Emission Strength'].default_value = 1
        m.use_backface_culling = True
        m.diffuse_color = (.068, .023, .012, 1)
    return m


def weights(name, v, given=None):
    """没说绑哪儿的，照名字来：袖子跟胳膊，袜子和鞋跟脚，别的跟身子。"""
    if given:
        return given
    side = '_r' if '_r' in name else '_l' if '_l' in name else ''
    if side and 'sleeve' in name and 'sock' not in name:
        k = arm_share(v)
        return {'b_arm' + side: k, 'b_upper': 1 - k}
    if side and any(w in name for w in ('sock', 'shoe', 'boot')):
        return {'b_foot' + side: 1.}
    return {'b_upper': 1.}


def dress(pieces, looks, width=1024, dens=330, bump=True, say=print):
    """pieces 全部的布，looks 是 {画法的名字: 函数}。画、拼、做成零件，放进 clothes。"""
    solid = blocks(pieces, solids())
    cloths = [Cloth(p, dens).shade(solid) for p in pieces]
    say(f'软影子好了，{len(cloths)} 块布')
    art = [looks[c.p.look](c) for c in cloths]
    at, high = pack(cloths, width)
    high = int(np.ceil(high / 4) * 4)
    rgb = np.ones((high, width, 3)) * np.mean([a.mean((0, 1)) for a in art], 0)
    nor = np.ones((high, width, 3)) * [.5, .5, 1]
    for i, (c, a) in enumerate(zip(cloths, art)):
        x, y = at[i]
        rgb[y:y + c.h, x:x + c.w] = a
        nor[y:y + c.h, x:x + c.w] = bumps(c)
        u = (x + (c.p.flat[:, 0] - c.lo[0]) * c.d) / width
        v = 1 - (y + (c.hi[1] - c.p.flat[:, 1]) * c.d) / high
        c.p.uv = np.stack([u, v], 1)
    say(f'画好了，贴图 {width}×{high}')
    mat = fabric('cotton', picture('cloth', rgb), picture('cloth_bump', nor, plain=True) if bump else None)
    where, made = collection(CLOTHES), []
    for name in dict.fromkeys(p.name for p in pieces):
        mine = [p for p in pieces if p.name == name]
        v, f = join([(p.v, p.f) for p in mine])
        o = add_mesh(name, v, f, where, uv=np.concatenate([p.uv for p in mine]))
        o.data.materials.append(mat)
        o.data.normals_split_custom_set_from_vertices(to_blender(normals(v, f)).tolist())
        bind(o, weights(name, v, mine[0].weights))
        made.append(o)
        rims = [r for p in mine for r in p.lines]
        if rims:                                      # 贴在别的布上的小块，整圈的描边会被底下的布吃掉一截，沿着边另铺一条细的
            made.append(_rim(name, rims, where, mine[0].weights))
    return made


def _rim(name, rims, where, given):
    v, f = join(rims)
    o = add_mesh(f'ink_{name}_rim', v, f, where)
    o.data.materials.append(ink())
    return bind(o, weights(name, v, given))
