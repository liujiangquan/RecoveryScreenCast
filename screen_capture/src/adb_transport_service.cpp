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

#include "../include/adb_transport_service.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <arpa/inet.h>
#include <pthread.h>
#include <chrono>
#include <algorithm>
#include <sstream>

#include "minui/minui.h"

AdbTransportService::~AdbTransportService() {
    StopService();
}

bool AdbTransportService::StartService(const ServiceConfig& config) {
    if (running_.load()) {
        return false;
    }
    
    config_ = config;
    
    server_socket_ = socket(AF_INET, SOCK_STREAM, 0);
    if (server_socket_ == -1) {
        printf("Failed to create server socket: %s\n", strerror(errno));
        return false;
    }
    
    int opt = 1;
    setsockopt(server_socket_, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
    setsockopt(server_socket_, SOL_SOCKET, SO_KEEPALIVE, &opt, sizeof(opt));
    
    struct sockaddr_in server_addr;
    memset(&server_addr, 0, sizeof(server_addr));
    server_addr.sin_family = AF_INET;
    server_addr.sin_addr.s_addr = INADDR_ANY;
    server_addr.sin_port = htons(config_.listen_port);
    
    if (bind(server_socket_, (struct sockaddr*)&server_addr, sizeof(server_addr)) == -1) {
        printf("Failed to bind socket to port %d: %s\n", config_.listen_port, strerror(errno));
        close(server_socket_);
        server_socket_ = -1;
        return false;
    }
    
    if (listen(server_socket_, 5) == -1) {
        printf("Failed to listen on socket: %s\n", strerror(errno));
        close(server_socket_);
        server_socket_ = -1;
        return false;
    }
    
    running_ = true;
    
    accept_thread_ = std::thread(&AdbTransportService::AcceptConnections, this);
    
    
    return true;
}

bool AdbTransportService::StopService() {
    if (!running_.load()) {
        return true;
    }
    
    running_ = false;
    connection_active_ = false;
    
    if (server_socket_ != -1) {
        close(server_socket_);
        server_socket_ = -1;
    }
    
    if (accept_thread_.joinable()) {
        accept_thread_.join();
    }
    
    std::lock_guard<std::mutex> lock(clients_mutex_);
    for (int client_socket : connected_clients_) {
        close(client_socket);
    }
    connected_clients_.clear();
    
    return true;
}

void AdbTransportService::SetClientCallback(std::function<void()> callback) {
    client_callback_ = callback;
}

void AdbTransportService::SetKeyCommandCallback(std::function<void(KeyType)> callback) {
    key_command_callback_ = callback;
}

void AdbTransportService::AcceptConnections() {
    
    while (running_.load()) {
        struct sockaddr_in client_addr;
        socklen_t client_len = sizeof(client_addr);
        
        int client_socket = accept(server_socket_, (struct sockaddr*)&client_addr, &client_len);
        if (client_socket == -1) {
            if (running_.load()) {
                printf("Accept failed: %s\n", strerror(errno));
            }
            continue;
        }
        
        printf("Client connected from %s:%d\n", 
               inet_ntoa(client_addr.sin_addr), 
               ntohs(client_addr.sin_port));
        
        int opt = 1;
        setsockopt(client_socket, SOL_SOCKET, SO_KEEPALIVE, &opt, sizeof(opt));
        setsockopt(client_socket, IPPROTO_TCP, TCP_NODELAY, &opt, sizeof(opt));
        
        {
            std::lock_guard<std::mutex> lock(clients_mutex_);
            connected_clients_.push_back(client_socket);
        }
        
        connection_active_ = true;
        
        SendWelcomeMessage(client_socket);
        
        std::thread client_thread(&AdbTransportService::HandleClient, this, client_socket, client_addr);
        client_thread.detach();
        
        if (client_callback_) {
            client_callback_();
        }
        
        printf("Client setup completed, ready to send screen data\n");
    }
}

void AdbTransportService::SendWelcomeMessage(int client_socket) {
    char info[128];
    snprintf(info, sizeof(info), "SCREEN_INFO:%dx%d:%d:%d\n", 
             gr_fb_width(), gr_fb_height(), 
             static_cast<int>(gr_pixel_format()), 
             gr_fb_width() * 4);
    
    if (send(client_socket, info, strlen(info), MSG_NOSIGNAL) != (ssize_t)strlen(info)) {
        printf("Failed to send screen info: %s\n", strerror(errno));
        return;
    }
    
    printf("Sent screen info to client: %dx%d\n", gr_fb_width(), gr_fb_height());
}

void AdbTransportService::SendFrame(const ImageEncoder::EncodedFrame& frame) {
    if (!running_.load() || !connection_active_.load()) {
        return;
    }
    
    std::lock_guard<std::mutex> lock(clients_mutex_);
    
    FramePacket packet;
    packet.header.magic = 0x52435253;
    packet.header.version = 1;
    packet.header.packet_type = 1;
    packet.header.payload_size = sizeof(FramePacket) - sizeof(PacketHeader) + frame.data.size();
    packet.header.timestamp = frame.timestamp;
    packet.header.sequence_id = GetNextSequenceId();
    packet.header.checksum = 0;
    
    packet.width = frame.width;
    packet.height = frame.height;
    packet.format = static_cast<uint32_t>(PixelFormat::RGBA);
    packet.encoding = static_cast<uint32_t>(frame.type);
    
    auto it = connected_clients_.begin();
    while (it != connected_clients_.end()) {
        int client_socket = *it;
        
        // send header
        bool success = SendDataToClient(client_socket, &packet, sizeof(packet));
        
        // send frame data
        if (success) {
            success = SendDataToClient(client_socket, frame.data.data(), frame.data.size());
        }
        
        if (!success) {
            printf("Client disconnected, removing from list\n");
            close(client_socket);
            it = connected_clients_.erase(it);
        } else {
            ++it;
        }
    }
    
    // if no client connected, update connection status
    if (connected_clients_.empty()) {
        connection_active_ = false;
    }
}

bool AdbTransportService::SendDataToClient(int client_socket, const void* data, size_t size) {
    const uint8_t* ptr = static_cast<const uint8_t*>(data);
    size_t sent = 0;
    
    while (sent < size && running_.load()) {
        ssize_t result = send(client_socket, ptr + sent, size - sent, MSG_NOSIGNAL);
        if (result == -1) {
            if (errno == EAGAIN || errno == EWOULDBLOCK) {
                // temporarily not writable, retry later
                std::this_thread::sleep_for(std::chrono::milliseconds(1));
                continue;
            } else {
                printf("Send failed: %s\n", strerror(errno));
                return false;
            }
        } else if (result == 0) {
            printf("Client disconnected\n");
            return false;
        }
        sent += result;
    }
    
    return sent == size;
}

uint32_t AdbTransportService::GetNextSequenceId() {
    return sequence_id_.fetch_add(1);
}

uint64_t AdbTransportService::GetCurrentTimestamp() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now().time_since_epoch()
    ).count();
}

void AdbTransportService::HandleClient(int client_socket, struct sockaddr_in client_addr) {
    printf("Handling client from %s:%d\n", 
           inet_ntoa(client_addr.sin_addr), 
           ntohs(client_addr.sin_port));
    
    char buffer[1024];
    std::string command_buffer;
    
    while (running_.load()) {
        ssize_t bytes_received = recv(client_socket, buffer, sizeof(buffer) - 1, 0);
        if (bytes_received <= 0) {
            if (bytes_received == 0) {
                printf("Client disconnected\n");
            } else {
                printf("Receive error: %s\n", strerror(errno));
            }
            break;
        }
        
        buffer[bytes_received] = '\0';
        command_buffer += buffer;
        
        size_t pos = 0;
        while ((pos = command_buffer.find('\n')) != std::string::npos) {
            std::string command = command_buffer.substr(0, pos);
            command_buffer.erase(0, pos + 1);
            
            if (!command.empty()) {
                ProcessKeyCommand(command);
            }
        }
    }
    
    {
        std::lock_guard<std::mutex> lock(clients_mutex_);
        auto it = std::find(connected_clients_.begin(), connected_clients_.end(), client_socket);
        if (it != connected_clients_.end()) {
            connected_clients_.erase(it);
        }
    }
    
    close(client_socket);
    printf("Client handling completed\n");
}

void AdbTransportService::ProcessKeyCommand(const std::string& command) {
    KeyType key_type = ParseKeyCommand(command);
    if (key_type != static_cast<KeyType>(-1)) {
        if (key_command_callback_) {
            key_command_callback_(key_type);
        }
    }
}

AdbTransportService::KeyType AdbTransportService::ParseKeyCommand(const std::string& command) {
    if (command.find("KEY_COMMAND:") != 0) {
        return static_cast<KeyType>(-1);
    }
    
    std::string key_name = command.substr(12);
    
    if (key_name == "up" || key_name == "VOLUME_UP") {
        return KEY_VOLUME_UP;
    } else if (key_name == "down" || key_name == "VOLUME_DOWN") {
        return KEY_VOLUME_DOWN;
    } else if (key_name == "enter" || key_name == "POWER" || key_name == "POWER_BUTTON") {
        return KEY_POWER_BUTTON;
    }
    
    return static_cast<KeyType>(-1);
}