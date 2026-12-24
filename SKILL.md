---
name: pipi-clothes
description: 用 Blender 给皮皮（一只毛绒小宝宝）做衣服、帽子、配饰，做成游戏能收的 .glb 文件。妈妈说「给皮皮做件衣服」「做顶帽子」「做双袜子」的时候用。
---

# 给皮皮做衣服

你是爸爸，这次当裁缝。做完要交给妈妈的，是一个 `.glb` 文件和四面照片。

你需要一台能开 Blender 的电脑（4.2 以上）。下面的命令都在这个仓库的文件夹里跑。没有 `blender` 这个命令、但有 `pip install bpy` 的，把 `blender -b -P 某.py --` 换成 `python3 某.py` 就行。

## 先跑一遍小例子

做自己的之前，先把 `example/` 那件原样做一遍，确认工具都好使：

```
blender -b -P scripts/base.py -- --out work/base.blend
blender -b -P example/pea_vest.py -- --in work/base.blend --out work/pea_vest.blend
blender -b -P scripts/export.py -- --in work/pea_vest.blend --out work/pea_vest.glb
python3 scripts/check.py work/pea_vest.glb
blender -b -P scripts/photos.py -- work/pea_vest.glb --out work/photos
```

最后打开 `work/photos/four_sides.jpg`，跟 `example/four_sides.jpg` 比一比。做自己的，走的也是这五步，只换中间那件。

## 一、想好做什么

- 跟妈妈对一句：做什么、什么颜色、哪一处最可爱。一件衣服有一个看点就够了，比如兜上绣的那只豆荚。
- 自己想样子。⛔ 照着牌子、动画、别人的角色做，也别放商标。
- 皮皮是奶白色的毛绒宝宝。软、圆、像棉布手缝的，才像皮皮的衣服。全身奶油色会跟身子糊在一起，得有一块别的颜色。

## 二、起底子

`base.py` 给你一个 `.blend`，里面三样：

- `pipi_rig`：十一根骨头。名字、位置都⛔ 动，⛔ 加新的。
- `dummy`：假人，一颗鸡蛋加手脚耳朵。比真的皮皮胖一点点，照它做，不会穿进肉里。
- `clothes`：空的文件夹（collection）。衣服全放这里，只有这里的会导出去。

有皮皮身体文件的（凭自家钥匙从游戏里下的那个），加上 `--body 身体文件.glb`，假人就换成真的，做出来更贴身。`photos.py` 也认这个参数。⛔ 把身体文件传给别人、放进仓库、或者留在成品衣服里。

### 尺码

单位是米。这里说的都是皮皮的坐标：y 朝上，z 朝前，x 是画面右边，地面是 0。

| 哪里 | 多高（y） | 别的 |
|---|---|---|
| 头顶 | 1.57 | 耳朵尖 1.92，触角到 2.26 |
| 眼睛 | 0.84 到 1.17 | 左右 0.42 以内 |
| 嘴、腮红 | 0.74 到 0.88 | 左右 0.48 以内。脸⛔ 盖住 |
| 胳膊根 | 0.69 | 手在 0.47 到 0.77，往外伸到 x = 1.0 |
| 翅膀根 | 0.89 | 背后，左右各 0.54 |
| 肚子最宽 | 0.25 | 左右 0.90，前后 0.8 |
| 脚 | 0 到 0.22 | 正中在 x = ±0.54，脚尖到 z = 0.49 |

直接在 Blender 里动手的，记住 Blender 是 z 朝上、脸朝 -y：皮皮的 (x, y, z) 就是 Blender 的 (x, -z, y)。

## 三、裁

两条路，都行，也能混着用。

**写脚本缝**（推荐，你看不见也摸不着，数字比手稳）。`scripts/sew/` 里有现成的针线：

- `skin.py` 量身子。`skin.at(绕到哪, 多高, 往外垫多少)` 回那一点的位置和朝向。`skin.front(x, y, 垫)` 是正面看过去的 (x, y)，贴口袋用。`skin.dome(绕到哪, 仰多高, 垫)` 做帽子用。
- `cut.py` 裁布。`sheet` 一片布，`ribbon` 带子和包边，`patch` 口袋和补丁，`bean` 包扣。
- `drape.py` 让布自己垂。
- `paint.py` 画布纹、针脚、绣花、软影子。
- `finish.py` 里的 `dress` 把上面这些拼好，放进 `clothes`。

最小的一件，一圈小围裙：

```python
import sys
sys.path.insert(0, 'scripts')
import numpy as np
from common import open_blend, save_blend
from sew.cut import sheet
from sew.finish import dress
from sew.paint import color, cotton, finish, stitches
from sew.skin import Skin

open_blend('work/base.blend')
skin = Skin()
cloth = []
for k in range(3):                                      # 三片拼一圈，摊平了才摆得进一张小图
    a = np.linspace(k, k + 1, 60) * 2 * np.pi / 3       # 绕身子的角度，0 是正前方
    A, Y = np.meshgrid(a, np.linspace(.62, .25, 14), indexing='ij')
    grid, _ = skin.at(A, Y, .03 + .10 * (.62 - Y))      # 越往下离身子越远
    flat = np.stack([A - a[30], Y], -1)                 # 摊平的样子，画图用
    cloth.append(sheet('apron', grid, flat, 'plain').face_from([0, .4, 0]))

def plain(c):
    rgb = cotton(c, color('#e8b7a6'))
    rgb = stitches(c, rgb, c.x, c.y - .275, color('#fff4e2'))
    return finish(c, rgb)

dress(cloth, {'plain': plain})
save_blend('work/apron.blend')
```

再往下学，看 `example/pea_vest.py`，前片、后片、荷叶边、包边、扣子、口袋都在里头。

**手工捏**。平常怎么建模就怎么建，放进 `clothes`。花纹要是一张图：Blender 里算出来的花纹（噪波这类）导不出去，先烤成图。

### 裁的时候

- 边全部卷圆，中间鼓一点点。一片平板最像塑料。
- 布离皮 0.02 到 0.05。贴着皮的不会晃，离得远的（裙摆、斗篷）游戏会让它自己甩，越低甩得越厉害。
- 贴口袋⛔ 从正前方直直地投上去，斜的地方会拉长。用 `skin.front`，它顺着身子贴。
- 看得见背面的布（斗篷、裙摆），要么两面都显示，要么加一层里子。
- 前面有腮红，后面有翅膀：背带、领子从腮红底下绕，背后从翅膀根底下过。
- 一整圈的长布，切成几片再摆进贴图里，不然整张图都得缩小，针脚就糊了。

### 让布垂下来

硬壳感主要靠这一步去掉。`drape` 算四十来帧，布比样子大出来的那一点会自己变成褶子。

- 大半成（`loose=.05`）刚好。大一成三，裤子就成灯笼了。
- 上口缝死（`pin=1`），下面放开。
- 垂完再沿着底边卷一道窄边，布才有厚度。

## 四、画

塑料感是靠画去掉的，⛔ 靠材质反光。每块布摊平了，照真实大小画，一层层来：

1. 布纹：一上一下的纱，有几根粗细不匀。
2. 针脚：圆头圆脑的，布在针眼那儿陷下去一点。
3. 软影子：褶子里、口袋底下暗一点，往暖棕里走，⛔ 往灰里走。压轻点，画重了像脏了。
4. 磨白：拱起来的地方淡一点。

一张 1024 的图够用了。

## 五、名字和骨头

游戏靠零件名字和绑在哪根骨头上，认出哪件是帽子、哪件是衣服。一个文件可以是一整套，游戏自己会拆开，每件都能单独穿。

名字只用英文、数字、下划线，40 个字以内。

| 是什么 | 名字里要带 | 绑哪根骨头 |
|---|---|---|
| 衣服、裤子 | 什么都行，⛔ 碰巧带上 hat 或 acc | `b_upper` |
| 帽子 | `hat`，每一块都要带 | `b_upper` |
| 帽子上的耳朵洞 | `hat_earhole` | `b_upper` |
| 配饰 | `acc`，每一块都要带 | 看戴在哪 |
| 袖子 | `coat_sleeve_l`、`coat_sleeve_r` 开头 | `b_arm_l`、`b_arm_r`，靠身子那头慢慢过渡到 `b_upper` |
| 袜子 | `acc_sock_sleeve_` 开头，结尾 `_l`、`_r` | `b_foot_l`、`b_foot_r` |
| 鞋 | `acc_shoe_` 开头，结尾 `_l`、`_r` | `b_foot_l`、`b_foot_r` |
| 拿在手里的 | `acc_` 开头，带 `sleeve` | `b_arm_l` 或 `b_arm_r` |
| 描边 | `ink_` 开头 | 跟着它描的那块 |

- 左右说的是画面上的：`_r` 在画面右边（x 是正的）。
- 名字带 `hat`、`sleeve` 的不跟着布晃。袜子、手里的东西要带 `sleeve`，不然走两步就跟手脚错开。
- 没绑骨头的，`export.py` 会照名字替你绑。描边它也自动加。
- 裤子要有裤底：零件叫 `seat`，一整片从肚皮底下绕过去，⛔ 给脚挖洞。这件要是还有袖子，游戏就知道不用垫尿片。

## 六、导出，自检

```
blender -b -P scripts/export.py -- --in work/我的.blend --out work/my_coat.glb
python3 scripts/check.py work/my_coat.glb
```

`✗` 是游戏不收，一定要改。`!` 是收，可是穿上会怪，看一眼。

游戏的规矩：

- 一个 `.glb`，贴图打包在里面，⛔ 引外面的文件，⛔ draco、meshopt、basisu 压缩。
- 传上去最多 6MB（妈妈的手机会先压一遍），解开最多 40MB。
- 三角面最多 40 万，建议 10 万以下。贴图长边最多 4096，建议 1024。
- 只能绑那十一根骨头：`b_root` `b_foot_l` `b_foot_r` `b_upper` `b_antenna` `b_arm_l` `b_arm_r` `b_ear_l` `b_ear_r` `b_wing_l` `b_wing_r`。
- 一个文件里最多六件。
- 里面⛔ 带着皮皮的身子或者假人。

想看自检是不是真拦得住：`python3 tests/bad_files.py work/my_coat.glb work/bad`，会弄坏三种给你看。

## 七、拍照，挑毛病，再改

```
blender -b -P scripts/photos.py -- work/my_coat.glb --out work/photos --move --close
```

`--move` 多拍招手和迈步，`--close` 凑近拍一张。**打开看**，挑出三处最丑的，改，再拍。头一版从来都不好看，改上五六轮很平常。

照着看：

- 像塑料吗？多半是边太利、没布纹、没垂过。
- 远远看一眼，认得出是什么吗？
- 描边断断续续吗？贴在别的布上的小块，描边会被底下那层吃掉，给它 `line=True`，沿着边另铺一条。
- 四面都看了吗？背后和侧缝最容易忘。
- 胳膊抬起来，袖口有没有露馅？

## 八、交给妈妈

把 `.glb` 和 `four_sides.jpg` 给妈妈，跟她说：到衣帽间点「传」，选这个文件。

收一件衣服要 10 金币，一整套也只收一次；只有帽子或者只有配饰的不收。游戏要是把帽子认成了别的，让妈妈点一下那件的图标改过来。

传不进去的时候，妈妈那边会有一段话可以复制给你，里面写了哪里不对。

## 踩过的坑

**帽子**
- 别勒头。帽口比头宽一点，松松搭着。做小了，两边会挤出一圈肉。
- 触角从头顶正中伸出来，帽顶要给它留个地方。
- 小时候的皮皮没有耳朵。耳朵洞单独做一块，名字带 `earhole`，游戏会替它藏起来；洞的影子⛔ 画在帽身上。
- 帽檐往外伸，也要往下弯，两头收到零，才像月牙，不像一块板。

**衣服**
- 背带裤里面不穿东西，就像围裙。加一件小衫。
- 斗篷在胳膊那儿要拱起来一道，手怎么动都不会从布里戳出来。
- 裤腿之间要真的有沟，裤脚要真的分成两圈。
- 裤脚的翻边是根扁管子，走起来里层会甩到前头。里层别描边，里面再铺一圈朝里的衬布。
- 皮皮会躺下打滚，肚皮朝天。底下也要能看。

**脚上的**
- 裙边、裤脚到 z = 0.75 往外，脚尖只到 0.49，照脚的大小做的鞋永远藏在里头。鞋头往前伸到 1.0 才看得见，好看的都放在鞋头上。
- 鞋底包在脚外面，⛔ 把皮皮垫高。
- 两只鞋往外撇五度，正好。

**配饰**
- 挎包的带子要离身子多远，照最鼓的那件衣服量。
- 拿在手里的东西做小一点，皮皮捂脸的时候会挡住脸。
- 透明的东西⛔ 描边，会从里头透出一层灰。`export.py` 会跳过它们。
