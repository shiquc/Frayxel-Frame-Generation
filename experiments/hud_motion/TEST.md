# 四邻域检查与运动纹理

## 做法

基于 [固定轮廓 lite](../hudparts/REVIEW.md) 和 #1 的 b8dff4d，在独立的 D3D12 SDR 合成着色器中测试。保留 lite 的中心颜色、投影和边缘检查。count 复用上下左右已有的采样，计算每个位置两端 RGB 最大通道差 d，累加 saturate((0.105 − d) × 17) 得到 c。原有保护权重再乘 saturate((c − 1.4) × 0.82)。只有一个邻居稳定时放弃保护，约 2.62 以上恢复原权重。没有增加采样、纹理或调度，未加入半透明面板方案。所有裁剪框只用于评测。

在 T600 上对照七种变体。pair 看第二强边缘，ring 增加对角采样，shift 沿运动方向检查亚像素偏差。motion 检查光流一致性和残差，patch 增加外围时域差，mutual 比较外围双向投影。四款 1080p 实录中 mutual 的退步帧比 count 少 6 张，三段 Minecraft 中多 5 张，最差帧误差增幅 3.46%，count 为 1.67%。patch 在足球片段效果较好，但准星误差降幅只有 5.36%，count 为 8.36%。综合最差帧、细节和双卡成本，保留 count。其余六种只在 T600 的 index、match、all、other 组评估画质。

## 双卡实录

标准档 D3D12 SDR RGBA8，参考为录像中的真实中间帧。沿用[上一轮正式 DLL 对照](../hudparts/VERSUS081.md)已逐字节核对的关闭增强路径。本轮逐样本核对 base 和 lite 的误差、变化像素数和区域统计与该归档一致，没有重跑发布包。每卡 3138 个输出，同一画面在两张卡上各计一次，各组有重叠。基于已有样本选择方案，未做独立盲测。

降幅按双卡合计全帧 RGB 平方误差相对 v0.8.1 计算。退步指单张误差上升，括号内是升幅超过 0.1% 的数量。数值不代表主观画质提升比例。

| 分组 | 输出 | lite 降幅 | count 降幅 | lite 退步 | count 退步 |
|---|---:|---:|---:|---:|---:|
| 26 段历史基准 2×、4× | 208 | 0.11835% | 0.11343% | 52（4） | 36（4） |
| 十款游戏 2×、4× | 1280 | 0.29516% | 0.25923% | 169（6） | 134（0） |
| 三段 Minecraft 2×、4× | 1920 | 0.20700% | 0.17840% | 156（69） | 93（24） |
| 伐木 3× | 100 | 0.25713% | 0.22317% | 0（0） | 0（0） |
| 四款 1080p 2×、4× | 1200 | 0.03101% | 0.03306% | 226（1） | 117（0） |
| 同四款 5×、6× | 1568 | 0.02383% | 0.02399% | 213（0） | 82（0） |

- [逐帧变化统计](results/transitions.csv)中，三段 Minecraft 有 69 个 lite 退步输出恢复，6 个新增，87 个仍有退步。按最大通道绝对误差从 ≤8 上升至 ≥32 统计，新增大误差像素从 3094 降到 1251。反向修复的像素也从 220629 降到 163823。
- [区域绝对误差](results/areas.csv)中，三段 Minecraft 的快捷栏、准星、状态图标降幅分别从 2.34%、9.88%、8.43% 变为 2.26%、8.37%、6.83%。伐木专项快捷栏整体下降 8.08%，空格边框下降 19.73%，透明内部为 0%。四款 1080p 的姓名区降幅从 17.67% 变为 17.68%。
- [逐片段统计](results/scores.csv)中，十款游戏各款合计均改善。26 段历史基准中 21 段改善，8 号不变，4、14、16、18 号退步。14 号足球 480→482 的中点在 T600 上从增加 0.422% 缩小到增加 0.316%。对战 2421→2423 从增加 4.08% 缩小到增加 1.67%，count 只改动 60 个像素。

## 性能和控制组

[GPU 计时](results/timing.csv)使用四个 1080p 和两个 720p 固定场景，每组轮换顺序，预热 4 轮。每对输入计算光流与全部合成耗时之和。每场景先取中位数再求相对关闭增强路径的变化，六场景的耗时差及百分比分别取中位数。性能基准为同一实验构建的 base。此处不代表游戏帧率。

| 显卡及倍率 | count 24 轮 | count 36 轮 | count 增加毫秒，24 / 36 轮 | mutual 24 / 36 轮 |
|---|---:|---:|---:|---:|
| T600 2× | 1.36% | 1.83% | 0.024 / 0.031 | 2.71% / 2.49% |
| T600 4× | 2.94% | 2.87% | 0.071 / 0.071 | 3.69% / 3.90% |
| AMD 1638 2× | 0.31% | 0.44% | 0.017 / 0.021 | 12.07% / 11.67% |
| AMD 1638 4× | 5.33% | 6.41% | 0.362 / 0.401 | 22.71% / 21.81% |

24 轮 AMD mutual 启动时与 T600 的短时区域检查有约一秒重叠，36 轮反序单独复测。count 相对同轮 lite 的耗时中位数没有增加，但 AMD 对战场景 4× 两次比 lite 慢 3.08% 和 4.59%。

- 两批实验在两卡标准、平衡档均通过 57 种输出掩码、15 组自定义时刻、切镜、历史和开关测试。最终代码重编的 45 份 DXIL 与实际运行版本逐字节一致。
- 两卡 base、lite、count 通过同帧、黑白切镜和奇数尺寸检查。[合成栅栏](results/fence.csv)每种方法每卡统计 126048 个像素，超过 32 的误差均为零。AMD 首次运行在额外截图选区处因旧脚本引用缺失方法而中断，修复后单独重跑 controls，栅栏数据与首次一致。
- 未测试其他后端、HDR、性能档或实际宿主。没有变更正式实现。

## 复现

先按 [v0.8.1 对照说明](../hudparts/VERSUS081.md)准备归档和相同录像。所有构建与原始结果放在仓库外，使用空目录。卡号需匹配归档。下列命令从仓库根目录运行。

~~~powershell
$t = (Resolve-Path ../.test-tmp).Path
$w = "$t/frayxel-hud-v081"
$z = "$t/hud-motion-replay"
$b = "$t/hud-motion-replay2"
$dxc = (Get-Command dxc.exe).Source
python -m experiments.hud_motion.build $z $dxc
python -m experiments.hud_motion.build $b $dxc second
foreach ($root in $z,$b) {
    foreach ($card in 1,0) { & "$root/build/Release/parts_review.exe" $card }
}
python -m experiments.hud_motion.test $z $w 1 trial index,match,all,other count pair ring shift
python -m experiments.hud_motion.test $b $w 1 trial index,match,all,other motion patch mutual
python -m experiments.hud_motion.test $z $w 1 trial cross,high,controls,cells count
python -m experiments.hud_motion.test $z $w 0 trial index,match,all,other,cross,high,controls,cells count
foreach ($card in 1,0) {
    python -m experiments.hud_motion.test $z $w $card trial time24 count
    python -m experiments.hud_motion.test $b $w $card trial time24 mutual
}
foreach ($card in 0,1) {
    python -m experiments.hud_motion.test $b $w $card trial time36 mutual
    python -m experiments.hud_motion.test $z $w $card trial time36 count
}
python -m experiments.hud_motion.summary "$z/results" $z $b
~~~

本机两批外部目录为 frayxel-hud-motion 和 frayxel-hud-motion2。trial1 为 T600，trial0 为 AMD，check0 为重跑的 AMD 控制组。截图从左到右为真实帧、base、lite、候选。
