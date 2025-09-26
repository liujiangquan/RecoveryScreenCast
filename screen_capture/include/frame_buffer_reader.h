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

#include <stdint.h>
#include <vector>

#include "minui/minui.h"

// declare Rect structure
struct Rect {
    uint32_t x, y, width, height;
};

class FrameBufferReader {
public:
    struct FrameData {
        uint8_t* data;
        uint32_t width;
        uint32_t height;
        uint32_t stride;
        PixelFormat format;
        uint64_t timestamp;
        bool is_dirty;
        bool owns_data;  // mark if owns data ownership
        bool has_changes;  // mark if has changes (based on surface pointer detection)
        
        FrameData() : data(nullptr), width(0), height(0), stride(0), 
                     format(PixelFormat::UNKNOWN), timestamp(0), 
                     is_dirty(false), owns_data(false), has_changes(false) {}
        
        ~FrameData() {
            if (owns_data && data) {
                delete[] data;
                data = nullptr;
            }
        }
        
        // disable copy constructor and assignment, avoid duplicate release
        FrameData(const FrameData&) = delete;
        FrameData& operator=(const FrameData&) = delete;
        
        // move constructor and assignment
        FrameData(FrameData&& other) noexcept 
            : data(other.data), width(other.width), height(other.height),
              stride(other.stride), format(other.format), timestamp(other.timestamp),
              is_dirty(other.is_dirty), owns_data(other.owns_data) {
            other.data = nullptr;
            other.owns_data = false;
        }
        
        FrameData& operator=(FrameData&& other) noexcept {
            if (this != &other) {
                if (owns_data && data) {
                    delete[] data;
                }
                data = other.data;
                width = other.width;
                height = other.height;
                stride = other.stride;
                format = other.format;
                timestamp = other.timestamp;
                is_dirty = other.is_dirty;
                owns_data = other.owns_data;
                
                other.data = nullptr;
                other.owns_data = false;
            }
            return *this;
        }
    };

    FrameBufferReader() = default;
    ~FrameBufferReader() = default;

    bool ReadFromSurface(GRSurface* surface, FrameData& frame);
    bool ReadRegion(GRSurface* surface, const Rect& region, FrameData& frame);
    
    // simple surface pointer change detection
    bool CheckSurfaceChanged(GRSurface* surface);

private:
    void ConvertPixelFormat(const FrameData& src, FrameData& dst);
    
    // pixel format conversion function
    void ConvertARGBToRGBA(const FrameData& src, FrameData& dst);
    void ConvertBGRAToRGBA(const FrameData& src, FrameData& dst);
    void ConvertABGRToRGBA(const FrameData& src, FrameData& dst);
    void ConvertRGBXToRGBA(const FrameData& src, FrameData& dst);
    void ConvertRGBAWithStride(const FrameData& src, FrameData& dst);
    
    // Surface pointer change detection
    GRSurface* last_surface_ = nullptr;  // last surface pointer
    uint64_t last_capture_time_ = 0;     // last capture time
};