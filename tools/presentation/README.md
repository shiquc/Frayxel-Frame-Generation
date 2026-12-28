# D3D11 窗口呈现测试

用本地片段验证原帧直出和 Frayxel 2×～6× 从纹理上传到 Windows 呈现的过程。[本次实测](../../experiments/presentation/)使用 v0.7.5。无需管理员权限，不修改系统刷新率。

## 运行

准备 Windows x64、MSVC、CMake 和解压后的 [D3D11 SDK](../../packages/windows/)。预处理用 Python 和 OpenCV，汇总只用 Python 标准库。准备至少 121 帧的本地素材，预留约 1 GB 内存和 1 GB 临时磁盘空间。

在仓库根目录执行，示例假定 SDK 解压到相邻的 sdk 目录。每次选用新建的工作目录，避免混入旧数据。

~~~powershell
$work = Join-Path (Resolve-Path ..) ".test-tmp/present-run"
New-Item -ItemType Directory -Path "$work/raw" -Force | Out-Null
cmake -S tools/presentation -B "$work/build" -A x64 "-DCMAKE_PREFIX_PATH=$PWD/../sdk"
cmake --build "$work/build" --config Release
python -m tools.presentation.prepare ../input.mp4 "$work/scene.rgba"
& "$work/build/Release/present.exe" "$work/scene.rgba" "$work/raw/x2.csv" 2 0 480
python -m tools.presentation.report "$work/raw"
~~~

最后三个参数依次为倍率（1～6，1 代表直出）、性能档开关（0 标准，1 性能）、统计帧数（60～36000，须能整除倍率）。程序另预热 60 帧，输出文件须为新文件。右下角会出现 480×270 的置顶窗口。测试时保持前台桌面可见，避免休眠和切换显示模式。

## 统计口径

- 预先解码并缩放至 1920×1080 RGBA8，前 121 帧往返播放。N 倍时每隔 N 帧取一张输入，先提交 N−1 张插帧，再提交原帧。按输出刷新节奏取帧，不模拟独立采集线程。
- 交换链为 1080p 三缓冲，窗口缩放，最大帧延迟设为 1。使用 [DXGI flip model](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/dxgi-flip-model) 和 Present(1,0)。每次提交的 ID 与 GetFrameStatistics 返回的记录配对。仅在同步刷新号与显示刷新号相等时使用对应的 QPC 估算显示时间。
- GPU 时间包含光流和合成。first 和 original 分别从开始上传本批输入计到首张输出、原帧的显示刷新点。first_to_original 是同批首张输出到原帧的时间。统计单位为毫秒，P95 使用最近秩。
- confirmed 为读到记录的提交数。仅在相邻提交均有记录时计入帧间隔，extra_refresh 为这些相邻帧多等的刷新次数。min_skips 仅在两个已知显示点间提交数超过可用刷新数时推算跳过下限。缺失记录也可能来自轮询，不能全部算成掉帧。时钟记录不齐时留空 FPS。
- 不包括实时解码、采集、游戏渲染、输入设备和面板响应。只用于核对呈现节奏，不评估画面内容或端到端输入延迟。
