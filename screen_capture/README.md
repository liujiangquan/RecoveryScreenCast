# Android Recovery 投屏功能设计文档

## 概述

本模块实现了 Android Recovery 模式下的实时屏幕投屏功能，允许通过 ADB 连接将 Recovery 界面的屏幕内容实时传输到客户端，并支持远程按键控制。

## 功能特性

- **实时屏幕捕获**：以 15fps 的帧率实时捕获 Recovery 界面
- **多格式支持**：支持 RAW_RGB、JPEG、PNG 等多种图像编码格式
- **像素格式转换**：自动处理 ARGB、RGBA、BGRA 等不同像素格式
- **网络传输**：基于 TCP Socket 的可靠数据传输
- **远程控制**：支持音量键和电源键的远程控制
- **多客户端支持**：支持多个客户端同时连接
- **错误恢复**：具备自动重连和错误恢复机制

## 系统架构

### 核心组件

```
┌─────────────────────────────────────────────────────────────┐
│                    ScreenCaptureService                     │
│                     (主服务控制器)                           │
└─────────────────┬───────────────────────────────────────────┘
                  │
    ┌─────────────┼─────────────┐
    │             │             │
    ▼             ▼             ▼
┌─────────┐ ┌─────────────┐ ┌─────────┐
│FrameBuffer│ │AdbTransport │ │KeyInjector│
│  Reader   │ │   Service   │ │          │
└─────────┘ └─────────────┘ └─────────┘
    │             │             │
    ▼             ▼             ▼
┌─────────┐ ┌─────────────┐ ┌─────────┐
│ImageEncoder│ │Socket Server│ │Input Device│
│           │ │             │ │           │
└─────────┘ └─────────────┘ └─────────┘
```

### 模块说明

#### 1. ScreenCaptureService (主服务)
- **职责**：协调各个组件，管理整个投屏流程
- **功能**：
  - 初始化各个子模块
  - 管理捕获线程的生命周期
  - 处理按键命令
  - 控制服务的启动和停止

#### 2. FrameBufferReader (帧缓冲读取器)
- **职责**：从 Recovery 图形系统读取屏幕数据
- **功能**：
  - 获取当前显示的 Surface
  - 处理像素格式转换
  - 管理帧数据的内存
  - 支持多种像素格式（ARGB、RGBA、BGRA等）

#### 3. AdbTransportService (ADB传输服务)
- **职责**：处理网络通信和数据传输
- **功能**：
  - 管理 TCP Socket 服务器
  - 处理客户端连接和断开
  - 发送屏幕数据和按键命令
  - 实现数据包格式化和校验

#### 4. ImageEncoder (图像编码器)
- **职责**：将原始帧数据编码为指定格式
- **功能**：
  - 支持 RAW_RGB 格式（默认）
  - 预留 JPEG、PNG 编码接口
  - 处理图像压缩和优化

#### 5. KeyInjector (按键注入器)
- **职责**：模拟物理按键操作
- **功能**：
  - 注入音量+/-按键
  - 注入电源按键
  - 直接操作 Linux 输入设备

## 数据流程

### 屏幕捕获流程

```
1. Recovery界面更新
   ↓
2. FrameBufferReader::ReadFromSurface()
   - 获取当前显示的Surface
   - 读取原始像素数据
   - 转换像素格式为RGBA
   ↓
3. ImageEncoder::EncodeFrame()
   - 将帧数据编码为指定格式
   - 生成压缩后的图像数据
   ↓
4. AdbTransportService::SendFrame()
   - 创建数据包头部
   - 通过Socket发送到客户端
   ↓
5. 客户端接收并显示
```

### 按键控制流程

```
1. 客户端发送按键命令
   - 格式: "KEY_COMMAND:VOLUME_UP"
   - 支持: up/down/enter 或 VOLUME_UP/VOLUME_DOWN/POWER
   ↓
2. AdbTransportService::ProcessKeyCommand()
   - 解析命令字符串
   - 转换为KeyType枚举
   ↓
3. ScreenCaptureService::HandleKeyCommand()
   - 根据按键类型调用对应方法
   ↓
4. KeyInjector::InjectXXX()
   - 打开对应的输入设备
   - 写入input_event结构
   - 模拟按键按下和释放
   ↓
5. Recovery系统接收按键事件
```

## 技术实现

### 像素格式处理

系统支持多种像素格式的自动转换：

```cpp
// 支持的源格式
enum PixelFormat {
    ARGB,    // Alpha-Red-Green-Blue
    RGBA,    // Red-Green-Blue-Alpha  
    BGRA,    // Blue-Green-Red-Alpha
    ABGR,    // Alpha-Blue-Green-Red
    RGBX,    // Red-Green-Blue-X
    RGB565   // 16-bit RGB
};

// 统一转换为RGBA格式
void ConvertPixelFormat(const FrameData& source, FrameData& target);
```

### 网络协议

#### 数据包格式

```cpp
struct PacketHeader {
    uint32_t magic = 0x52435253;    // "RCRS" - Recovery Screen
    uint32_t version = 1;           // 协议版本
    uint32_t packet_type;           // 包类型 (1=帧数据, 2=屏幕信息)
    uint32_t payload_size;          // 载荷大小
    uint64_t timestamp;             // 时间戳
    uint32_t sequence_id;           // 序列号
    uint32_t checksum;              // 校验和
};
```

#### 帧数据包

```cpp
struct FramePacket {
    PacketHeader header;
    uint32_t width;                 // 屏幕宽度
    uint32_t height;                // 屏幕高度
    uint32_t encoding;              // 编码格式
    uint8_t data[];                 // 图像数据
};
```

### 设备映射

按键注入使用以下设备映射：

```cpp
// 电源按键设备
static constexpr const char* POWER_DEVICE = "/dev/input/event0";

// 音量按键设备  
static constexpr const char* VOLUME_DEVICE = "/dev/input/event1";
```

## 配置参数

### 服务配置

```cpp
struct ServiceConfig {
    uint32_t buffer_size = 1024 * 1024;  // 1MB 缓冲区
    uint32_t max_frame_rate = 15;         // 最大帧率 15fps
    bool enable_compression = true;        // 启用压缩
    int listen_port = 8080;               // 监听端口
};
```

### 编译配置

```bp
cc_library_static {
    name: "librecovery_screen_capture",
    recovery_available: true,
    
    srcs: [
        "src/adb_transport_service.cpp",
        "src/frame_buffer_reader.cpp", 
        "src/image_encoder.cpp",
        "src/key_injector.cpp",
        "src/screen_capture_service.cpp",
    ],
    
    export_include_dirs: [
        "include",
    ],
    
    cflags: [
        "-Wall",
        "-Werror",
        "-DALLOW_SCREEN_CAPTURE",
    ],
}
```

## 使用方法

### 1. 编译集成

在 `recovery_main.cpp` 中集成：

```cpp
#ifdef ALLOW_SCREEN_CAPTURE
#include "screen_capture_service.h"

// 在main函数中初始化
ScreenCaptureService screen_capture;
if (screen_capture.Initialize()) {
    screen_capture.Start();
}
#endif
```

### 2. 客户端连接

```bash
# 设置ADB端口转发
adb forward tcp:8080 tcp:8080

# 连接到投屏服务
telnet localhost 8080
```

### 3. 按键控制

客户端可以发送以下命令：

```
KEY_COMMAND:up          # 音量+
KEY_COMMAND:down        # 音量-  
KEY_COMMAND:enter       # 电源键
KEY_COMMAND:VOLUME_UP   # 音量+ (完整格式)
KEY_COMMAND:VOLUME_DOWN # 音量- (完整格式)
KEY_COMMAND:POWER       # 电源键 (完整格式)
```

## 性能优化

### 帧率控制
- 目标帧率：15fps
- 帧间隔：66.7ms
- 动态调整：根据网络状况调整帧率

### 内存管理
- 使用 RAII 模式管理资源
- 帧数据使用移动语义避免拷贝
- 及时释放不再使用的缓冲区

### 网络优化
- TCP_NODELAY 减少延迟
- 数据包校验确保完整性
- 自动重连机制

## 错误处理

### 常见错误及处理

1. **设备初始化失败**
   - 检查输入设备权限
   - 验证设备文件存在性

2. **网络连接失败**
   - 检查端口占用
   - 验证防火墙设置

3. **屏幕捕获失败**
   - 检查图形后端可用性
   - 验证Surface指针有效性

4. **按键注入失败**
   - 检查设备权限
   - 验证按键码有效性

## 安全考虑

- 仅在本地网络环境使用
- 需要ADB调试权限
- 按键注入需要root权限
- 建议仅在开发环境启用

## 扩展性

### 支持的扩展功能

1. **更多编码格式**：JPEG、PNG、WebP
2. **音频传输**：同步传输音频数据
3. **文件传输**：支持文件上传下载
4. **多屏支持**：支持多个屏幕同时投屏
5. **录制功能**：本地录制投屏内容

### 接口设计

所有核心组件都提供了清晰的接口，便于扩展和测试：

```cpp
// 主服务接口
class ScreenCaptureService {
public:
    bool Initialize();
    bool Start();
    void Stop();
    bool IsRunning() const;
};

// 传输服务接口
class AdbTransportService {
public:
    bool StartService(const ServiceConfig& config);
    void StopService();
    bool SendFrame(const EncodedFrame& frame);
};

// 按键注入接口
class KeyInjector {
public:
    bool Initialize();
    bool InjectVolumeUp();
    bool InjectVolumeDown();
    bool InjectPowerButton();
};
```

## 版本历史

- **v1.0** (2024-09): 初始版本，支持基本投屏功能
- **v1.1** (2024-09): 添加按键控制功能
- **v1.2** (2024-09): 优化目录结构，改进错误处理

## 许可证

Copyright (C) 2024 The Android Open Source Project

Licensed under the Apache License, Version 2.0
