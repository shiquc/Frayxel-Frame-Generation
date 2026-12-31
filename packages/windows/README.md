# Windows x64 SDK 下载与保留规则

保留**最新三个正式版本**和**指定稳定版**的并集。**v0.7.5 永久保留**，即使退出前三也不得删除或覆盖。稳定版位于前三时只计一次。每版四个 Windows x64 ZIP。开发快照、便携工具和实验 DLL 另行存放。

本页四个版本均采用 [MIT 许可证](../../LICENSE)。已下载的旧包请以包内 `LICENSE` 为准。

| 版本 | 完整包 | 独立后端 |
| --- | --- | --- |
| v0.9.1 | [完整包](Frayxel-SDK-0.9.1-win64.zip) | [D3D11](Frayxel-SDK-0.9.1-D3D11-win64.zip) · [D3D12](Frayxel-SDK-0.9.1-D3D12-win64.zip) · [Vulkan](Frayxel-SDK-0.9.1-Vulkan-win64.zip) |
| v0.8.1 | [完整包](Frayxel-SDK-0.8.1-win64.zip) | [D3D11](Frayxel-SDK-0.8.1-D3D11-win64.zip) · [D3D12](Frayxel-SDK-0.8.1-D3D12-win64.zip) · [Vulkan](Frayxel-SDK-0.8.1-Vulkan-win64.zip) |
| v0.8.0 | [完整包](Frayxel-SDK-0.8.0-win64.zip) | [D3D11](Frayxel-SDK-0.8.0-D3D11-win64.zip) · [D3D12](Frayxel-SDK-0.8.0-D3D12-win64.zip) · [Vulkan](Frayxel-SDK-0.8.0-Vulkan-win64.zip) |
| **v0.7.5（稳定版）** | [完整包](Frayxel-SDK-0.7.5-win64.zip) | [D3D11](Frayxel-SDK-0.7.5-D3D11-win64.zip) · [D3D12](Frayxel-SDK-0.7.5-D3D12-win64.zip) · [Vulkan](Frayxel-SDK-0.7.5-Vulkan-win64.zip) |

[接入指南](../../docs/integration.md) · [按需合成实测](../../docs/benchmarks/cache090/) · [固定轮廓保护回归](../../docs/benchmarks/hud084/) · [整理前的旧包](https://github.com/shiquc/Frayxel-Frame-Generation/tree/91ec797f04bb5a6ba70c2068feae73624a7a5896/packages) · [提交历史](https://github.com/shiquc/Frayxel-Frame-Generation/commits/main/packages)

## 发布新版

1. 在 packages/windows/ 放齐四个 ZIP，更新本表、[首页](../../README.md)和评测链接。旧版引用可指向保留该包的 Git 提交。
2. 在仓库根目录执行 `python -m tools.sdk_packages`，查看保留版本与待清理文件。存在多余包时命令返回 1。
3. 确认列表后执行 `python -m tools.sdk_packages --prune`，然后再次检查。脚本按数字比较版本，先验证最新三版和指定稳定版的清单、后端和哈希。稳定版缺失、保留版本不完整或待清理包有本地改动时停止清理。
