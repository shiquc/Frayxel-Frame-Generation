# Frayxel Linux 源码构建与打包

从仓库根目录或解压后的源码包根目录执行。只想运行预编译 SDK 时，直接查看 SDK 根目录的 `README.md`。

Linux 使用独立的 `native/linux/CMakeLists.txt`，与 Android 共用 Vulkan 核心、公开头文件、宿主示例和回归测试。默认构建 67 个 SPIR-V 模块，运动修正和合成共用 `frayxel/` 中的 HLSL，保留移动端的专用搜索内核。无需安装 Android NDK。

## 使用源码包自带的着色器

环境需要 CMake 3.22+、Ninja、C11 和 C++17 编译器以及 Vulkan 开发文件。Ubuntu 上可安装 `build-essential cmake ninja-build libvulkan-dev`。测试还需要 Vulkan 驱动。Python 3 用于栏杆测试和打包。

~~~bash
sha256sum -c SHA256SUMS
cmake -S native/linux -B build/prebuilt -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DFX_SHADERS="$PWD/prebuilt"
cmake --build build/prebuilt
ctest --test-dir build/prebuilt --output-on-failure
cmake --install build/prebuilt --prefix "$PWD/build/Frayxel-Linux-x86_64"
~~~

`FX_SHADERS` 指向包含 `spv.h` 的目录。修改 HLSL 后需要重新生成着色器。完整仓库默认不存放这个生成文件。

## 从 HLSL 构建并打包

在 PATH 中提供支持 SPIR-V 的 `dxc` 和 `spirv-val`。使用独立构建目录，避免沿用上一次配置中的 `FX_SHADERS`。

~~~bash
cmake -S native/linux -B build/linux -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/linux
ctest --test-dir build/linux --output-on-failure
cmake --install build/linux --prefix "$PWD/build/Frayxel-Linux-x86_64"
bash build/Frayxel-Linux-x86_64/check.sh --full
python3 native/linux/package.py build/Frayxel-Linux-x86_64 build/dist --shaders build/linux/shaders
~~~

打包脚本从安装目录选取库、头文件、文档、示例和测试程序，生成带相对符号链接的 SDK 压缩包及 SHA-256 文件。传入 `--shaders` 会额外生成包含 `prebuilt/spv.h` 的源码包。自行构建时，运行库依赖由本机工具链决定。发布前在目标环境核对 `ldd lib/libfrayxel_vk.so.0` 和 `ldd bin/fx_pair` 的结果。

## 对照验证

- 无可用 Vulkan 设备时可用 `ctest --test-dir build/linux -R linux_abi --output-on-failure` 单独验证版本与 C 接口。仍需 Vulkan 加载器。
- 用 `-DFRAYXEL_LINE_FLOW=OFF` 在另一个构建目录生成对照版本。在空目录执行 `python3 -B /path/to/rails.py /path/to/bin/fx_pair --control`，记录关闭校正时的误差。默认栏杆回归门限只用于开启校正的版本。
- 用 `-DFRAYXEL_RANKED_FLOW=OFF` 关闭分档光流和新合成，用 `-DFRAYXEL_HDR_EDGES=OFF` 关闭 HDR 固定轮廓和边缘修正。修改开关时从 HLSL 重新生成，预编译头必须与三项开关一致。打包源码需启用全部三项。
