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

#include "../include/image_encoder.h"

#include <stdio.h>
#include <string.h>

ImageEncoder::ImageEncoder() {
    // default using RAW format, reduce CPU overhead
    encoding_type_ = RAW_RGB;
}

bool ImageEncoder::EncodeFrame(const FrameBufferReader::FrameData& frame, EncodedFrame& encoded) {
    encoded.width = frame.width;
    encoded.height = frame.height;
    encoded.timestamp = frame.timestamp;
    encoded.type = encoding_type_;
    
    switch (encoding_type_) {
        case RAW_RGB:
            return EncodeRaw(frame, encoded);
        case JPEG:
            return EncodeJpeg(frame, encoded);
        case PNG:
            return EncodePng(frame, encoded);
        case SIMPLE_RLE:
            return EncodeRLE(frame, encoded);
        default:
            return false;
    }
}

bool ImageEncoder::EncodeRaw(const FrameBufferReader::FrameData& frame, EncodedFrame& encoded) {
    if (!frame.data) return false;
    
    // now frame.stride is already compact format without padding, directly use
    size_t data_size = frame.height * frame.stride;
    encoded.data.resize(data_size);
    memcpy(encoded.data.data(), frame.data, data_size);
    
    return true;
}

bool ImageEncoder::EncodeJpeg(const FrameBufferReader::FrameData& frame, EncodedFrame& encoded) {
    // simplified implementation: temporarily use RAW format
    // in actual project, can integrate libjpeg for JPEG encoding
    //printf("JPEG encoding not implemented, falling back to RAW\n");
    return EncodeRaw(frame, encoded);
}

bool ImageEncoder::EncodePng(const FrameBufferReader::FrameData& frame, EncodedFrame& encoded) {
    // simplified implementation: temporarily use RAW format
    // in actual project, can integrate libpng for PNG encoding
    //printf("PNG encoding not implemented, falling back to RAW\n");
    return EncodeRaw(frame, encoded);
}

bool ImageEncoder::EncodeRLE(const FrameBufferReader::FrameData& frame, EncodedFrame& encoded) {
    if (!frame.data) return false;
    
    // simple run length encoding implementation
    encoded.data.clear();
    encoded.data.reserve(frame.height * frame.stride);
    
    const uint32_t* pixels = reinterpret_cast<const uint32_t*>(frame.data);
    size_t pixel_count = (frame.height * frame.stride) / 4;
    
    for (size_t i = 0; i < pixel_count; ) {
        uint32_t current_pixel = pixels[i];
        uint32_t run_length = 1;
        
        // calculate length of consecutive same pixels
        while (i + run_length < pixel_count && 
               pixels[i + run_length] == current_pixel && 
               run_length < 255) {
            run_length++;
        }
        
        // store: length(1 byte) + pixel value(4 bytes)
        encoded.data.push_back(static_cast<uint8_t>(run_length));
        encoded.data.push_back((current_pixel >> 0) & 0xFF);
        encoded.data.push_back((current_pixel >> 8) & 0xFF);
        encoded.data.push_back((current_pixel >> 16) & 0xFF);
        encoded.data.push_back((current_pixel >> 24) & 0xFF);
        
        i += run_length;
    }
    
    return true;
}