# SDK 下载与保留规则

只保留版本号最新的 **三个正式版本**，每版四个 Windows x64 ZIP。开发快照、便携工具和实验 DLL 另行存放。

本页的 v0.7.5 开发包采用 [MIT 许可证](../LICENSE)。v0.7.4 和 v0.7.3 存档包沿用 MPL 2.0。已下载的旧包请以包内 `LICENSE` 为准。

| 版本 | 完整包 | 独立后端 |
| --- | --- | --- |
| v0.7.5 | [完整包](Frayxel-SDK-0.7.5-win64.zip) | [D3D11](Frayxel-SDK-0.7.5-D3D11-win64.zip) · [D3D12](Frayxel-SDK-0.7.5-D3D12-win64.zip) · [Vulkan](Frayxel-SDK-0.7.5-Vulkan-win64.zip) |
| v0.7.4 | [完整包](Frayxel-SDK-0.7.4-win64.zip) | [D3D11](Frayxel-SDK-0.7.4-D3D11-win64.zip) · [D3D12](Frayxel-SDK-0.7.4-D3D12-win64.zip) · [Vulkan](Frayxel-SDK-0.7.4-Vulkan-win64.zip) |
| v0.7.3 | [完整包](Frayxel-SDK-0.7.3-win64.zip) | [D3D11](Frayxel-SDK-0.7.3-D3D11-win64.zip) · [D3D12](Frayxel-SDK-0.7.3-D3D12-win64.zip) · [Vulkan](Frayxel-SDK-0.7.3-Vulkan-win64.zip) |

[接入指南](../docs/integration.md) · [整理前的旧包](https://github.com/shiquc/Frayxel-Frame-Generation/tree/91ec797f04bb5a6ba70c2068feae73624a7a5896/packages) · [提交历史](https://github.com/shiquc/Frayxel-Frame-Generation/commits/main/packages)

## 发布新版

1. 放齐四个 ZIP，更新本表、[首页](../README.md)和评测链接。旧版引用可指向保留该包的 Git 提交。
2. 在仓库根目录执行 `python -m tools.sdk_packages`，查看保留版本与待清理文件。存在多余包时命令返回 1。
3. 确认列表后执行 `python -m tools.sdk_packages --prune`，然后再次检查。脚本按数字比较版本，先验证最新三版的清单、后端和哈希。新包缺失或旧包有本地改动时停止清理。
