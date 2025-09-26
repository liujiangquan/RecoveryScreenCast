#!/usr/bin/env python3
"""
设备监控模块 - 处理ADB设备监听和管理
"""

import subprocess
import threading
import time
import logging
import sys
from typing import Dict, Set, Optional, Callable

# Windows subprocess creation flags
if sys.platform == 'win32':
    CREATE_NO_WINDOW = subprocess.CREATE_NO_WINDOW
else:
    CREATE_NO_WINDOW = 0

def is_frozen():
    """检测是否在PyInstaller打包环境中运行"""
    return getattr(sys, 'frozen', False) or hasattr(sys, '_MEIPASS')

class ADBDeviceMonitor:
    """ADB设备监听模块"""
    
    def __init__(self, callback: Optional[Callable] = None):
        self.callback = callback
        self.devices = {}
        self.monitoring = False
        self.monitor_thread = None
        self.last_device_list = set()
        self.logger = logging.getLogger('RecoveryScreenClient.ADBMonitor')
        
    def start_monitoring(self):
        """开始监听设备"""
        if self.monitoring:
            return
        
        self.monitoring = True
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()
        self.logger.info("设备监听已启动")
    
    def stop_monitoring(self):
        """停止监听设备"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=1)
    
    def _monitor_loop(self):
        """设备监听循环"""
        while self.monitoring:
            try:
                current_devices = self._get_device_list()
                
                # 检查设备变化
                if current_devices != self.last_device_list:
                    self.logger.debug(f"设备列表变化: {self.last_device_list} -> {current_devices}")
                    
                    # 检查是否有设备断开
                    disconnected_devices = self.last_device_list - current_devices
                    if disconnected_devices:
                        # 延迟确认设备断开，避免误判
                        time.sleep(1)
                        # 再次检查设备状态
                        recheck_devices = self._get_device_list()
                        if not disconnected_devices.intersection(recheck_devices):
                            self.logger.info(f"确认设备断开: {disconnected_devices}")
                            # 清理断开设备的信息
                            for device_id in disconnected_devices:
                                if device_id in self.devices:
                                    del self.devices[device_id]
                        else:
                            self.logger.debug(f"设备断开误判，忽略: {disconnected_devices}")
                            disconnected_devices = set()
                    
                    # 检查是否有新设备连接
                    new_devices = current_devices - self.last_device_list
                    if new_devices:
                        # 延迟确认设备连接，避免误判
                        time.sleep(1)
                        # 再次检查设备状态
                        recheck_devices = self._get_device_list()
                        confirmed_new_devices = new_devices.intersection(recheck_devices)
                        if confirmed_new_devices:
                            self.logger.info(f"确认新设备连接: {confirmed_new_devices}")
                            new_devices = confirmed_new_devices
                        else:
                            self.logger.debug(f"设备连接误判，忽略: {new_devices}")
                            new_devices = set()
                    
                    if disconnected_devices or new_devices:
                        self.last_device_list = current_devices
                        
                        # 获取设备详细信息
                        self._get_device_details(current_devices)
                        
                        if self.callback:
                            self.callback(self.devices, disconnected_devices, new_devices)
                else:
                    # 设备列表没有变化，但需要检查设备状态是否发生变化
                    if current_devices:
                        # 检查现有设备的状态是否发生变化
                        status_changed = False
                        for device_id in current_devices:
                            if device_id in self.devices:
                                # 获取当前设备状态
                                current_status = self._get_device_status(device_id)
                                if current_status != self.devices[device_id].get('status', ''):
                                    self.logger.info(f"设备 {device_id} 状态变化: {self.devices[device_id].get('status', '')} -> {current_status}")
                                    status_changed = True
                                    # 更新设备状态
                                    self.devices[device_id]['status'] = current_status
                        
                        if status_changed:
                            # 设备状态发生变化，更新设备详细信息并通知回调
                            self._get_device_details(current_devices)
                            if self.callback:
                                self.callback(self.devices, set(), set())  # 没有设备断开或连接，但状态变化
                        else:
                            # 设备状态无变化
                            if len(current_devices) == 0:
                                self.logger.debug("当前无设备连接")
                            else:
                                self.logger.debug(f"设备状态无变化，当前设备数量: {len(current_devices)}")
                    else:
                        self.logger.debug("当前无设备连接")
                
                time.sleep(1)  # 每1秒检查一次，提高响应速度
                
            except Exception as e:
                self.logger.error(f"设备监听错误: {e}")
                time.sleep(15)  # 出错时等待更长时间
    
    def _get_device_list(self) -> set:
        """获取设备列表"""
        try:
            self.logger.debug("正在检查ADB设备...")
            # 在打包环境中使用静默模式
            if is_frozen():
                result = subprocess.run(['adb', 'devices'], 
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, 
                                      text=True, timeout=10, 
                                      encoding='utf-8', errors='ignore',
                                      creationflags=CREATE_NO_WINDOW)
            else:
                result = subprocess.run(['adb', 'devices'], 
                                      capture_output=True, text=True, timeout=10, 
                                      encoding='utf-8', errors='ignore',
                                      creationflags=CREATE_NO_WINDOW)
            
            self.logger.debug(f"ADB命令返回码: {result.returncode}")
            self.logger.debug(f"ADB输出: {result.stdout}")
            if result.stderr:
                self.logger.warning(f"ADB错误: {result.stderr}")
            
            if result.returncode == 0:
                devices = set()
                for line in result.stdout.split('\n'):
                    self.logger.debug(f"处理行: {line}")
                    # 修改检测逻辑：支持 device、recovery、sideload 等状态
                    if ('device' in line or 'recovery' in line or 'sideload' in line) and 'List' not in line and line.strip():
                        parts = line.strip().split('\t')
                        if len(parts) >= 2:
                            device_id = parts[0].strip()
                            device_status = parts[1].strip()
                            if device_id and device_id != 'List':
                                devices.add(device_id)
                                self.logger.debug(f"找到设备: {device_id} (状态: {device_status})")
                
                self.logger.debug(f"检测到 {len(devices)} 个设备")
                return devices
            else:
                self.logger.error(f"ADB命令执行失败，返回码: {result.returncode}")
                
        except subprocess.TimeoutExpired:
            self.logger.error("ADB命令执行超时")
        except FileNotFoundError:
            self.logger.error("ADB命令未找到，请确保ADB已安装并在PATH中")
        except Exception as e:
            self.logger.error(f"获取设备列表失败: {e}")
        
        return set()
    
    def _get_device_details(self, device_list: set):
        """获取设备详细信息"""
        for device_id in device_list:
            try:
                self.logger.debug(f"获取设备 {device_id} 的详细信息...")
                
                # 获取设备型号
                model = self._get_device_property(device_id, 'ro.product.model')
                if not model:
                    model = device_id
                
                # 获取设备品牌
                brand = self._get_device_property(device_id, 'ro.product.brand')
                if not brand:
                    brand = model
                
                # 获取Android版本
                version = self._get_device_property(device_id, 'ro.build.version.release')
                if not version:
                    version = "未知"
                
                # 获取设备状态
                status = self._get_device_status(device_id)
                
                # 创建显示名称
                display_name = f"{brand} {model} ({device_id[:8]}...)"
                
                self.devices[device_id] = {
                    'sn': device_id,
                    'model': model,
                    'brand': brand,
                    'version': version,
                    'status': status,
                    'display_name': display_name
                }
                
                self.logger.info(f"设备信息: {brand} {model} - {status}")
                
            except Exception as e:
                self.logger.error(f"获取设备 {device_id} 信息失败: {e}")
                self.devices[device_id] = {
                    'sn': device_id,
                    'model': device_id,
                    'brand': '未知',
                    'version': '未知',
                    'status': '未知',
                    'display_name': f"未知设备 ({device_id[:8]}...)"
                }
    
    def _get_device_property(self, device_id: str, property_name: str) -> str:
        """获取设备属性"""
        try:
            cmd = ['adb', '-s', device_id, 'shell', 'getprop', property_name]
            if is_frozen():
                result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, timeout=5, encoding='utf-8', errors='ignore',
                                      creationflags=CREATE_NO_WINDOW)
            else:
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=5,
                                      encoding='utf-8', errors='ignore',
                                      creationflags=CREATE_NO_WINDOW)
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception as e:
            self.logger.error(f"获取设备属性失败: {e}")
        return ""
    
    def _get_device_status(self, device_id: str) -> str:
        """获取设备状态"""
        try:
            # 首先检查设备是否在recovery模式
            cmd = ['adb', '-s', device_id, 'shell', 'getprop', 'ro.build.type']
            if is_frozen():
                result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, timeout=3, encoding='utf-8', errors='ignore',
                                      creationflags=CREATE_NO_WINDOW)
            else:
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=3,
                                      encoding='utf-8', errors='ignore',
                                      creationflags=CREATE_NO_WINDOW)
            if result.returncode == 0:
                build_type = result.stdout.strip()
                if 'eng' in build_type or 'userdebug' in build_type:
                    return "已连接 (Recovery模式)"
                else:
                    return "已连接"
            
            # 如果上面的命令失败，尝试简单的echo命令
            cmd = ['adb', '-s', device_id, 'shell', 'echo', 'connected']
            if is_frozen():
                result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, timeout=3, encoding='utf-8', errors='ignore',
                                      creationflags=CREATE_NO_WINDOW)
            else:
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=3,
                                      encoding='utf-8', errors='ignore',
                                      creationflags=CREATE_NO_WINDOW)
            if result.returncode == 0:
                return "已连接"
        except Exception:
            pass
        return "未连接"
    
    def get_devices(self) -> Dict[str, Dict[str, str]]:
        """获取当前设备列表"""
        return self.devices.copy()


class DeviceManager:
    """设备管理器 - 管理设备连接和状态"""
    
    def __init__(self, client_instance):
        self.client = client_instance
        self.logger = logging.getLogger('RecoveryScreenClient.DeviceManager')
        self.device_serial = None
        self.connection_attempted = False
        self.connection_monitor_timer = None
        
    def check_adb(self) -> bool:
        """检查ADB是否可用"""
        try:
            if is_frozen():
                subprocess.run(['adb', 'version'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
                              creationflags=CREATE_NO_WINDOW)
            else:
                subprocess.run(['adb', 'version'], capture_output=True, check=True,
                              creationflags=CREATE_NO_WINDOW)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False
    
    def setup_adb_forward(self, device_serial: str, port: int) -> bool:
        """设置ADB端口转发"""
        cmd = ['adb']
        if device_serial:
            cmd.extend(['-s', device_serial])
        cmd.extend(['forward', f'tcp:{port}', f'tcp:{port}'])
        
        try:
            if is_frozen():
                result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, check=True,
                                      creationflags=CREATE_NO_WINDOW)
            else:
                result = subprocess.run(cmd, capture_output=True, text=True, check=True,
                                      creationflags=CREATE_NO_WINDOW)
            self.logger.info(f"ADB端口转发设置成功: tcp:{port} -> tcp:{port}")
            return True
        except subprocess.CalledProcessError as e:
            self.logger.error(f"ADB端口转发设置失败: {e}")
            return False
    
    def check_device(self, device_serial: str) -> bool:
        """检查设备连接"""
        cmd = ['adb']
        if device_serial:
            cmd.extend(['-s', device_serial])
        cmd.extend(['devices'])
        
        try:
            if is_frozen():
                result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, check=True,
                                      creationflags=CREATE_NO_WINDOW)
            else:
                result = subprocess.run(cmd, capture_output=True, text=True, check=True,
                                      creationflags=CREATE_NO_WINDOW)
            return 'device' in result.stdout
        except subprocess.CalledProcessError:
            return False
