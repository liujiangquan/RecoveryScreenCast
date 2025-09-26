/*
 * Copyright (C) 2024 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#pragma once

#include <atomic>
#include <functional>
#include <memory>
#include <thread>
#include <vector>

#include "adb_transport_service.h"
#include "frame_buffer_reader.h"
#include "image_encoder.h"
#include "key_injector.h"

class ScreenCaptureService {
public:
    ScreenCaptureService() = default;
    ~ScreenCaptureService();

    bool Initialize();
    bool Start();
    void Stop();
    
    bool IsRunning() const { return service_running_.load(); }
    bool IsCaptureEnabled() const { return capture_enabled_.load(); }

private:
    void StartCaptureService();
    void StopCaptureService();
    void HandleKeyCommand(AdbTransportService::KeyType key_type);
    
    void CaptureLoop();
    void CaptureAndSendFrame(GRSurface* surface, ImageEncoder& encoder);
    GRSurface* GetCurrentDisplaySurface();
    uint64_t GetCurrentTimestamp();

    std::unique_ptr<AdbTransportService> adb_transport_service_;
    std::unique_ptr<FrameBufferReader> frame_reader_;
    std::unique_ptr<KeyInjector> key_injector_;
    
    std::atomic<bool> service_running_{false};
    std::atomic<bool> capture_enabled_{false};
    std::thread capture_thread_;
};