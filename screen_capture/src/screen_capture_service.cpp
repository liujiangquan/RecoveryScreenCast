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

#include "../include/screen_capture_service.h"

#include <stdio.h>
#include <chrono>
#include <thread>

#include <android-base/properties.h>
#include "minui/minui.h"
#include "../minui/graphics.h"
#include "../minui/graphics_drm.h"
#include "../include/adb_transport_service.h"
#include "../recovery_ui/include/recovery_ui/ui.h"
#include "../include/key_injector.h"

// get current backend from minui public interface
extern MinuiBackend* GetCurrentBackend();

// declare RecoveryUI global variable
extern RecoveryUI* ui;

ScreenCaptureService::~ScreenCaptureService() {
    Stop();
}

bool ScreenCaptureService::Initialize() {
    
    // initialize ADB transport service and frame buffer reader
    adb_transport_service_ = std::make_unique<AdbTransportService>();
    frame_reader_ = std::make_unique<FrameBufferReader>();
    key_injector_ = std::make_unique<KeyInjector>();
    
    // initialize key injector
    if (!key_injector_->Initialize()) {
    }
    
    // set key command callback
    adb_transport_service_->SetKeyCommandCallback(
        [this](AdbTransportService::KeyType key_type) {
            HandleKeyCommand(key_type);
        }
    );
    
    return true;
}

bool ScreenCaptureService::Start() {
    if (service_running_.load()) {
        return false;
    }
    
    service_running_ = true;
    capture_thread_ = std::thread([this]() {
        CaptureLoop();
    });
    
    return true;
}

void ScreenCaptureService::Stop() {
    if (!service_running_.load()) {
        return;
    }
    
    
    service_running_ = false;
    capture_enabled_ = false;
    
    if (adb_transport_service_) {
        adb_transport_service_->StopService();
    }
    
    if (capture_thread_.joinable()) {
        capture_thread_.join();
    }
    
}

void ScreenCaptureService::StartCaptureService() {
    if (capture_enabled_.load()) {
        return; // already enabled
    }
    
    // start ADB transport service
    AdbTransportService::ServiceConfig config;
    config.buffer_size = 1024 * 1024;  // 1MB buffer
    config.max_frame_rate = 15;         // max frame rate
    config.enable_compression = true;    // enable compression
    config.listen_port = 8080;          // listen port 8080
    
    if (adb_transport_service_->StartService(config)) {
        capture_enabled_ = true;
    } else {
    }
}

void ScreenCaptureService::StopCaptureService() {
    if (!capture_enabled_.load()) {
        return; // already stopped
    }
    
    capture_enabled_ = false;
    
    if (adb_transport_service_) {
        adb_transport_service_->StopService();
    }
    
}

void ScreenCaptureService::CaptureLoop() {
    ImageEncoder encoder;
    
    // set lower frame rate to reduce CPU usage
    const uint32_t target_fps = 15;
    const uint32_t frame_interval_ms = 1000 / target_fps;
    
    
    // loop to check if the capture service is started
    bool service_started = false;
    int start_attempts = 0;
    const int max_start_attempts = 10000;
    
    while (service_running_.load()) {
        // if the capture service is not started, try to start it
        if (!service_started && !capture_enabled_.load() && start_attempts < max_start_attempts) {
            StartCaptureService();
            start_attempts++;
            
            // check if the capture service is started successfully
            if (capture_enabled_.load()) {
                service_started = true;
            } else {
                std::this_thread::sleep_for(std::chrono::seconds(2));
                continue;
            }
        }
        
        if (!capture_enabled_.load()) {
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
            continue;
        }
        
        // check if there is a client connected (ADB transport service)
        if (!adb_transport_service_->HasActiveConnection()) {
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
            continue;
        }
        

        if (auto* current_surface = GetCurrentDisplaySurface()) {
            CaptureAndSendFrame(current_surface, encoder);
        }
        
        std::this_thread::sleep_for(std::chrono::milliseconds(frame_interval_ms));
    }
    
}

GRSurface* ScreenCaptureService::GetCurrentDisplaySurface() {
    // get current backend for screen capture
    MinuiBackend* backend = GetCurrentBackend();
    if (!backend) {
        return nullptr;
    }
    
    // try to get the current displayed surface, not the drawing surface
    // this ensures we capture what the user actually sees
    GRSurface* displayed_surface = backend->GetCurrentDisplayedSurface();
    if (displayed_surface) {
        return displayed_surface;
    }
    
    // if GetCurrentDisplayedSurface is not available, fallback to GetCurrentDisplaySurface
    GRSurface* drawing_surface = backend->GetCurrentDisplaySurface();
    
    return drawing_surface;
}


void ScreenCaptureService::CaptureAndSendFrame(GRSurface* surface, ImageEncoder& encoder) {
    if (!surface || !frame_reader_) {
        return;
    }
    
    FrameBufferReader::FrameData frame_data;
    if (!frame_reader_->ReadFromSurface(surface, frame_data)) {
        return;
    }
    
    // temporarily disable change detection, send every time to ensure data consistency
    // TODO: later can be optimized to true pixel comparison detection
    
    ImageEncoder::EncodedFrame encoded;
    if (encoder.EncodeFrame(frame_data, encoded)) {
        adb_transport_service_->SendFrame(encoded);
    }
    // frame_data will be automatically released when the scope ends
}

uint64_t ScreenCaptureService::GetCurrentTimestamp() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now().time_since_epoch()
    ).count();
}

void ScreenCaptureService::HandleKeyCommand(AdbTransportService::KeyType key_type) {
    if (!key_injector_ || !key_injector_->IsAvailable()) {
        return;
    }
    
    switch (key_type) {
        case AdbTransportService::KEY_VOLUME_UP:
            key_injector_->InjectVolumeUp();
            break;
            
        case AdbTransportService::KEY_VOLUME_DOWN:
            key_injector_->InjectVolumeDown();
            break;
            
        case AdbTransportService::KEY_POWER_BUTTON:
            key_injector_->InjectPowerButton();
            break;
    }
}
