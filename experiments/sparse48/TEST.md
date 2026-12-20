# 第 48 轮稀疏全局匹配实验

[评测报告](../../docs/benchmarks/v0.5/BENCHMARK-v0.5-dev48.md)记录了 60 组开发画面、96 组录像和 579 对连续画面的结果。这是离线画质原型，适合逐帧检查。正式运行版仍用第 42 轮。

## 两张图生成中点

从仓库或实验包根目录运行。需要 Windows x64、可用的 D3D11 显卡和 Python 3.12。实验包带原版第 42 轮 DLL，仓库用户可自行构建 Release 或通过 `FRAYXEL_DLL` 指向对应文件。若之前设置过该变量，请确认它没有指向其他实验 DLL。

```powershell
python -m pip install -r requirements.txt
python -m experiments.sparse48.sparse models a.png b.png out.png
python -m experiments.sparse48.sparse models a.png b.png pan.png --pan
python -m unittest discover -s tests -p test_sparse48.py
```

`models` 指包含 `risk.npz` 和 `gate.npz` 的目录。推理和专项单测不需要 PyTorch。默认 `--fraction 0.1` 按画面区块数量向上取整，最少选择一块。默认分支全图提取 ORB 特征并估计风险，只给选中区块计算运动假设和颜色修正。整帧相同直接复制。图像为等大 8 位 RGB，建议 1080p 及以下，输出 PNG。

`--pan` 先检查全局大幅平移。如果通过，使用一致位移处理双方均有支持的像素，其他像素保留第 42 轮。若检查未通过则走默认双运动版。该选项独立于本轮主表。合成亚像素平移有回退。

## 复测与训练

```powershell
python -m experiments.sparse48.evaluate triplets models quality.csv
python -m experiments.sparse48.stress models stress.csv
```

每个三帧子目录需含 `a.png`、`mid.png`、`b.png`。评测脚本同时记录 flow、one、two、diff 四种输出。最后两种记录全局匹配数和有支持的区块数。saved1、saved2 是离线查看真实中点后，在离散候选中选取颜色能节省的 RGB 平方误差。它们不参与网络推理。stress 使用独立生成的匀速纹理和移动前景，输出的是 RGB 绝对误差总和及参与统计的通道数。

以下命令从有训练权限的四个分区重新训练。使用[第 47 轮的缓存格式](../midpoint47/README.md)，只读取每个 NPZ 的 rgb 字段。训练数据不随实验包分发。选择新的输出目录。

```powershell
python -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
python -m experiments.sparse48.fit training models-new
```

训练和离线推理均用 OpenCV 4.12.0.88，NumPy 2.2.6。第一阶段学习 24×24 区块的预期误差，第二阶段按 4×4 区块预测每个候选端点的混合权重。两个模型均导出纯 NumPy 参数。
