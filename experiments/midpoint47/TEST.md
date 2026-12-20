# 第 47 轮双向运动网络

仅用于离线实验。网络从两张等大 SDR 图像生成时间中点。第 42 轮纯光流仍为推荐运行版。详见[评测报告](../../docs/benchmarks/v0.5/BENCHMARK-v0.5-dev47.md)。

在仓库或实验包根目录运行。建议使用单独的 Python 3.12 环境。只有此实验需要 PyTorch。权重在实验包的 `weights` 目录。

```powershell
python -m pip install -r requirements.txt
python -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
python -m experiments.midpoint47.infer weights/step1600.pt a.png b.png out.png
python -m unittest discover -s tests -p test_midpoint47.py
```

输入为 RGB 8 位图像，最短边至少 32 像素。输出为 RGB PNG。相同输入直接复制，其他输入按右边和下边复制填充至 8 的倍数后裁回。默认 CPU 4 线程，可用 `--threads` 调整。整帧相关匹配会占用较多内存，建议先验证 1080p 及以下。权重仅支持本实验结构。

## 训练与定位误差

缓存和诊断需要 Windows D3D11 及第 42 轮对应的 `frayxel_gpu.dll`。在仓库中构建 Release 或通过环境变量 `FRAYXEL_DLL` 指向已有 DLL。模型推理和已缓存数据的训练无需 DLL。

训练根目录下只放有权训练的四个分区 `games`、`maze`、`maze120`、`synthetic`。每个分区下的样本文件夹放 `a.png`、`mid.png`、`b.png`，最短边至少 96。先按游戏和镜头隔离开发与回归集。缓存输出使用新目录，训练权重请指定独立目录，避免覆盖原有文件。

```powershell
python -m experiments.midpoint47.cache train-root training
python -m experiments.midpoint47.train --root training --out new-weights
python -m experiments.midpoint47.diagnose new-weights/step1600.pt dev-root metrics.csv --limit 12
```

缓存保存三张 RGB 图和 1/4 网格的两组源采样偏移及置信度。偏移单位为原图像素。训练一次性读入四个分区，保存模型参数，不保存优化器或随机数状态。复跑须从头开始。

诊断工具对一个开发目录中的三帧组等距采样，比较两帧均值、第 42 轮、原始网络，以及两种位移下的等权混合和离线最优混合。原始网络一栏直接运行网络，便于固定同一套采样坐标，跳过命令行的整帧静止特判。带 Oracle 的结果使用真实中点，不能用于推理。像素加权 PSNR 为 `10 log10(65025 × Σchannels / Σsse)`。
