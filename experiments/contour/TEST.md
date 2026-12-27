# HUD 局部轮廓保护测试

## 结论

保留 edge 作为实验候选。准星和文字有收益，透明格子中的运动背景仍会破碎。宽松的直线判定会误锁擂台绳等场景细节。性能按毫秒和比例共同评估，未因超过 3% 直接淘汰任何一版。暂不并入正式版。

## 方法

参考 [#1](https://github.com/shiquc/Frayxel-Frame-Generation/pull/1) 的局部 HUD 保护思路，独立实现。对照 v0.8.1 发布包的 D3D11 DLL，在对应提交 3a55c08 的外部副本中单独改合成末尾。五版均不叠加此前实验，无新调度、资源和历史帧。着色器不读取游戏信息或指定区域。

检测原位两帧色差小、合成结果明显偏离原位时间混合的位置。用绿色通道近似判断亮度变化，按置信度将合成颜色拉回原位时间混合。低对比或绿色通道变化小的笔画可能漏检。

- [edge](edge.hlsl) 要求两路运动投影都偏离原位颜色。检查上下左右各 2 像素处的对比，两帧同方向的明暗关系越一致，保护越强。
- line 另查沿边缘两侧各 3 像素的颜色是否一致，容易放过转角和文字。
- [span](span.hlsl) 改用 3 像素邻域，一路投影偏离即可，沿线均匀时容许另一方向的背景对比变化。joint 在此基础上恢复双向支持的文字笔画。
- verify 恢复两路投影要求，收紧原位色差限制，分别检查直线与高对比轮廓。相对 edge 同时改变多个条件。

## 实录

Windows x64 Release，标准档 SDR RGBA8，2× 和 4×。复用[已登记片段](../game_library/tested.csv)及 [stroke 评分框](../stroke/TEST.md)。每卡每版用三段 720p Minecraft 实录各 80 个起点，共 960 张。另取四款 1080p 游戏实录第 180～300 帧，共 600 张。每组都以原片中间帧作参考。4× 低输入帧率属于压力场景。另在 T600 按[十款游戏的固定窗口](../showcase080/results/sources.csv)核对文件哈希，各取 16 个起点，每起点 2× 一张、4× 三张，共 640 张。样本有开发期间已查看的片段，未做盲测。

下表为 T600 相对正式版的绝对误差和变化，负值表示误差减少。全图按 RGB 累计，局部框按灰度累计。像素最大通道误差从 ≥32 降至 ≤8 计救回，反向计新增大错。两种计数均为像素样本数。百分比不能换算成主观画质。

| 方法 | 三段全图 | 四款全图 | 四款救回 / 新增大错 | 十款全图 | 十款救回 / 新增大错 | 12 张问题帧边框 |
|---|---:|---:|---:|---:|---:|---:|
| edge | −0.10552% | −0.00461% | 6262 / 3751 | −0.08394% | 59454 / 5535 | −15.36% |
| line | −0.01200% | −0.00078% | 582 / 287 | −0.02174% | 11475 / 197 | −13.85% |
| span | −0.03054% | +0.12210% | 9945 / 57668 | −0.05095% | 46006 / 14619 | −44.62% |
| joint | −0.10993% | +0.11646% | 13587 / 59166 | −0.11007% | 81223 / 16837 | −45.22% |
| verify | −0.07881% | −0.00101% | 4360 / 3959 | −0.06098% | 33997 / 2229 | −11.80% |

edge 在 AMD 1638 三段全图下降 0.10465%，救回 74202，新增 2774。其他四款下降 0.00458%，救回 6273，新增 3783。T600 三段救回 74505，新增 2763。各轮同卡正式版的画质记录逐行一致。

| edge 局部灰度误差变化 | T600 Laptop | AMD 1638 |
|---|---:|---:|
| 准星 | −8.16% | −8.18% |
| 血量和饥饿值 | −5.37% | −5.36% |
| 快捷栏 | −2.49% | −2.53% |
| 《怪物猎人世界：冰原》任务文字 | −7.53% | −7.53% |
| 《WWE 2K24》姓名 | −18.62% | −18.77% |

原片整组灰度极差 ≤16、生成与真实时刻灰度差 ≥32 的快捷栏样本在 T600 从 11686 降至 7824，AMD 从 11815 降至 7867。框内含背景。另取伐木 170～220、290～340 共 100 对相邻帧，无真实中间帧，只检查端点灰度差 ≤16 且输出超出端点范围至少 32 的位置。T600 准星 313 → 146，状态栏 9064 → 6588，快捷栏 6771 → 5382。AMD 依次为 315 → 147、9050 → 6558、6754 → 5381。

沿用 [panel 的失败样本和掩码](../panel/TEST.md)，伐木起点 308、368、1681 共 12 张。edge 在 T600 / AMD 上整条快捷栏误差下降 4.87% / 5.01%，固定边框下降 15.36% / 15.70%。两卡空格内部及其中背景变化大的子集均无变化。joint 加强边框后，后一个子集依然无变化。即使边框完整，内部背景的运动也可能错误。

## 误伤

- 《WWE 2K24》姓名明显改善，但 edge 全图误差在双卡分别增加 0.00471% / 0.00468%。180→184 中点的整帧新增大错在 T600 依表中顺序为 14、0、1117、1123、67。span 和 joint 在擂台绳上留下横条。verify 在十款游戏减少误伤，在四款组反而比 edge 多 208 个新增大错。
- 十款中 edge 有九款全图误差下降，《只狼》增加约 0.00003%。《荒野大镖客2》和《只狼》新增大错均多于救回。《燕云十六声》起点 676 的 4× 第三张有 279 个新增大错，运动纹理仍可被误认作静止边缘。
- T600 [重复栅栏](../stroke/stress.py)的 126048 个样本中，全部版本误差超过 32 的计数为 0。合成面板内部不透明度 45% 时，edge 对水平和竖向边框分别减少约 78% 和 48% 误差，内部误差变化均不足 0.04%。双卡 1281×721 和 960×540 的同帧、黑白切镜检查通过。

## GPU 开销

同一轮与正式 DLL 交替执行，预热 6 轮，ab、second 各测 40 轮，third 测 48 轮。每个输入帧对计光流与全部合成之和。取六个场景各自 P50 与同轮正式版的差值、相对变化，再分别取六组中位数。两段 720p、四段 1080p。无宿主、呈现与采集耗时。未测 HDR、其他档位、其他后端、自定义时刻和实机游戏帧率。

| edge | 2× 增量 | 4× 增量 |
|---|---:|---:|
| T600 Laptop | +0.0053 ms，+0.43% | +0.0319 ms，+1.48% |
| AMD 1638 | +0.1095 ms，+2.97% | +0.1547 ms，+2.89% |

最大 P50 增量为 AMD《战神》4×，7.022 → 7.305 ms，增加 4.03%。同组 P95 从 7.501 到 8.038 ms，尾部样本有限。各版分组见[计时表](results/time.csv)。

## 复现

从仓库根目录执行，需项目 Python 环境、CMake、MSVC、Windows SDK、正式压缩包和已登记的本地实录。保留原有相对目录，另选空工作目录。卡号 1 为 T600，0 为 AMD。

~~~powershell
$work = Join-Path (Resolve-Path ../.test-tmp) 'contour-replay'
python -m experiments.contour.build $work edge line span joint verify
foreach ($run in 'ab','second','third') {
    $out = Join-Path $work $run
    $names = @{ab=@('edge','line'); second=@('span','joint'); third=@('verify')}[$run]
    $rounds = if ($run -eq 'third') {48} else {40}
    foreach ($card in 1,0) {
        python -m experiments.panel.cells $work $out $card @names
        foreach ($scope in 'adj','other','all') {
            python -m experiments.stroke.check $work $out $scope $card @names
        }
    }
    python -m experiments.stroke.stress $work "$out/stress.csv" @names
    python -m experiments.panel.synthetic $work "$out/synth.csv" @names
    python -m experiments.stroke.risk $work $out @names
    python -m experiments.panel.sanity $work @names
    python -m experiments.stroke.timing $work $out $rounds @names
}
python -m experiments.contour.games $work "$work/cross" edge line span joint
python -m experiments.contour.games $work "$work/cross3" verify
python -m experiments.contour.examples $work "$work/shots" edge joint verify
python -m experiments.contour.summary "$work/results" "$work/ab" "$work/second" "$work/third"
~~~

本机原始记录保存在仓库外的 `../.test-tmp/frayxel-contour083`。ab、second、third 保留逐帧记录、计时和裁剪，cross、cross3 保存十款回归，shots 的三栏依次为实录、正式版、对应候选。仓库仅保留[汇总](results/)，frames 按片段和倍率去除各区域重复的全帧值，areas 为局部框，cells 为问题帧，cross 为十款回归。各组有重叠，不能叠加统计。
