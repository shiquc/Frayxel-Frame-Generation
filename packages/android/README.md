# Android Vulkan SDK 开发包

**[下载 v0.9.1 双架构开发包](Frayxel-SDK-0.9.1-Vulkan-android-dev.zip)** · [SHA-256](Frayxel-SDK-0.9.1-Vulkan-android-dev.zip.sha256) · [源码](../../native/android/) · [接入说明](../../native/android/INTEGRATION.md) · [实测记录](../../experiments/android/v0.9.1/)

面向 Android API 29 及以上的 C/C++ 宿主。解压后保留 FrayxelAndroid 目录结构，使用 FrayxelAndroid.cmake 导入 Frayxel::Vulkan。宿主负责 Vulkan 设备、图像、采集、调度和呈现。该开发包只供 SDK 接入，不包含独立 APP 或 APK。

| 包内路径 | 用途 |
|---|---|
| jniLibs/arm64-v8a/libfrayxel_vk.so | ARM64 原生库，在 REDMI K80 Ultra 上验证 |
| jniLibs/x86_64/libfrayxel_vk.so | x86_64 原生库，在 Android 17 模拟器上验证 |
| include/、FrayxelAndroid.cmake | C ABI V2 头文件、CMake 导入目标 |
| sample/、README.md | 命令行测试宿主及接入说明 |
| LICENSE、NOTICE.toolchain | 项目许可及工具链声明 |

包内库对应 [Android 实验归档](../../experiments/android/v0.9.1/records.zip) 中 app-sdk/logs/ 下的 phone-sha.log 和 emulator.log。SDK 按开发版提供，Windows 的正式版本和保留规则独立维护。
