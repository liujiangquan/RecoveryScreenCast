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
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include <sys/socket.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <arpa/inet.h>

#include "image_encoder.h"
#include "minui/minui.h"

class AdbTransportService {
public:
    struct ServiceConfig {
        uint32_t buffer_size = 1024 * 1024;  // 1MB buffer size
        uint32_t max_frame_rate = 15;        // max frame rate
        bool enable_compression = true;       // enable compression
        int listen_port = 8080;              // listen port
    };

    // data packet header format
    struct PacketHeader {
        uint32_t magic = 0x52435253;        // "RCRS" - Recovery Screen
        uint32_t version = 1;
        uint32_t packet_type;               // data packet type
        uint32_t payload_size;              // payload size
        uint64_t timestamp;
        uint32_t sequence_id;
        uint32_t checksum;
    } __attribute__((packed));

    // config data packet
    struct ConfigPacket {
        PacketHeader header;
        uint32_t display_width;
        uint32_t display_height;
        uint32_t pixel_format;
        uint32_t max_frame_rate;
    } __attribute__((packed));

    // frame packet
    struct FramePacket {
        PacketHeader header;
        uint32_t width;
        uint32_t height;
        uint32_t format;                    // pixel format
        uint32_t encoding;                  // encoding format
    } __attribute__((packed));

    // key command data packet
    struct KeyCommandPacket {
        PacketHeader header;
        uint32_t key_code;                  // key code
        uint32_t action;                    // key action (0=press, 1=release)
    } __attribute__((packed));

    // key type enum
    enum KeyType {
        KEY_VOLUME_UP = 0,
        KEY_VOLUME_DOWN = 1,
        KEY_POWER_BUTTON = 2
    };

    AdbTransportService() = default;
    ~AdbTransportService();

    bool StartService(const ServiceConfig& config);
    bool StopService();
    void SendFrame(const ImageEncoder::EncodedFrame& frame);
    void SetClientCallback(std::function<void()> callback);
    void SetKeyCommandCallback(std::function<void(KeyType)> callback);
    
    bool IsRunning() const { return running_.load(); }
    bool HasActiveConnection() const { return connection_active_.load(); }

private:
    void AcceptConnections();
    void HandleClient(int client_socket, struct sockaddr_in client_addr);
    void SendWelcomeMessage(int client_socket);
    bool SendDataToClient(int client_socket, const void* data, size_t size);
    void ProcessKeyCommand(const std::string& command);
    KeyType ParseKeyCommand(const std::string& command);
    uint32_t GetNextSequenceId();
    uint64_t GetCurrentTimestamp();

    ServiceConfig config_;
    std::atomic<bool> running_{false};
    std::atomic<bool> connection_active_{false};
    
    std::mutex clients_mutex_;
    std::vector<int> connected_clients_;
    std::function<void()> client_callback_;
    std::function<void(KeyType)> key_command_callback_;
    std::atomic<uint32_t> sequence_id_{0};
    
    int server_socket_ = -1;
    std::thread accept_thread_;
};