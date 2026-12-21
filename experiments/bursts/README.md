# 突发画面异常 · v0.7.5

2026-12-21，D3D11 标准档 SDR RGBA8。T600 Laptop 上扫描 18 段压缩录像，解码 8,134 帧。以第 0、4、8…帧为起点，每组读连续 5 帧，用首尾做 4×，逐一对照录像中间帧。共 2,017 组、6,051 张输出。这次保留重复、闪光和突变。长边最多 1280，保持方向，面积插值缩小。数字编号沿用 [GameScope 清单](../game_library/sources.csv)。另加 [OpenRA](https://www.openra.net/) 三段即时战略和[异星工厂开发日志](https://factorio.com/blog/post/fff-405)两段演示。原片和截图只作本地评测。

## 复现结果

- 马力欧卡丁车 220→224，车辆接近跳台。英灵神殿 60→64，树林突然变亮。两处仍是连续镜头，但都触发切镜保护，三张生成帧逐字节等于 A、A、B。两个例子的实录节奏不同，前者 220→221 近乎重复，后者原片持续变化。不能据此判断实际播放器卡顿时长。
- 异星工厂 network-selection 316→320，右侧面板收起时图标和数字扭曲。梦幻花园 560→564，左边界的头像破碎。死亡回归 412→416，突然亮起的角色轮廓缺失。地铁跑酷 260→264，翻转的角色出现残影。四处 4× 均未触发切镜。首尾两帧缺少事件发生的确切时刻。
- 以上 6 处在原起点及前后各 4 帧复查，固定起点分别以间隔 2、3、4、6 帧取输入。两卡各 72 批，诊断 DLL 与正式 DLL 输出逐字节相同，最细层网格的切镜标记在两卡间一致。另有马力欧卡丁车起点 216、224 的 6× 触发。间隔不同，不能直接比较倍率。
- 这批录像不能用于估计故障率。先复测亮度突变与真实硬切的区分能力，再考虑改动。没有修改正式路径。

## 数据与复查

[原片指纹及测试尺寸](results/clips.csv) · [逐帧误差](results/metrics.csv) · [切镜标记](results/verify.csv)

slot 为 1～3，帧号从 0 开始。step 为录像相邻帧 RGB 平均绝对差，mae 与 blend 分别是生成结果及线性混合相对参考帧的平均绝对误差。from_a、from_b 为输出与两端的差，peak 为约 64×64 格子内最大平均误差，误差单位为 8 位码值。对照图另用 96×96 滑动窗口找局部并裁出 256×192 区域。verify 的 pattern 用 A、B 标记与输入完全相同的输出，短横线表示不同。标记来自最细层光流的 16384 切镜值。

在仓库根目录运行。$clips 指向本地游戏素材目录，数字文件见[恢复脚本](../game_library/restore.py)。另五个文件存放在 extra 下。$engines 包含 v0.7.5 Release 的 frayxel_gpu.dll、frayxel_flow_probe.dll，分别复制为 base.dll、probe.dll，并配套同版 midpoint.hlsl 的 base.hlsl、probe.hlsl。原片和生成的评测图片均存放在仓库外。

~~~powershell
New-Item -ItemType Directory -Force "$clips/extra" | Out-Null
foreach ($id in 'red-alert','command-and-conquer','dune-2000') {
    curl.exe -fsSL "https://www.openra.net/videos/$id-sizzle.mp4" -o "$clips/extra/$id.mp4"
}
foreach ($id in 'faster-rockets','network-selection') {
    curl.exe -fsSL "https://cdn.factorio.com/assets/blog-sync/fff-405-$id.mp4" -o "$clips/extra/$id.mp4"
}
python -m experiments.bursts.scan $clips $engines "$clips/bursts"
python -m experiments.bursts.verify $clips $engines "$clips/verify.csv"
python -m experiments.bursts.review $clips $engines "$clips/review" 5/220/2 6/60/2 network-selection/316/1 12/560/2 10/412/1 20/260/3 11/124/1 5/164/2 command-and-conquer/36/1 faster-rockets/704/2 red-alert/12/2
python -m experiments.bursts.gallery "$clips/review"
~~~
