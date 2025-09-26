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

#include "../include/frame_buffer_reader.h"

#include <stdio.h>
#include <string.h>
#include <chrono>

bool FrameBufferReader::ReadFromSurface(GRSurface* surface, FrameData& frame) {
    if (!surface || !surface->data()) {
        return false;
    }
    
    FrameData raw_frame;
    raw_frame.data = surface->data();
    raw_frame.width = surface->width;
    raw_frame.height = surface->height;
    raw_frame.stride = surface->row_bytes;
    raw_frame.format = gr_pixel_format();
    raw_frame.timestamp = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now().time_since_epoch()
    ).count();
    raw_frame.is_dirty = true;
    
    ConvertPixelFormat(raw_frame, frame);
    frame.has_changes = true;
    
    return true;
}

bool FrameBufferReader::ReadRegion(GRSurface* surface, const Rect& region, FrameData& frame) {
    if (!surface || !surface->data()) {
        return false;
    }
    
    // check region boundary
    if (region.x + region.width > surface->width ||
        region.y + region.height > surface->height) {
        return false;
    }
    
    // temporarily implement as reading the entire surface, can be optimized to read only the specified region later
    return ReadFromSurface(surface, frame);
}

void FrameBufferReader::ConvertPixelFormat(const FrameData& src, FrameData& dst) {
    // initialize target frame data
    dst.width = src.width;
    dst.height = src.height;
    dst.timestamp = src.timestamp;
    dst.is_dirty = src.is_dirty;
    dst.format = PixelFormat::RGBA;  // convert to RGBA format
    
    // calculate target data size (compact format without padding)
    size_t target_size = src.width * src.height * 4;  // RGBA = 4 bytes/pixel
    dst.data = new uint8_t[target_size];
    dst.stride = src.width * 4;  // no padding stride
    dst.owns_data = true;  // mark if owns data ownership
    
    // convert based on source format
    switch (src.format) {
        case PixelFormat::ARGB:
            ConvertARGBToRGBA(src, dst);
            break;
        case PixelFormat::BGRA:
            ConvertBGRAToRGBA(src, dst);
            break;
        case PixelFormat::ABGR:
            ConvertABGRToRGBA(src, dst);
            break;
        case PixelFormat::RGBX:
            ConvertRGBXToRGBA(src, dst);
            break;
        case PixelFormat::RGBA:
            // already RGBA format, only need to remove stride padding
            ConvertRGBAWithStride(src, dst);
            break;
        default:
            // unknown format, try to directly copy and remove padding
            ConvertRGBAWithStride(src, dst);
            break;
    }
}

void FrameBufferReader::ConvertARGBToRGBA(const FrameData& src, FrameData& dst) {
    const uint8_t* src_ptr = src.data;
    uint8_t* dst_ptr = dst.data;
    
    for (uint32_t y = 0; y < src.height; y++) {
        const uint8_t* src_line = src_ptr + y * src.stride;
        uint8_t* dst_line = dst_ptr + y * dst.stride;
        
        for (uint32_t x = 0; x < src.width; x++) {
            // ARGB -> RGBA: [A][R][G][B] -> [R][G][B][A] convert to RGBA format
            uint8_t a = src_line[x * 4 + 0];
            uint8_t r = src_line[x * 4 + 1];
            uint8_t g = src_line[x * 4 + 2];
            uint8_t b = src_line[x * 4 + 3];
            
            dst_line[x * 4 + 0] = r;  // R
            dst_line[x * 4 + 1] = g;  // G
            dst_line[x * 4 + 2] = b;  // B
            dst_line[x * 4 + 3] = a;  // A
        }
    }
}

void FrameBufferReader::ConvertBGRAToRGBA(const FrameData& src, FrameData& dst) {
    const uint8_t* src_ptr = src.data;
    uint8_t* dst_ptr = dst.data;
    
    for (uint32_t y = 0; y < src.height; y++) {
        const uint8_t* src_line = src_ptr + y * src.stride;
        uint8_t* dst_line = dst_ptr + y * dst.stride;
        
        for (uint32_t x = 0; x < src.width; x++) {
            // BGRA -> RGBA: [B][G][R][A] -> [R][G][B][A] convert to RGBA format
            uint8_t b = src_line[x * 4 + 0];
            uint8_t g = src_line[x * 4 + 1];
            uint8_t r = src_line[x * 4 + 2];
            uint8_t a = src_line[x * 4 + 3];
            
            dst_line[x * 4 + 0] = r;  // R
            dst_line[x * 4 + 1] = g;  // G
            dst_line[x * 4 + 2] = b;  // B
            dst_line[x * 4 + 3] = a;  // A
        }
    }
}

void FrameBufferReader::ConvertABGRToRGBA(const FrameData& src, FrameData& dst) {
    const uint8_t* src_ptr = src.data;
    uint8_t* dst_ptr = dst.data;
    
    for (uint32_t y = 0; y < src.height; y++) {
        const uint8_t* src_line = src_ptr + y * src.stride;
        uint8_t* dst_line = dst_ptr + y * dst.stride;
        
        for (uint32_t x = 0; x < src.width; x++) {
            // ABGR -> RGBA: [A][B][G][R] -> [R][G][B][A] convert to RGBA format
            uint8_t a = src_line[x * 4 + 0];
            uint8_t b = src_line[x * 4 + 1];
            uint8_t g = src_line[x * 4 + 2];
            uint8_t r = src_line[x * 4 + 3];
            
            dst_line[x * 4 + 0] = r;  // R
            dst_line[x * 4 + 1] = g;  // G
            dst_line[x * 4 + 2] = b;  // B
            dst_line[x * 4 + 3] = a;  // A
        }
    }
}

void FrameBufferReader::ConvertRGBXToRGBA(const FrameData& src, FrameData& dst) {
    const uint8_t* src_ptr = src.data;
    uint8_t* dst_ptr = dst.data;
    
    for (uint32_t y = 0; y < src.height; y++) {
        const uint8_t* src_line = src_ptr + y * src.stride;
        uint8_t* dst_line = dst_ptr + y * dst.stride;
        
        for (uint32_t x = 0; x < src.width; x++) {
            // RGBX -> RGBA: [R][G][B][X] -> [R][G][B][A] (X set to 255)
            dst_line[x * 4 + 0] = src_line[x * 4 + 0];  // R
            dst_line[x * 4 + 1] = src_line[x * 4 + 1];  // G
            dst_line[x * 4 + 2] = src_line[x * 4 + 2];  // B
            dst_line[x * 4 + 3] = 255;  // A (set to opaque)
        }
    }
}

void FrameBufferReader::ConvertRGBAWithStride(const FrameData& src, FrameData& dst) {
    const uint8_t* src_ptr = src.data;
    uint8_t* dst_ptr = dst.data;
    
    for (uint32_t y = 0; y < src.height; y++) {
        const uint8_t* src_line = src_ptr + y * src.stride;
        uint8_t* dst_line = dst_ptr + y * dst.stride;
        
        // directly copy, remove stride padding
        memcpy(dst_line, src_line, src.width * 4);
    }
}

bool FrameBufferReader::CheckSurfaceChanged(GRSurface* surface) {
    // simple change detection: based on time interval
    // send every 100ms to ensure data synchronization
    
    uint64_t current_time = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now().time_since_epoch()
    ).count();
    
    static uint64_t last_send_time = 0;
    static int frame_count = 0;
    frame_count++;
    
    // send every 100ms, or the first frame
    bool should_send = (last_send_time == 0) || (current_time - last_send_time >= 100);
    
    if (should_send) {
        last_send_time = current_time;
    } else {
    }
    
    // update state
    last_surface_ = surface;
    last_capture_time_ = current_time;
    
    return should_send;
}
