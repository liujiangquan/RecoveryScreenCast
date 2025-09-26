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

#include "../include/key_injector.h"

#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/time.h>
#include <dirent.h>
#include <errno.h>

KeyInjector::KeyInjector() : initialized_(false) {
}

KeyInjector::~KeyInjector() {
}

bool KeyInjector::Initialize() {
    if (initialized_) {
        return true;
    }

    bool power_available = TestDeviceAvailable(POWER_DEVICE);
    bool volume_available = TestDeviceAvailable(VOLUME_DEVICE);
    
    if (!power_available && !volume_available) {
        printf("KeyInjector: ERROR - No input devices available for key injection\n");
        return false;
    }

    initialized_ = true;
    printf("KeyInjector: Initialized successfully - Power device: %s, Volume device: %s\n", 
           power_available ? "OK" : "N/A", volume_available ? "OK" : "N/A");
    return true;
}

bool KeyInjector::TestDeviceAvailable(const char* device_path) {
    int fd = open(device_path, O_WRONLY);
    if (fd == -1) {
        return false;
    }
    
    bool available = TestInputDevice(fd);
    close(fd);
    return available;
}

bool KeyInjector::TestInputDevice(int fd) {
    struct input_event ev;
    memset(&ev, 0, sizeof(ev));
    
    gettimeofday(&ev.time, NULL);
    ev.type = EV_KEY;
    ev.code = KEY_VOLUMEUP;
    ev.value = 0;
    
    ssize_t result = write(fd, &ev, sizeof(ev));
    if (result == sizeof(ev)) {
        ev.type = EV_SYN;
        ev.code = SYN_REPORT;
        ev.value = 0;
        write(fd, &ev, sizeof(ev));
        return true;
    }
    
    return false;
}

bool KeyInjector::WriteInputEvent(int key_code, int value) {
    const char* target_device = nullptr;
    if (key_code == KEY_POWER) {
        target_device = POWER_DEVICE;
    } else if (key_code == KEY_VOLUMEUP || key_code == KEY_VOLUMEDOWN) {
        target_device = VOLUME_DEVICE;
    } else {
        printf("KeyInjector: ERROR - Unknown key code: %d\n", key_code);
        return false;
    }

    int fd = open(target_device, O_WRONLY);
    if (fd == -1) {
        printf("KeyInjector: ERROR - Cannot open target device %s: %s\n", target_device, strerror(errno));
        return false;
    }

    struct input_event ev;
    memset(&ev, 0, sizeof(ev));

    gettimeofday(&ev.time, NULL);
    ev.type = EV_KEY;
    ev.code = key_code;
    ev.value = value;
    ssize_t result = write(fd, &ev, sizeof(ev));
    if (result != sizeof(ev)) {
        printf("KeyInjector: ERROR - Failed to write key event: %s\n", strerror(errno));
        close(fd);
        return false;
    }

    ev.type = EV_SYN;
    ev.code = SYN_REPORT;
    ev.value = 0;
    write(fd, &ev, sizeof(ev));

    close(fd);
    return true;
}

bool KeyInjector::InjectKey(int key_code, int value) {
    if (!initialized_ && !Initialize()) {
        return false;
    }

    return WriteInputEvent(key_code, value);
}

bool KeyInjector::InjectKeySequence(int key_code, uint32_t press_duration_ms) {
    if (!initialized_ && !Initialize()) {
        return false;
    }

    if (!WriteInputEvent(key_code, 1)) {
        return false;
    }

    usleep(press_duration_ms * 1000);

    if (!WriteInputEvent(key_code, 0)) {
        return false;
    }

    return true;
}

bool KeyInjector::InjectVolumeUp() {
    return InjectKeySequence(KEY_VOLUMEUP, 50);
}

bool KeyInjector::InjectVolumeDown() {
    return InjectKeySequence(KEY_VOLUMEDOWN, 50);
}

bool KeyInjector::InjectPowerButton() {
    return InjectKeySequence(KEY_POWER, 50);
}
