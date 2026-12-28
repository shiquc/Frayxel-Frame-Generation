# Android 实验索引

[v0.9.1 实测报告](v0.9.1/) · [实验归档](v0.9.1/records.zip) · [287 个文件的清单与哈希](v0.9.1/index.csv) · [English](#english)

安卓实验按 SDK 版本归档。下表列出 v0.9.1 压缩包内的路径，方便从报告追溯到原始记录。设备为 REDMI K80 Ultra 和 Android 17 x86_64 模拟器。

| 要查的内容 | 包内目录 | 关键文件 |
|---|---|---|
| 模拟器与 Windows 对照 | `emulator/test720/` | `outputs.csv` |
| 真机能力与中点误差诊断 | `k80-182519a/` | `probe.log`、`diagnose.log` |
| 优化前的各档耗时、定速与持续运行 | `k80-bench-091b/` | `sweep.csv`、`paced.csv`、`sustained.csv` |
| [Mali 光流优化](v0.9.1/#真机光流优化) | `mali091c/` | `final.csv`、`paced.csv`、`verify.csv`、`src/` |
| [标准、平衡、性能档画质](v0.9.1/#档位取舍) | `mobile-tiers091/` | `inputs.csv`、`quality.csv`、`summary.csv` |
| [命令录制与回收开销](v0.9.1/#中点与录制开销) | `normal-path091/phone/` | `paced-ab.csv`、`paced-ba.csv`、`paced.csv` |
| 模拟器 Vulkan 调用次数 | `normal-path091/logs/` | `counts.csv`、`stats.csv` |
| 交付库一致性 | `app-sdk/logs/` | `phone-parity.csv`、`phone-queue.log`、`parity.csv` |

**如何复核**　在仓库根目录运行 `python experiments/verify091.py`，只需 Python 标准库。脚本校验归档和各文件的 SHA-256，核对[游戏片段登记](../game_library/)，并复算主要结果。档位画质对比使用录像中留出的真实中间帧。库间逐像素对照只检验实现一致性。

**目录分工**　实验脚本、候选着色器、历史快照和实测数据保存在这里。当前可构建的实现、示例和接口回归测试见 [native/android](../../native/android/)，双架构 SDK 下载见 [packages/android](../../packages/android/)。

## English

Android experiments are grouped by SDK version. The table above maps each topic to the original files in the [v0.9.1 archive](v0.9.1/records.zip). See the [report](v0.9.1/) and [file checksums](v0.9.1/index.csv).

Run `python experiments/verify091.py` from the repository root to verify the archive and recompute key metrics with the Python standard library. Preset quality tests use held-out video frames. Pixel comparisons between builds check output consistency.

Historical code and measurements stay in the archive. Use the [current source and regression tests](../../native/android/) to build the SDK or [download the Android package](../../packages/android/).
