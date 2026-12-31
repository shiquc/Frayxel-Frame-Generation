# Linux x86_64 Vulkan SDK 开发包

**[下载 Frayxel v0.9.2](Frayxel-SDK-0.9.2-Vulkan-linux-x86_64-dev.tar.gz)** · [SHA-256](Frayxel-SDK-0.9.2-Vulkan-linux-x86_64-dev.tar.gz.sha256) · [接入指南](../../native/linux/) · [源码构建](../../native/linux/BUILD.md)

面向使用 Vulkan 的 x86_64 Linux 宿主。预编译目标为 glibc 2.31。包内有共享库、C ABI V2 头文件、CMake 导入目标、示例源码及无窗口测试程序。运行测试无需编译，无需安装 Android NDK 或着色器编译器。

## 在 Ubuntu 上复测

将压缩包和同名 `.sha256` 文件放在同一个可执行程序的本地目录。安装 Vulkan 加载器、显卡对应的 Vulkan 驱动及 Python 3 后，在该目录中执行以下命令。

~~~bash
sha256sum -c Frayxel-SDK-0.9.2-Vulkan-linux-x86_64-dev.tar.gz.sha256
tar -xzf Frayxel-SDK-0.9.2-Vulkan-linux-x86_64-dev.tar.gz
cd Frayxel-Linux-x86_64
bash check.sh --full
~~~

查看终端打印的 `frayxel-test.*` 目录。保留 `report.txt`、`preview.png` 和 `rails.png` 供跨设备复查。先看日志中的实际设备名，再对比同一档位的画面。出现 `llvmpipe` 表示软件渲染。显卡或驱动变化可能造成舍入差异。

## 与已有开发包的差异

| 项目 | Linux v0.9.2 开发版 | Android v0.9.1 开发版 | Windows v0.9.1 正式版 |
|---|---|---|---|
| 目标 | x86_64，glibc | arm64-v8a 和 x86_64，Android API 29+ | x64 |
| 图形后端 | Vulkan | Vulkan | D3D11、D3D12、Vulkan |
| Vulkan 库 | `lib/libfrayxel_vk.so.0` | `jniLibs/<ABI>/libfrayxel_vk.so` | `frayxel_vk.dll` |
| 栏杆校正 | 标准、平衡档全分辨率 SDR 光流 | 无 | 无 |

Windows 的 v0.9.2 源码另在 D3D11 上启用栏杆校正。各平台请使用对应开发包中的头文件和库。

已在 Debian WSL2 通过 Mesa 软件 Vulkan 测试，并通过 Mesa Dozen 在 T600 和 AMD 核显上验证插帧。Dozen 使用 Windows D3D12 转译。原生 Ubuntu、Arch Linux、SteamOS 及 Steam Deck 的兼容性与性能仍待验证。
