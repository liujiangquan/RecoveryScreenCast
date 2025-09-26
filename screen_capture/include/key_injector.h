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

#include <linux/input.h>
#include <stdint.h>

class KeyInjector {
public:
    enum KeyType {
        KEY_VOLUME_UP = 0,
        KEY_VOLUME_DOWN = 1,
        KEY_POWER_BUTTON = 2
    };

    KeyInjector();
    ~KeyInjector();

    bool Initialize();
    bool InjectKey(int key_code, int value);
    bool InjectKeySequence(int key_code, uint32_t press_duration_ms = 50);
    bool InjectVolumeUp();
    bool InjectVolumeDown();
    bool InjectPowerButton();
    bool IsAvailable() const { return initialized_; }

private:
    bool TestDeviceAvailable(const char* device_path);
    bool TestInputDevice(int fd);
    bool WriteInputEvent(int key_code, int value);
    bool initialized_;
    static constexpr const char* POWER_DEVICE = "/dev/input/event0";
    static constexpr const char* VOLUME_DEVICE = "/dev/input/event1";
};
