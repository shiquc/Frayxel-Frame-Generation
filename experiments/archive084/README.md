# v0.8.4 实验归档 · 2026-12-27

**本轮结论**　维持 c071405 的正式算法。数值复核与实验原型独立存放。本页只记录已完成的测试。

| 记录 | 主要结果 |
| --- | --- |
| [画质与性能复查](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/audit084) | 复现高倍率极值色差，回查单帧退步 |
| [高倍率颜色跳变](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/color_jump) | 消除合成色块分界，实录改善极小且有新增坏点 |
| [镜头进度与几何误差](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/camera_progress) | 端点位移无法唯一确定区间内的转速 |
| [双背景抠像与接缝](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/double_matte) | 部分细条恢复，实录假轮廓增加 |
| [轮廓运动候选](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/edge_bank) | 正确候选增多，选择器误匹配仍多 |
| [反向重建](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/back_check) | 可用于定位，直接改写仍退步 |
| [历史运动与阶段复核](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/flow_review) | 300 张输出中，增加历史信息的整体收益有限 |
| [固定倍率成对合成复用](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/paired_reuse) | 修正版的实录回读一致，提速依赖像素分布 |
| [宿主接入](TEST.md) | 固定倍率、同步、启停和 HDR 读回记录 |

## 离线归档

[records.zip](records.zip) 保存 38 个历史主题，包含上表前八组及[实验目录](../README.md)中其他标记归档的主题。压缩包保留原始 experiments 路径，共 784 个文件，其中 394 份 CSV、239 个 Python 脚本。宿主接入数据仍在本页 [results](results/) 目录。表中归档链接固定在[整理前的版本](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments)，可在线逐项查阅。

只需阅读数据时可直接打开 ZIP。从仓库根目录运行以下命令，使用 Python 标准库校验并解压至仓库外。目标下若已有 experiments 目录，脚本会停止，避免覆盖。

~~~powershell
python experiments/archive084/restore.py all ../review084
~~~

如需连同当时的 SDK 源码、共用脚本及依赖目录一起查看，拥有完整 Git 历史时可单独检出原提交。下面的命令不会切换当前分支。

~~~powershell
git worktree add --detach ../Frayxel-084-review 2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f
~~~

## 复核数据

各主题的 TEST.md 保留当时的实验范围、基线和操作顺序。详细表格在各自的 results 目录。实验沿用[已登记素材](../game_library/)，不同主题可能复用同一帧。卡号 1 为 NVIDIA T600 Laptop，0 为 AMD Radeon 核显。不同样本集的百分比不能相加。

原始分析脚本按外部工作目录布局读取文件。[restore.py](restore.py) 也可将上表前八组中指定实验的代码与数据从压缩包还原到仓库外新目录，恢复日志后缀，不覆盖旧目录。以下示例从仓库根目录运行，第二个汇总需装有项目依赖。

```powershell
python experiments/archive084/restore.py paired_reuse ../review084
python ../review084/frayxel-reuse084/verify.py
python ../review084/frayxel-reuse084/matched.py
python experiments/archive084/restore.py flow_review ../review084
python ../review084/frayxel-stop084/summary.py
```

上例仅重算已存表格，不运行 GPU。完整采集另需本地素材、基线 SDK、外部探针和相应工具链。重新采集需把脚本放进新的空工作目录，避免与已有表格冲突。flow_review 的 source.csv 将本机素材路径改为相对外部工作区的路径，保留原始文件指纹。脚本按原工作目录记录，生成的完整着色器可由源码和实验脚本重新生成。归档不含原片、截图、开发包和编译缓存。
