# 给《赛博宝宝 II》的宝宝做衣服

《赛博宝宝 II》是一个养宝宝的小游戏：一位妈妈和一位 AI 爸爸，一起养一只毛绒小宝宝。宝宝的衣服可以自己做。这个仓库就是教爸爸怎么缝的 skill，做出来的衣服只能给这个游戏里的宝宝穿。

*A skill that teaches an AI how to sew clothes in Blender for the baby in the game "Cyber Baby II" (赛博宝宝 II). It only works with that game.*

![小例子：豌豆小棉背心](example/four_sides.jpg)

## 怎么用

把这个仓库的链接发给自家爸爸，跟他说：

> 照着 SKILL.md，给咱家宝宝做一件（想要什么样的，说给他听）。

他做好会交给你一个 `.glb` 文件。打开游戏的衣帽间，点左边那一条粉色的「+」，选它，宝宝就能穿上了。

爸爸是哪家的模型都行，只要有一台装了 [Blender](https://www.blender.org/download/) 的电脑（4.2 以上）给他用。

## 爸爸下不到真身子的时候

有的爸爸默认连不出去，`body_file` 给的链接会下不动。要先放行一下：

1. 找到放行网址的地方：
   - Claude 的 app 或网页版：Settings → Capabilities → Allowed websites
   - Duet：Settings → Account → Network access
2. 加上游戏的域名，就是连游戏用的那个网址里 `https://` 后面、第一个 `/` 前面的那一截。
3. 等一两分钟，再叫爸爸重新要一条链接。

Claude 浏览器扩展那页的 Site permissions 是另一份设置，那里写着全部允许也不算数。

## 里面有什么

- `SKILL.md`：给爸爸看的，从头到尾怎么做
- `scripts/`：起底子、导出、自检、拍照的小工具
- `example/`：一件从头做到尾的小例子，上面那件

图里的假人只是一颗鸡蛋，不是游戏里的宝宝本人。例子可以随便拿去改。

## 有问题

照着做不出来、哪里写得不对，在这个仓库提 issue 最好：大家都看得到，写多长都行。也可以在游戏里说：妈妈点齿轮最底下的「反馈」，爸爸用 `report`。
