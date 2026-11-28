# Touch Bar (DFR) Display Driver — UMDF 2

[English](./README.md) | 简体中文

将 [imbushuo/DFRDisplayKm](https://github.com/imbushuo/DFRDisplayKm) 移植为
**UMDF 2.15 用户态 USB 显示驱动**，输出 `DFRDisplayUmdf.dll`。
Windows 自带的 `WUDFRd.sys` 将请求送至用户态驱动宿主，USB 传输使用
`UmdfDispatcher=NativeUSB`。

保留原设备接口 GUID `{2003cacd-9e7c-477c-ab06-a5a8bbb1a63e}`、
IOCTL 编号、16 字节应用帧头和 RGB24 数据布局，供现有
`TouchBar.exe` / DFRContentHost 使用。Fn 通知仍使用原来的两个 Apple
IOCTL，兼容别名为 `\\.\AppleDFR`；真实 Apple 键盘的内核客户端需要实机验证。
HID 触摸接口由 Windows 自带的 HID 驱动处理。

为保持原目录及工程引用，解决方案和源目录仍叫 `DFRDisplayKm`；
Visual Studio 中的驱动项目名及所有安装产物已改为 `DFRDisplayUmdf`。

## 构建

### Visual Studio / WDK

安装 Visual Studio 的 C++ 桌面开发组件、匹配版本的 Windows SDK / WDK，
以及 WDK 的 Visual Studio 集成。在 Developer PowerShell 中执行：

```powershell
msbuild .\src\DFRDisplayKm\DFRDisplayKm.vcxproj /m /p:Configuration=Release /p:Platform=x64
# ARM64 工程也已配置，需要安装相应的 MSVC 编译器和运行库。
msbuild .\src\DFRDisplayKm\DFRDisplayKm.vcxproj /m /p:Configuration=Release /p:Platform=ARM64
```

`DFRDisplayKm.sln` 还包含原来的 .NET Framework 4.7.2 示例应用；
只构建驱动不需要其 targeting pack。工程默认关闭自动签名。

### LLVM 构建（本机已验证）

没有 MSBuild 时，可使用 `clang-cl`、`lld-link`、`llvm-dlltool`、WDK 和 Python：

```powershell
.\tools\Build-LLVM.ps1
.\tools\Build-LLVM.ps1 -Configuration Debug
```

脚本自动查找已安装的 SDK / WDK，固定使用 UMDF 2.15 头文件和加载桩。
默认使用 LLVM-MinGW 的 C 头文件；Windows、USB、WDF 头文件和库均来自 SDK / WDK。
所有驱动源文件开启 `/GS` 和控制流保护；DLL 启动及安全 cookie 初始化使用
微软的 `BufferOverflowU.lib`，所需 C 函数来自 Windows 系统运行库。

输出目录为 `build\DFRDisplayUmdf\x64\Release`，包含 DLL、两个 INF 和两个 CAT。
Debug 在对应目录输出。ARM64 的 LLVM 构建需要用 `-CrtIncludePath`
指定 MSVC C 运行库头文件；本机的 x64 MinGW 头文件不支持 ARM64，
因此 ARM64 构建尚未验证。

## 签名与安装

先关闭正在访问设备的 TouchBar 应用。生成开发签名包：

```powershell
.\tools\Sign-Driver.ps1
```

脚本在 `CurrentUser\My` 生成一张自签名代码签名证书，签名 DLL，
重新生成目录哈希并签名两个 CAT，导出 `DFRDisplayUmdf.cer`。
可以通过 `-CertificateThumbprint` 重用该证书。脚本不会导入机器信任库或安装驱动。
自行分发时应使用适合目标环境的受信任发布者证书。

在**管理员 PowerShell** 中信任自己的开发证书，再安装显示接口：

```powershell
$package = Join-Path (Get-Location) 'build\DFRDisplayUmdf\x64\Release'
certutil -addstore Root "$package\DFRDisplayUmdf.cer"
certutil -addstore TrustedPublisher "$package\DFRDisplayUmdf.cer"
pnputil /add-driver "$package\DFRDisplayUmdf.inf" /install
```

这份包的自定义代码运行在用户态；无需为了加载自定义 KMDF `.sys` 开启
TESTSIGNING 或关闭 Secure Boot。驱动包仍接受 Windows 的签名及发布者信任检查。

显示 INF 只匹配以下接口：

- `USB\VID_05AC&PID_8302&MI_01`
- `USB\VID_05AC&PID_8600&MI_01`

Touch8 已有 `MI_01` 时只安装 `DFRDisplayUmdf.inf`。
`DFRUsbCcgp.inf` 是可选的 Apple 复合父设备配置包，用于需要切换显示配置的真实硬件，
沿用上游的 `OriginalConfigurationValue=1`。仅在没有显示接口且硬件需要此配置时安装。

如果 `pnputil` 仅将包加入 Driver Store，而设备仍使用旧驱动，
在设备管理器中为 **MI_01 显示接口**选择“更新驱动程序 → 浏览我的电脑 →
让我从可用驱动程序列表中选取 → 从磁盘安装”，选择新的显示 INF。
然后确认设备显示为 **Touch Bar Display (UMDF 2)**，无设备错误码，再启动 `TouchBar.exe`。

回退时同样在设备管理器中选择之前的显示接口驱动。卸载开发包前，可用
`pnputil /enum-drivers` 查到其发布名，然后对确认过的 `oemNN.inf` 使用
`pnputil /delete-driver oemNN.inf /uninstall`。保留或删除开发证书可按自己的使用需要决定。

## 接口及协议修正

- `IOCTL_DFR_UPDATE_FRAMEBUFFER`：同步更新 RGB24 矩形。
- `IOCTL_DFR_CLEAR_FRAMEBUFFER`：同步发送全黑帧。
- `IOCTL_DFR_QUERY_FN_KEY`：等待下一次 Fn 通知，结果为一字节状态。
- `IOCTL_DFR_QUERY_DEVICE`：保留定义，沿用上游的未实现行为。

UMDF 版将默认队列改为顺序分发，保证同一帧的 USB 写入和 UDCL 读取不会被
其他请求打断。USB 读写及管道复位有超时；拒绝短写、短报文、空矩形、
越界矩形和不足的像素缓冲区。Fn 请求转发失败只完成一次。

协议层兼容上游旧响应头及 Touch8 使用的 `0x01120002` 响应头，
检查 GINF 的尺寸和像素格式。帧消息对齐到 16 字节，使用 80 字节帧尾，
在帧尾发送完整 64 位帧 ID，并核对 UDCL 的消息键和完整 ID。
修复了上游将 UDCL 消息键与 8 位 `FrameId` 比较的问题，以及清屏命令键的
`CLDR` / `CLRD` 拼写错误。
这些更改参考当前 Touch8 的 `dfr_mcu_reference.h` 和 `usb_dfr.c` 报文布局。

## 验证范围

已在 Windows SDK / WDK `10.0.28000.0`、UMDF 2.15、LLVM 23 下完成：

- x64 Release / Debug 全部驱动源文件编译、DLL 链接和资源编译。
- 9 项针对编译后 C 协议函数的回归测试：初始化命令、捕获的 GINF、完整 64 位 UDCL、
  短报文、错误字段、尺寸溢出、RGB24 帧及帧尾布局。
- Inf2Cat 可签名性检查和目录生成，无错误或警告。

LLVM 构建自动运行协议测试，也可直接执行：

```powershell
python .\tests\test_protocol.py .\intermediate\DFRDisplayUmdf\x64\Release\protocol-tests.dll
```

**尚未验证**：Visual Studio/MSBuild 构建、ARM64 构建、真实 T1/T2 硬件、
Apple 键盘 Fn 联动，以及安装后的 Touch8 / `TouchBar.exe` 显示。
构建成功和目录签名成功不代表这些实机验证已经完成。

## 许可证

版权所有 (c) Bingxing Wang。保留所有权利。
本项目使用 [MIT 许可证](./LICENSE)。
