# Touch Bar (DFR) Display Driver — UMDF 2

English | [简体中文](./README.zh.md)

A port of [imbushuo/DFRDisplayKm](https://github.com/imbushuo/DFRDisplayKm) to a
**UMDF 2.15 user-mode USB display driver**, built as `DFRDisplayUmdf.dll`.
Windows' built-in `WUDFRd.sys` forwards requests to the user-mode driver host,
and USB transfers use `UmdfDispatcher=NativeUSB`.

The port preserves the original device interface GUID
`{2003cacd-9e7c-477c-ab06-a5a8bbb1a63e}`, IOCTL numbers, 16-byte application
frame header, and RGB24 data layout for existing `TouchBar.exe` / DFRContentHost
clients. Fn notifications still use the two original Apple IOCTLs, with
`\\.\AppleDFR` as the compatibility alias. Compatibility with the kernel-mode
client in the real Apple keyboard driver still needs hardware testing.
Windows' built-in HID driver handles the touch interface.

The solution and source directory retain the `DFRDisplayKm` name to preserve
existing paths and project references. The driver project name in Visual Studio
and all installation artifacts now use `DFRDisplayUmdf`.

## Building

### Visual Studio / WDK

Install Visual Studio's Desktop development with C++ workload, matching Windows
SDK / WDK versions, and the WDK's Visual Studio integration. Run these commands
in Developer PowerShell:

```powershell
msbuild .\src\DFRDisplayKm\DFRDisplayKm.vcxproj /m /p:Configuration=Release /p:Platform=x64
# ARM64 is also configured; install the corresponding MSVC compiler and runtime.
msbuild .\src\DFRDisplayKm\DFRDisplayKm.vcxproj /m /p:Configuration=Release /p:Platform=ARM64
```

`DFRDisplayKm.sln` also includes the original .NET Framework 4.7.2 sample
application. Its targeting pack is not required when building only the driver.
Automatic signing is disabled by default.

### LLVM build (verified locally)

Without MSBuild, you can use `clang-cl`, `lld-link`, `llvm-dlltool`, the WDK,
and Python:

```powershell
.\tools\Build-LLVM.ps1
.\tools\Build-LLVM.ps1 -Configuration Debug
```

The script discovers the installed SDK / WDK and uses the UMDF 2.15 headers
and loader stub. It uses LLVM-MinGW C headers by default; Windows, USB, and WDF
headers and libraries come from the SDK / WDK.
All driver source files are compiled with `/GS` and Control Flow Guard.
Microsoft's `BufferOverflowU.lib` provides DLL startup and security cookie
initialization, while the required C functions come from the Windows system
runtime.

The output directory is `build\DFRDisplayUmdf\x64\Release`, containing the DLL,
two INF files, and two CAT files. Debug builds use the corresponding Debug
directory. LLVM builds for ARM64 require MSVC C runtime headers supplied through
`-CrtIncludePath`. The local x64 MinGW headers do not support ARM64, so ARM64
builds have not been verified.

## Signing and installation

First, close any Touch Bar application that is accessing the device. Generate
a development-signed package:

```powershell
.\tools\Sign-Driver.ps1
```

The script creates a self-signed code-signing certificate in `CurrentUser\My`,
signs the DLL, regenerates the catalog hashes, signs both CAT files, and exports
`DFRDisplayUmdf.cer`. Use `-CertificateThumbprint` to reuse an existing
certificate. The script does not import the certificate into machine trust
stores or install the driver. For distribution, use a trusted publisher
certificate appropriate for the target environment.

In **an elevated PowerShell session**, trust your development certificate,
then install the display interface driver:

```powershell
$package = Join-Path (Get-Location) 'build\DFRDisplayUmdf\x64\Release'
certutil -addstore Root "$package\DFRDisplayUmdf.cer"
certutil -addstore TrustedPublisher "$package\DFRDisplayUmdf.cer"
pnputil /add-driver "$package\DFRDisplayUmdf.inf" /install
```

The custom code in this package runs in user mode and does not require loading
a custom KMDF `.sys`, enabling TESTSIGNING, or disabling Secure Boot.
Windows still checks the driver package's signatures and publisher trust.

The display INF matches only these interfaces:

- `USB\VID_05AC&PID_8302&MI_01`
- `USB\VID_05AC&PID_8600&MI_01`

If Touch8 already exposes `MI_01`, install only `DFRDisplayUmdf.inf`.
`DFRUsbCcgp.inf` is an optional Apple composite parent configuration package
for real hardware that requires a display configuration change. It retains
the upstream `OriginalConfigurationValue=1`. Install it only when the display
interface is missing and the hardware requires this configuration.

If `pnputil` only adds the package to the Driver Store and the device continues
to use the old driver, select the **MI_01 display interface** in Device Manager
and choose “Update driver → Browse my computer for drivers → Let me pick from
a list of available drivers → Have Disk,” then select the new display INF.
Confirm that the device appears as **Touch Bar Display (UMDF 2)** with no device
error code before starting `TouchBar.exe`.

To roll back, select the previous display interface driver in Device Manager.
Before uninstalling the development package, use `pnputil /enum-drivers` to
find its published name, then run
`pnputil /delete-driver oemNN.inf /uninstall` for the confirmed package.
Keep or remove the development certificate according to your needs.

## Interfaces and protocol fixes

- `IOCTL_DFR_UPDATE_FRAMEBUFFER`: synchronously updates an RGB24 rectangle.
- `IOCTL_DFR_CLEAR_FRAMEBUFFER`: synchronously sends an all-black frame.
- `IOCTL_DFR_QUERY_FN_KEY`: waits for the next Fn notification and returns
  a one-byte state.
- `IOCTL_DFR_QUERY_DEVICE`: retains its definition and the upstream
  unimplemented behavior.

The UMDF port uses sequential dispatch for the default queue, so other requests
cannot interrupt the USB writes and UDCL read for a frame. USB reads, writes,
and pipe resets have timeouts. The driver rejects short writes, short messages,
empty or out-of-bounds rectangles, and insufficient pixel buffers.
A failed Fn request forward completes the request only once.

The protocol layer accepts both the legacy upstream response header and
Touch8's `0x01120002` response header, and validates GINF dimensions and pixel
format. Frame messages are aligned to 16 bytes and use an 80-byte footer.
The footer carries the full 64-bit frame ID, and UDCL validation checks both
the message key and the full ID. This fixes the upstream comparison between
the UDCL message key and an 8-bit `FrameId`, as well as the `CLDR` / `CLRD`
typo in the clear command key.
These changes follow the current Touch8 message layouts in
`dfr_mcu_reference.h` and `usb_dfr.c`.

## Validation coverage

The following have been verified with Windows SDK / WDK `10.0.28000.0`,
UMDF 2.15, and LLVM 23:

- Compilation of all driver sources, DLL linking, and resource compilation
  for x64 Release / Debug.
- Nine regression tests against the compiled C protocol functions, covering
  initialization commands, captured GINF data, full 64-bit UDCL IDs, short
  messages, invalid fields, size overflow, and RGB24 frame and footer layouts.
- Inf2Cat signability checks and catalog generation, with no errors or warnings.

The LLVM build runs the protocol tests automatically. You can also run them
directly:

```powershell
python .\tests\test_protocol.py .\intermediate\DFRDisplayUmdf\x64\Release\protocol-tests.dll
```

**Not yet verified:** Visual Studio/MSBuild builds, ARM64 builds, real T1/T2
hardware, Apple keyboard Fn integration, or display output through
Touch8 / `TouchBar.exe` after installation. Successful builds and catalog
signing do not establish that these hardware checks have been completed.

## License

Copyright (c) Bingxing Wang. All rights reserved.
Licensed under the [MIT License](./LICENSE).
