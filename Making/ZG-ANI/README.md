# ZG-ANI · 天安门硬件 PBR 渲染

一个独立的 PyQt6 + moderngl 程序：3D 天安门是真的几何体、真的走显卡管线渲染，不是贴图上画出来的。
天空、云、光照、阴影、色调映射全部在 shader 里算，材质参数全部走 `ResourceBundle/PBR.json` + 材质包。

## 跑起来

```bat
D:\ProgramData\Python 3.13.7\python.exe ZG-M.py
```

要用带依赖的那个 Python。`python` 走 PATH 的话可能没有 PyQt6 / moderngl。

启动顺序：先弹一张手绘的「正在加载」卡片，编译着色器 → 装配几何 → 上传网格这些阶段一条条报出来，
首帧真出图之后主窗口淡入、卡片淡出。卡片至少站 0.9 秒，快机器上也不会闪一下就没了。

窗口操作（两种状态：开场镜头 / 行走模式，点一下鼠标就进行走）：

| 按键 | 作用 |
| --- | --- |
| W A S D / 方向键 | 移动（走路 12.5 m/s，冲刺 24 m/s） |
| 鼠标 | 转视角（进行走模式后指针被锁住，Esc 放开） |
| 空格 | 跳（落地才跳得起来）；**0.55 s 内连按两下 = 切飞行（MC 手感）** |
| Shift | 潜行：慢走 + 视高降低；飞行时是下降 |
| Ctrl / 双击 W | 冲刺（24 m/s） |
| F | 切飞行（飞行时按空格上升、Shift 下降） |
| 滚轮 | 调视野 FOV（35–100） |
| **Ctrl + 滚轮** | **调移动速度倍率（×0.2 – ×12），左边信息条会显示当前倍率** |
| F2 / P | 拍照，存到 `screenshots/zg-年月日-时分秒-毫秒.png` |
| F11 | 全屏 |
| R | 重播开场推进镜头（并退回镜头模式） |
| Esc | 第一次放开鼠标，第二次退回开场镜头，第三次关闭 |

左上角常驻一条信息：FPS、单帧耗时，行走时再带坐标、模式和当前速度倍率。视高 2 m（潜行 1.55 m）。

## PBR 贴图（真显卡采样，不是画上去的）

`ResourceBundle/textures/<材质名>/` 下每套五张：`albedo`（sRGB）、`normal`、`roughness`、`height`、`ao`，
全部由 `tools/gen_textures.py` 程序化生成，2048×2048、可无缝平铺：

```bat
python tools\gen_textures.py --size 2048
```

渲染侧不是"贴一张图就完事"：三平面投影（几何不带 UV 也不会拉伸）+ 高度图视差（砖缝、瓦沟真有进深）
+ 法线扰动 + 独立 AO 压暗凹处 + 粗糙度贴图直连 GGX。开关和强度全在 `PBR.json` 的 `PBR.Texture` 段：

```json
"Texture": {
  "Enabled": 1.0, "Anisotropy": 16.0, "Parallax": 1.0, "ParallaxScale": 2.4,
  "NormalStrength": 2.30, "RoughnessBlend": 0.88, "AlbedoBlend": 0.94, "AOStrength": 0.95
}
```

材质和贴图的对应关系写在 `zg/gfx/material.py` 的 `BUILTIN` 里（`tex` / `tex_scale` / `tex_depth`），
`tex_scale` 是"每米重复几次"，改它就等于改砖块石板在现实里的大小。
没配贴图的材质（金属、玻璃、旗帜）自动拿中性图顶上，跑同一条管线。

地平线上还有一圈程序化远山（1.4 / 2.6 / 5.2 km 三层山脊，按海拔分林线/岩带/雪线），
靠大气雾自己淡出去——这就是"看得远"的来源，不是一张背景图。

台阶会自动抬脚（0.65 m 以内直接迈上去），墙体按 AABB 分轴滑动做碰撞，走不出去。
地面高度只有一个来源 `zg/model/terrain.py:ground_height`，渲染和玩家共用，所以人不会浮空也不会陷进去。
窗口标题栏实时显示模式（行走/潜行/飞行）和坐标。

离屏出图（不弹窗口，用来检查某一帧）：

```bat
python tools\render_preview.py --time 7.6 --size 1600x900 --out preview.png
```

## 依赖

`requirements.txt`：PyQt6 / PyOpenGL / moderngl / numpy / Pillow。

## 目录

```
ZG-M.py                     入口
ResourceBundle/
  PBR.json                  渲染配置：天空、太阳、PBR（含 Texture 贴图段）、镜头时长、材质包名
  materials/default/
    materials.json          材质表（albedo / metallic / roughness / detail / pattern / tex）
  textures/<材质>/          五张一套 PBR 贴图（albedo / normal / roughness / height / ao），2048²
zg/
  log.py                    带时间戳的分级日志
  config.py                 读 PBR.json，缺键/坏 JSON 都退回默认值
  gfx/
    mathutil.py             透视、look_at、正交、太阳方向
    shader.py               着色器加载 + //#include 内联 + 编译失败时打行号
    glsl.py                 uniform 安全赋值
    colors.py               颜色名 / #hex / rgb() → 线性 RGB
    mesh.py                 MeshData → VBO/IBO/VAO（主渲染与阴影各一套 VAO）
    material.py             材质表，支持材质包覆盖
    shadow.py               平行光阴影贴图
    sky.py                  程序化天空（全屏三角形）
    renderer.py             总渲染器：阴影 → 天空 → 逐材质 PBR
    shaders/
      common.glsl           噪声、大气散射、ACES 色调映射
      pbr.vert/.frag        Cook-Torrance GGX + PCF 软阴影 + 程序化表面细节
      sky.vert/.frag        fbm 云层 + 太阳本体 + 大气散射
      depth.vert/.frag      阴影用的深度 pass
  model/
    primitives.py           三角面累积、盒子、圆柱、曲面网格、方料
    dims.py                 真实尺寸表（米）
    parts.py                须弥座、券门、斗拱、庑殿顶、戗脊、华表、石狮…
    assembly.py             拼装整座建筑（地面改由 terrain.py 提供）
    terrain.py              地形高度函数：渲染地面与玩家碰撞共用同一份
  scene/
    camera.py               相机
    motion.py               开场推进镜头（贝塞尔曲线 + easeInOutCubic + 收尾呼吸感）
    player.py               行走控制器：重力、跳跃、台阶抬脚、AABB 碰撞、冲刺、潜行、飞行
  app/
    window.py               QOpenGLWidget，接管 Qt 的 GL 上下文给 moderngl
    splash.py               启动加载卡片：暗色圆角卡 + 环形进度 + 分段进度文字
tools/
  render_preview.py         离屏渲染一帧存 PNG
  render_walk.py            模拟一段行走后用第一人称相机出图（验证行走用）
```

## 想改效果改哪儿

- **太阳、曝光、阴影、云量**：`ResourceBundle/PBR.json`，改完直接重开程序。
- **材质颜色/粗糙度**：`ResourceBundle/materials/default/materials.json`，不用动代码。
- **建筑比例**：`zg/model/dims.py`，全部是米，改数字模型整体跟着走。
- **开场镜头路径**：`zg/scene/motion.py` 顶部的 P0/P1/P2（相机）和 T0/T1/T2（看向哪儿）。
- **换成别的材质包**：在 `ResourceBundle/materials/` 下再建一个目录，放自己的 `materials.json`，
  然后把 `PBR.json` 里的 `Materials` 改成 `materials/你的包名`。

## 渲染管线说明

1. 阴影 pass：正交光锥覆盖整座城楼，2048² 深度图。
2. 天空 pass：全屏三角形反投影出视线方向，解析近似大气散射 + fbm 云 + 太阳本体。
3. 主 pass：Cook-Torrance（GGX + Smith + Schlick），环境镜面反射直接采样同一个天空函数，
   等于自带一层 IBL；法线按 `gl_FrontFacing` 翻转，屋面内侧不会被剔成黑洞。
4. 后处理：曝光 → ACES → 伽马 → 淡入。

曲面屋面用 `t^1.6` 的曲线——檐口平缓、靠正脊变陡，再叠一个只在角部生效的上翘项，就是飞檐。
