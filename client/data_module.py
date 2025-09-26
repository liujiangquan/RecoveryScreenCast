#!/usr/bin/env python3
"""
数据获取模块 - 处理数据接收和解析
"""

import socket
import struct
import threading
import time
import logging
from typing import Optional, Dict, Any, Tuple
from PIL import Image
import numpy as np
import tkinter as tk

class DataReceiver:
    """数据接收器 - 处理从服务端接收的数据"""
    
    def __init__(self, client_instance):
        self.client = client_instance
        self.logger = logging.getLogger('RecoveryScreenClient.DataReceiver')
        
        # 数据包类型
        self.PACKET_TYPE_CONFIG = 0
        self.PACKET_TYPE_FRAME = 1
        
        # 编码格式
        self.ENCODING_RAW = 0
        self.ENCODING_RLE = 1
        
        # 连接状态
        self.socket = None
        self.running = False
        self.receive_thread = None
        
        # 数据缓存
        self.config = {}
        self.frame_count = 0
        self.last_frame_data = None
        self.last_width = 0
        self.last_height = 0
        self.last_format = 0
        
        # 帧处理
        self.last_frame_hash = None
        self.frame_skip_count = 0
        self.pending_frame = None
        
    
    def connect_to_service(self, host: str, port: int) -> bool:
        """连接到屏幕捕获服务"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(10)  # 10秒连接超时
            
            # 优化Socket设置
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024*1024)  # 1MB接收缓冲区
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024*1024)  # 1MB发送缓冲区
            self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)       # 禁用Nagle算法
            
            self.socket.connect((host, port))
            self.socket.settimeout(0.1)   # 100毫秒接收超时，提高响应性
            
            self.logger.info(f"成功连接到 {host}:{port}")
            return True
        except Exception as e:
            self.logger.error(f"连接服务失败: {e}")
            if self.socket:
                self.socket.close()
                self.socket = None
            return False
    
    def disconnect(self):
        """断开连接"""
        self.running = False
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
            self.socket = None
        
        if self.receive_thread and self.receive_thread.is_alive():
            self.receive_thread.join(timeout=2)
    
    def start_receiving(self):
        """开始接收数据"""
        if self.running or not self.socket:
            return
        
        self.running = True
        self.receive_thread = threading.Thread(target=self.receive_data_loop, daemon=True)
        self.receive_thread.start()
        self.logger.info("开始接收数据")
    
    def stop_receiving(self):
        """停止接收数据"""
        self.running = False
        if self.receive_thread and self.receive_thread.is_alive():
            self.receive_thread.join(timeout=2)
        self.logger.info("停止接收数据")
    
    def receive_data_loop(self) -> None:
        """数据接收循环"""
        buffer = b''
        
        while self.running and self.socket:
            try:
                if not self.socket:
                    self.logger.warning("Socket连接已关闭")
                    break
                
                # 检查设备是否仍然连接（减少检查频率）
                if hasattr(self.client, 'device_serial') and self.client.device_serial:
                    if hasattr(self.client, 'available_devices') and self.client.device_serial not in self.client.available_devices:
                        # 延迟确认设备断开，避免误判
                        time.sleep(1)
                        if hasattr(self.client, 'available_devices') and self.client.device_serial not in self.client.available_devices:
                            self.logger.warning(f"设备 {self.client.device_serial} 已断开，停止数据接收")
                            break
                
                if len(buffer) < 32:
                    try:
                        # 增加接收缓冲区大小，提高接收效率
                        chunk = self.socket.recv(65536)  # 64KB缓冲区
                        if not chunk:
                            self.logger.warning("服务端连接已断开")
                            break
                        buffer += chunk
                    except socket.timeout:
                        # 超时是正常的，继续循环
                        continue
                    except (ConnectionError, OSError) as e:
                        self.logger.error(f"Socket接收数据错误: {e}")
                        break
                    continue
                
                header = self.parse_packet_header(buffer[:32])
                if not header:
                    # 减少调试日志频率
                    if self.frame_count % 100 == 0:
                        self.logger.debug(f"包头解析失败，缓冲区前32字节: {buffer[:32].hex()}")
                    magic_pos = buffer.find(b'RCRS', 1)
                    if magic_pos > 0:
                        if self.frame_count % 100 == 0:
                            self.logger.debug(f"找到RCRS魔数在位置: {magic_pos}")
                        buffer = buffer[magic_pos:]
                        continue
                    else:
                        if self.frame_count % 100 == 0:
                            self.logger.debug("未找到RCRS魔数，丢弃第一个字节")
                        buffer = buffer[1:]
                        continue
                
                packet_size = header['payload_size'] + 32
                if len(buffer) < packet_size:
                    try:
                        # 增加接收缓冲区大小，提高接收效率
                        chunk = self.socket.recv(65536)  # 64KB缓冲区
                        if not chunk:
                            self.logger.warning("服务端连接已断开")
                            break
                        buffer += chunk
                    except socket.timeout:
                        # 超时是正常的，继续循环
                        continue
                    except (ConnectionError, OSError) as e:
                        self.logger.error(f"Socket接收数据错误: {e}")
                        break
                    continue
                
                packet_data = buffer[32:packet_size]
                buffer = buffer[packet_size:]
                
                # 处理数据包 - 减少日志频率
                if self.frame_count % 50 == 0:
                    self.logger.info(f"收到数据包: 类型={header['packet_type']}, 载荷大小={header['payload_size']}, 序列号={header['sequence_id']}")
                
                if header['packet_type'] == self.PACKET_TYPE_CONFIG:
                    if self.frame_count % 50 == 0:
                        self.logger.info("收到配置数据包")
                    self.config.update(self.parse_config_packet(packet_data))
                elif header['packet_type'] == self.PACKET_TYPE_FRAME:
                    if self.frame_count % 50 == 0:
                        self.logger.info("收到帧数据包")
                    frame = self.parse_frame_packet(packet_data)
                    if frame:
                        if self.frame_count % 50 == 0:
                            self.logger.info(f"帧数据包解析成功: {frame['width']}x{frame['height']}, 格式={frame['format']}")
                        self.process_frame_data(frame, header)
                    else:
                        if self.frame_count % 100 == 0:
                            self.logger.warning("帧数据包解析失败")
                else:
                    if self.frame_count % 100 == 0:
                        self.logger.warning(f"未知数据包类型: {header['packet_type']}")
                
            except socket.timeout:
                if self.running:
                    self.logger.debug("超时，继续等待数据...")
                continue
            except ConnectionError as e:
                self.logger.warning(f"连接错误: {e}")
                break
            except Exception as e:
                self.logger.error(f"接收数据错误: {e}")
                break
        
        self.logger.info("数据接收循环结束")
    
    def parse_packet_header(self, data: bytes) -> Optional[Dict[str, Any]]:
        """解析数据包头"""
        try:
            if len(data) < 32:
                return None
            
            # 解析包头结构
            magic, version, packet_type, payload_size, timestamp, sequence_id, checksum = struct.unpack('<IIIIQII', data[:32])
            
            # 验证魔数
            if magic != 0x52435253:  # "RCRS"
                return None
            
            return {
                'magic': magic,
                'version': version,
                'packet_type': packet_type,
                'payload_size': payload_size,
                'timestamp': timestamp,
                'sequence_id': sequence_id,
                'checksum': checksum
            }
        except Exception as e:
            self.logger.error(f"解析包头失败: {e}")
            return None
    
    def parse_config_packet(self, data: bytes) -> Dict[str, Any]:
        """解析配置数据包"""
        try:
            config = {}
            # 这里可以根据实际协议解析配置数据
            # 暂时返回空配置
            return config
        except Exception as e:
            self.logger.error(f"解析配置数据包失败: {e}")
            return {}
    
    def parse_frame_packet(self, data: bytes) -> Optional[Dict[str, Any]]:
        """解析帧数据包"""
        try:
            if len(data) < 16:
                return None
            
            # 解析帧头（从第32字节开始，16字节帧头）
            frame_header = data[:16]
            width, height, format_type, encoding = struct.unpack('<IIII', frame_header)
            frame_data = data[16:]
            
            return {
                'width': width,
                'height': height,
                'format': format_type,
                'encoding': encoding,
                'data': frame_data
            }
        except Exception as e:
            self.logger.error(f"解析帧数据包失败: {e}")
            return None
    
    def process_frame_data(self, frame: Dict[str, Any], header: Dict[str, Any]) -> None:
        """处理帧数据（仅实时显示，不保存）"""
        # 减少调试日志，只在每100帧记录一次
        if self.frame_count % 100 == 0:
            self.logger.debug(f"处理帧数据: {frame['width']}x{frame['height']}, 格式: {frame['format']}, 数据大小: {len(frame['data'])}")
        
        # 保存帧数据用于实时显示
        self.last_frame_data = frame['data']
        self.last_width = frame['width']
        self.last_height = frame['height']
        self.last_format = frame['format']
        
        # 实时显示帧数据
        if hasattr(self.client, 'realtime_display') and self.client.realtime_display:
            self.display_frame(frame['data'], frame['width'], frame['height'], frame['format'])
        
        # 注意：帧计数在display_frame方法中已经处理，这里不需要重复计数
    
    def display_frame(self, frame_data: bytes, width: int, height: int, format_type: int):
        """显示帧数据 - 直接调用方式，参考原始版本"""
        if not hasattr(self.client, 'realtime_display') or not self.client.realtime_display:
            return
        
        try:
            # 解析图像数据
            image = self._parse_frame_data(frame_data, width, height, format_type)
            if image:
                # 直接访问video_display，跳过ui_manager中间层
                if hasattr(self.client, 'video_display') and self.client.video_display:
                    # 添加到视频显示组件
                    self.client.video_display.add_frame(image)
                    
                    # 更新状态
                    self.frame_count += 1
                    
                    # 使用after_idle在主线程中更新状态变量，每帧都更新
                    if hasattr(self.client, 'root') and self.client.root:
                        def update_status():
                            if hasattr(self.client, 'status_var') and self.client.status_var:
                                self.client.status_var.set(f"帧 #{self.frame_count} - {time.strftime('%H:%M:%S')}")
                            if hasattr(self.client, 'frame_count_var') and self.client.frame_count_var:
                                self.client.frame_count_var.set(f"帧数: {self.frame_count}")
                        self.client.root.after_idle(update_status)
                else:
                    if self.frame_count % 100 == 0:  # 减少警告频率
                        self.logger.warning("视频显示组件不可用")
            else:
                if self.frame_count % 100 == 0:  # 减少警告频率
                    self.logger.warning("图像解析失败")
                
        except Exception as e:
            self.logger.error(f"显示帧数据失败: {e}")
            import traceback
            self.logger.error(traceback.format_exc())
    
    
    def _parse_frame_data(self, frame_data: bytes, width: int, height: int, format_type: int) -> Optional[Image.Image]:
        """解析帧数据"""
        try:
            # 减少调试日志
            if self.frame_count % 100 == 0:
                self.logger.debug(f"解析帧数据: 格式={format_type}, 数据大小={len(frame_data)}, 尺寸={width}x{height}")
            
            if format_type == 1:  # RGBA
                return self._parse_rgba_data(frame_data, width, height)
            elif format_type == 2:  # RGB
                return self._parse_rgb_data(frame_data, width, height)
            else:
                # 自动检测
                bytes_per_pixel = len(frame_data) // (width * height)
                if bytes_per_pixel == 4:
                    return self._parse_rgba_data(frame_data, width, height)
                elif bytes_per_pixel == 3:
                    return self._parse_rgb_data(frame_data, width, height)
                else:
                    if self.frame_count % 100 == 0:  # 减少警告频率
                        self.logger.warning(f"无法识别的像素格式: {bytes_per_pixel} 字节/像素")
                    return None
        except Exception as e:
            self.logger.error(f"解析帧数据失败: {e}")
            return None
    
    def _parse_rgba_data(self, data: bytes, width: int, height: int) -> Optional[Image.Image]:
        """解析RGBA数据"""
        try:
            expected_size = width * height * 4
            
            if len(data) == expected_size:
                pixels = np.frombuffer(data, dtype=np.uint8)
                pixels = pixels.reshape((height, width, 4))
                rgb_pixels = pixels[:, :, :3]
                return Image.fromarray(rgb_pixels)
            else:
                # 处理行填充
                line_length = len(data) // height
                pixels = np.zeros((height, width, 3), dtype=np.uint8)
                
                for y in range(height):
                    line_start = y * line_length
                    line_data = data[line_start:line_start + width * 4]
                    if len(line_data) == width * 4:
                        line_pixels = np.frombuffer(line_data, dtype=np.uint8)
                        line_pixels = line_pixels.reshape(width, 4)
                        pixels[y] = line_pixels[:, :3]
                
                return Image.fromarray(pixels)
        except Exception as e:
            self.logger.error(f"RGBA解析失败: {e}")
            return None
    
    def _parse_rgb_data(self, data: bytes, width: int, height: int) -> Optional[Image.Image]:
        """解析RGB数据"""
        try:
            expected_size = width * height * 3
            
            if len(data) == expected_size:
                pixels = np.frombuffer(data, dtype=np.uint8)
                pixels = pixels.reshape((height, width, 3))
                return Image.fromarray(pixels)
            else:
                # 处理行填充
                line_length = len(data) // height
                pixels = np.zeros((height, width, 3), dtype=np.uint8)
                
                for y in range(height):
                    line_start = y * line_length
                    line_data = data[line_start:line_start + width * 3]
                    if len(line_data) == width * 3:
                        line_pixels = np.frombuffer(line_data, dtype=np.uint8)
                        line_pixels = line_pixels.reshape(width, 3)
                        pixels[y] = line_pixels
                
                return Image.fromarray(pixels)
        except Exception as e:
            self.logger.error(f"RGB解析失败: {e}")
            return None
    
    def clear_frame_data(self):
        """清空帧数据信息"""
        try:
            # 重置帧计数
            self.frame_count = 0
            
            # 清空帧数据缓存
            self.last_frame_data = None
            self.last_width = 0
            self.last_height = 0
            self.last_format = 0
            
            # 清空帧哈希和跳过计数
            self.last_frame_hash = None
            self.frame_skip_count = 0
            self.pending_frame = None
            
            # 清空配置信息
            self.config = {}
            
            self.logger.info("帧数据信息已清空")
            
        except Exception as e:
            self.logger.error(f"清空帧数据时出错: {e}")
    
    def send_key_command(self, command: str) -> bool:
        """发送按键命令"""
        try:
            if not self.socket:
                self.logger.warning("Socket未连接，无法发送命令")
                return False
            
            # 发送按键命令
            cmd_data = f"KEY_COMMAND:{command}\n".encode('utf-8')
            self.socket.send(cmd_data)
            self.logger.info(f"发送按键命令: {command}")
            return True
            
        except Exception as e:
            self.logger.error(f"发送按键命令失败: {e}")
            return False
