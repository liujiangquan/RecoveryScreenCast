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

#include "frame_buffer_reader.h"

class ImageEncoder {
public:
    enum EncodingType {
        RAW_RGB,
        JPEG,
        PNG,
        SIMPLE_RLE
    };
    
    struct EncodedFrame {
        std::vector<uint8_t> data;
        EncodingType type;
        uint32_t width;
        uint32_t height;
        uint64_t timestamp;
    };

    ImageEncoder();
    ~ImageEncoder() = default;

    bool EncodeFrame(const FrameBufferReader::FrameData& frame, EncodedFrame& encoded);
    void SetQuality(uint8_t quality) { jpeg_quality_ = quality; }
    void SetEncodingType(EncodingType type) { encoding_type_ = type; }

private:
    bool EncodeRaw(const FrameBufferReader::FrameData& frame, EncodedFrame& encoded);
    bool EncodeJpeg(const FrameBufferReader::FrameData& frame, EncodedFrame& encoded);
    bool EncodePng(const FrameBufferReader::FrameData& frame, EncodedFrame& encoded);
    bool EncodeRLE(const FrameBufferReader::FrameData& frame, EncodedFrame& encoded);

    EncodingType encoding_type_ = RAW_RGB;
    uint8_t jpeg_quality_ = 80;
};