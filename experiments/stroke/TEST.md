# 固定细线与运动投影测试

## 范围

v0.8.1 D3D11 标准档，Windows x64 Release，SDR RGBA8。正式 DLL 直接取自发布包，六个独立实验版从同一版本提交 3a55c08 构建。只改变合成阶段，未增加历史缓存、调度或宿主接口。每对输入独立计算。评分框只用于离线比较。实验未覆盖其他后端、档位、HDR、宿主呈现或游戏帧率。

- [Ottoro Labs 公开实录](https://huggingface.co/datasets/ottorolabs/ottoro-action-telemetry-minecraft)按 [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) 作本地非商业评测。伐木、整理背包和多人对战各 80 个登记起点，1280×720，约 30 FPS。首尾隔 2 或 4 帧，对照原片中间帧，每卡每版 960 张。保留静帧和近重复帧。4× 对应约 133 ms 输入间隔，仅作压力测试。
- 另取伐木 170～220 和 290～340 的连续原帧做 30→60，每段 50 对。没有真实中间帧，分别观察准星区和两个底栏区域。两端灰度差 ≤16，生成值超出两端范围至少 32 计一次异常。
- [原有 UI 实录](../ui_flicker/)复用《战神》《最终幻想起源》《怪物猎人世界：冰原》《WWE 2K24》第 180～300 帧，1080p，2× 和 4× 各按倍率步进，每卡每版 600 张。重点复查之前的固定文字和移动轮廓。所有片段均在[登记表](../game_library/tested.csv)中。
- 有真实中间帧时，区域异常为整组原片灰度极差 ≤16、生成与同刻实录灰度差 ≥32。此口径包含背景，只作定位。全图使用 RGB 绝对误差和。单个像素最大通道误差从 ≥32 变为 ≤8 计救回，反向计新增大错。区域异常、全图误差和主观观感不可互换。

## 选择过程

1. screen 的 ridge 和 both 在两帧各采四个对角邻点，分别检查亮线、亮暗线。灰色重复栅栏与背景一起横移，首尾纹理重合时，126048 个样本中，超出 32 的误差从正式版 0 增至 28439 和 30016。核显部分场景也超预算，淘汰。
2. motion 的 project 对两端颜色做双向运动投影，只有两向都无法解释原位颜色且合成候选偏离时才改用原位时间混合。peaks 改成比较绿色通道的明暗方向。重复栅栏均为 0，但《WWE 2K24》180→184 的中间帧擂台绳出现错误色块，新增大错分别为 993、239。
3. final 的 contrast 要求相对两路预测和投影都有明显的同向对比，且对比随端点色差提高，擂台绳样本降至 100。narrow 重新调整对比条件，同时在前后帧相反对角各取一个双线性样本，检查局部明暗方向，降至 11。两版重复栅栏均为 0。多项条件一起改变，不能将差异单独归因于线宽。对角检验有方向偏好，无法准确还原半透明层。

## 相邻帧结果

| 区域 | T600 正式 → narrow | AMD 1638 正式 → narrow |
|---|---:|---:|
| 准星 | 313 → 108 | 315 → 111 |
| 血量和饥饿值 | 9064 → 7546 | 9050 → 7538 |
| 物品快捷栏 | 6771 → 6185 | 6754 → 6162 |

188→189 准星区 T600 异常从 33 降至 3，仍有断点。333→334 快捷栏从 368 降至 343，挥手覆盖到的半透明格子仍会破碎。这两段源自已知问题，不代表所有游戏的发生率。

## 实录回归

| narrow 对正式版 | T600 | AMD 1638 |
|---|---:|---:|
| 三段 Minecraft 全图绝对误差变化 | −0.08251% | −0.08174% |
| 三段救回 / 新增大错 | 58769 / 1605 | 58500 / 1624 |
| 四款其他游戏全图绝对误差变化 | +0.00435% | +0.00443% |
| 四款救回 / 新增大错 | 3068 / 2793 | 3042 / 2846 |
| 怪物猎人任务文字区域异常 | 3593 → 2816 | 3584 → 2804 |
| WWE 姓名区域异常 | 1429 → 1026 | 1424 → 1022 |

T600 上《WWE 2K24》整段全图误差仍上升 0.02311%，《最终幻想起源》上升 0.00050%。《战神》和《怪物猎人世界：冰原》分别下降 0.00243%、0.00252%。四款均为过往已知回归素材，选择候选时观察过这些结果。需要新素材验证泛化。

## GPU 时间

使用同一输入对测 2× 和 4×。四款 1080p 取 180、184，720p 取伐木 308、310 和对战 4091、4093。每组交替顺序，预热 6 轮，narrow 测 32 轮。按每批光流加合成 GPU 时间计算 P50 和最近秩 P95，各自除以同卡同场景同倍率的正式版，再取六组比值的中位数。未锁频，未计 CPU、上传回读或显示。

| GPU | 倍率 | P50 增幅 | P95 增幅 | 最大单场景 P50 增幅 |
|---|---:|---:|---:|---:|
| T600 Laptop | 2× | 0.47% | 0.19% | 0.66% |
| T600 Laptop | 4× | 1.06% | 1.07% | 1.49% |
| AMD Radeon 1638 | 2× | 2.78% | 4.49% | 3.55% |
| AMD Radeon 1638 | 4× | 2.67% | 2.96% | 5.11% |

AMD 有 4/12 组 P50 增幅超过 3%，最高为伐木 4×。P95 样本少，需更长时间复测。暂不调整默认配置。

## 复现与原始数据

在仓库根目录运行。下面的 $root 指向仓库外测试根目录，保留原有素材相对位置。$work 使用新目录，以免覆盖原始数据。读图和计时复用项目 Python 环境，构建需 CMake、MSVC 和 Windows SDK。脚本中的卡号沿用本机枚举。构建脚本只在外部副本注入实验片段。

~~~powershell
$root = (Resolve-Path ../.test-tmp).Path
$work = Join-Path $root 'stroke-replay'
$out = Join-Path $work 'narrow'
python -m experiments.stroke.build $work project narrow
foreach ($card in 1,0) {
    foreach ($scope in 'adj','other','all') {
        python -m experiments.stroke.check $work $out $scope $card narrow
    }
}
python -m experiments.stroke.risk $work $out project narrow
python -m experiments.stroke.stress $work "$out/stress.csv" narrow
python -m experiments.stroke.timing $work $out 32 narrow
python -m experiments.stroke.report "$out/all-1.csv" "$out/other-1.csv" "$out/time-0.csv"
python -m experiments.stroke.summary $work "$work/results"
~~~

- 本机原始数据在外部测试根目录 frayxel-stroke083 下，screen、motion、final、narrow 分别保留各轮逐帧、裁剪、计时。pre 是 project 的先行检查。screen 对照 ridge / both，motion 对照 project / peaks，两轮各测 18 轮。final 画质测 contrast，计时对照 project / contrast 各 36 轮。narrow 的 AMD 相邻帧和 quick 另含 project。quick 仅用于筛选，和完整测试重叠，不计入总量。
- [画质汇总](results/quality.csv)按轮次、显卡、范围、片段、倍率、方法、区域分行。1 为 T600，0 为 AMD。frames、rgb_abs、fixed、broken 是全帧值，同一组只计一次，不能跨区域重复累加。stable、bad、gray_abs 为区域合格像素数、异常数和全区域灰度绝对误差和。adj 无参考帧，不填真实误差。board、chat 只在对战统计，画面可能没有对应 UI。
- [耗时汇总](results/timing.csv)保留各组时间。report.py 的计时输出每个倍率先 P50 后 P95。stress.py 在原有合成场景中修改栅栏颜色，统计首帧条纹位置上任一通道绝对误差大于 32 的样本。risk.py 取 WWE 180→184 中点，在各实验新增大错最密的 96×64 范围输出全部版本供对照。
