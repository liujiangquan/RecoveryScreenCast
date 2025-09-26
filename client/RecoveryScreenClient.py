#!/usr/bin/env python3
"""
Recovery Screen Capture Client  - 模块化版本
整合UI、数据获取、设备监控、按键注入四个功能模块
"""

import sys
import os
import time
import logging
import argparse
import tkinter as tk
from typing import Optional, Dict, Any

# 导入各个功能模块
from ui_module import UIManager, VideoDisplayComponent
from device_module import ADBDeviceMonitor, DeviceManager
from data_module import DataReceiver
from keyboard_module import KeyboardController

# 立即检查并重定向控制台（在导入其他模块之前）
if getattr(sys, 'frozen', False) or hasattr(sys, '_MEIPASS'):
    import ctypes
    from ctypes import wintypes
    
    # Windows API: 完全禁用控制台
    try:
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        
        # 方法1: 隐藏现有控制台窗口
        console_window = kernel32.GetConsoleWindow()
        if console_window:
            user32.ShowWindow(console_window, 0)  # SW_HIDE = 0
        
        # 方法2: 分离控制台
        kernel32.FreeConsole()
        
        # 方法3: 重定向到NUL设备
        import os
        os.environ['PYTHONIOENCODING'] = 'utf-8'
        os.environ['PYTHONUNBUFFERED'] = '0'
        
    except:
        pass
    
    class NullWriter:
        def write(self, text):
            pass
        def flush(self):
            pass
        def isatty(self):
            return False
        def fileno(self):
            return -1
        def writable(self):
            return False
        def readable(self):
            return False
        def seekable(self):
            return False
        def close(self):
            pass
        def closed(self):
            return False
    
    # 完全重定向所有输出
    sys.stdout = NullWriter()
    sys.stderr = NullWriter()
    sys.__stdout__ = NullWriter()
    sys.__stderr__ = NullWriter()
    
    # 禁用print函数
    import builtins
    original_print = builtins.print
    def silent_print(*args, **kwargs):
        pass
    builtins.print = silent_print
    
    # 重定向os.system和subprocess
    import os
    original_system = os.system
    def silent_system(command):
        return 0
    os.system = silent_system

# 配置日志
def setup_logging(debug=False):
    """设置日志配置"""
    level = logging.DEBUG if debug else logging.INFO
    
    # 检查是否在PyInstaller打包环境中运行
    import sys
    if getattr(sys, 'frozen', False):
        # 在PyInstaller打包环境中，禁用控制台输出
        # 确保日志目录存在
        log_dir = 'D:/RecoveryScreenClient'
        os.makedirs(log_dir, exist_ok=True)
        
        logging.basicConfig(
            level=level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%H:%M:%S',
            handlers=[
                logging.FileHandler(f'{log_dir}/recovery_client.log', encoding='utf-8'),
                logging.StreamHandler(sys.stdout) if debug else logging.NullHandler()
            ]
        )
    else:
        # 正常开发环境
        logging.basicConfig(
            level=level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%H:%M:%S'
        )
    
    # 创建logger
    logger = logging.getLogger('RecoveryScreenClient')
    return logger

def is_frozen():
    """检测是否在PyInstaller打包环境中运行"""
    return getattr(sys, 'frozen', False) or hasattr(sys, '_MEIPASS')

def setup_console_redirect():
    """设置控制台重定向，防止PyInstaller打包后闪烁"""
    # 这个函数现在在模块导入时就已经执行了
    pass

class RecoveryScreenClientV2:
    """Recovery屏幕捕获客户端  - 模块化版本"""
    
    def __init__(self, device_serial: Optional[str] = None, 
                 host: str = "localhost", port: int = 8080, realtime_display: bool = True):
        self.device_serial = device_serial
        self.host = host
        self.port = port
        self.realtime_display = realtime_display
        
        # 初始化日志
        self.logger = logging.getLogger('RecoveryScreenClient.Main')
        
        # 连接状态
        self.running = False
        self.connection_attempted = False
        self.connection_monitor_timer = None
        self.connection_retry_count = 0
        
        # 设备信息
        self.available_devices = {}
        
        # 初始化各个模块
        self.ui_manager = None
        self.device_monitor = None
        self.device_manager = None
        self.data_receiver = None
        self.keyboard_controller = None
        
        # 直接访问属性，用于简化调用链
        self.video_display = None
        self.status_var = None
        self.frame_count_var = None
        
        # 根窗口
        self.root = None
        
        # 初始化模块
        self._initialize_modules()
    
    def _initialize_modules(self):
        """初始化各个功能模块"""
        try:
            # 创建设备管理器
            self.device_manager = DeviceManager(self)
            
            # 创建数据接收器
            self.data_receiver = DataReceiver(self)
            
            # 创建键盘控制器
            self.keyboard_controller = KeyboardController(self)
            
            # 创建设备监听器
            self.device_monitor = ADBDeviceMonitor(self.on_device_list_changed)
            
            self.logger.info("所有模块初始化完成")
            
        except Exception as e:
            self.logger.error(f"模块初始化失败: {e}")
    
    def on_device_list_changed(self, devices: Dict[str, Dict[str, str]], disconnected_devices: set = None, new_devices: set = None):
        """设备列表变化回调"""
        if disconnected_devices is None:
            disconnected_devices = set()
        if new_devices is None:
            new_devices = set()
        
        # 检查当前连接的设备是否断开
        if self.device_serial and self.device_serial in disconnected_devices:
            self.logger.warning(f"当前连接的设备 {self.device_serial} 已断开")
            self._handle_device_disconnect()
        
        # 检查设备状态是否发生变化（即使设备列表没有变化）
        status_changed = False
        if hasattr(self, 'available_devices') and self.available_devices:
            for device_id, device_info in devices.items():
                if device_id in self.available_devices:
                    old_status = self.available_devices[device_id].get('status', '')
                    new_status = device_info.get('status', '')
                    if old_status != new_status:
                        self.logger.info(f"设备 {device_id} 状态变化: {old_status} -> {new_status}")
                        status_changed = True
        
        self.available_devices = devices
        
        if not self.realtime_display:
            return
        
        # 更新设备列表显示
        self.logger.debug(f"准备更新设备列表，设备数量: {len(devices)}")
        if self.ui_manager:
            self.ui_manager.update_device_list_display(devices)
        
        # 处理设备断开
        if disconnected_devices:
            self.root.after(0, lambda: self._handle_disconnected_devices(disconnected_devices))
        
        # 处理新设备连接
        if new_devices:
            self.root.after(0, lambda: self._handle_new_devices(new_devices))
        
        # 处理设备状态变化
        if status_changed and not disconnected_devices and not new_devices:
            self.logger.info("设备状态发生变化，更新UI显示")
            if self.ui_manager:
                self.ui_manager.update_device_list_display(devices)
    
    def _handle_device_disconnect(self):
        """处理当前连接设备的断开"""
        try:
            self.logger.info("处理设备断开...")
            
            # 停止连接监控
            self.stop_connection_monitor()
            
            # 停止数据接收
            self.running = False
            if self.data_receiver:
                self.data_receiver.stop_receiving()
            
            # 关闭Socket连接
            if self.data_receiver and self.data_receiver.socket:
                try:
                    self.data_receiver.socket.close()
                except:
                    pass
                self.data_receiver.socket = None
            
            # 清理设备信息
            self.device_serial = None
            self.connection_attempted = False
            
            # 清空帧数据信息
            if self.data_receiver:
                self.data_receiver.clear_frame_data()
            
            # 更新UI状态
            if self.realtime_display and self.ui_manager:
                self.root.after(0, self._update_ui_on_disconnect)
            
            # 清空视频显示
            if self.ui_manager and self.ui_manager.video_display:
                # 重置帧计数
                self.ui_manager.video_display.frame_count = 0
                self.ui_manager.video_display.dropped_frames = 0
            
            # 重置重试计数
            self.connection_retry_count = 0
            
            # 强制更新设备列表显示，确保UI同步
            if self.ui_manager:
                self.root.after(0, lambda: self.ui_manager.update_device_list_display(self.available_devices))
            
            self.logger.info("设备断开处理完成")
            
        except Exception as e:
            self.logger.error(f"处理设备断开时出错: {e}")
    
    def _update_ui_on_disconnect(self):
        """设备断开时更新UI"""
        try:
            if self.ui_manager:
                # 更新连接状态
                self.ui_manager.connection_status.config(text="设备已断开", foreground="red")
                self.ui_manager.connect_btn.config(text="连接", command=self.connect_to_device)
                
                # 更新状态信息
                self.ui_manager.status_var.set("设备已断开连接")
                self.ui_manager.frame_count_var.set("帧数: 0")
                self.ui_manager.info_label.config(text="设备已断开，等待重新连接...")
            
        except Exception as e:
            self.logger.error(f"更新UI时出错: {e}")
    
    def _handle_disconnected_devices(self, disconnected_devices: set):
        """处理断开的设备"""
        try:
            self.logger.info(f"处理断开设备: {disconnected_devices}")
            
            # 更新状态信息
            if len(disconnected_devices) == 1:
                device_id = list(disconnected_devices)[0]
                if self.ui_manager:
                    self.ui_manager.status_var.set(f"设备 {device_id} 已断开")
            else:
                if self.ui_manager:
                    self.ui_manager.status_var.set(f"{len(disconnected_devices)} 个设备已断开")
            
        except Exception as e:
            self.logger.error(f"处理断开设备时出错: {e}")
    
    def _handle_new_devices(self, new_devices: set):
        """处理新连接的设备"""
        try:
            self.logger.info(f"处理新设备: {new_devices}")
            
            # 更新状态信息
            if len(new_devices) == 1:
                device_id = list(new_devices)[0]
                if self.ui_manager:
                    self.ui_manager.status_var.set(f"检测到新设备: {device_id}")
            else:
                if self.ui_manager:
                    self.ui_manager.status_var.set(f"检测到 {len(new_devices)} 个新设备")
            
            # 设备连接策略：
            # 1. 如果只有一个设备且当前没有连接，自动连接
            # 2. 如果有多个设备，不自动连接，让用户手动选择
            if len(new_devices) == 1 and not self.device_serial:
                device_id = list(new_devices)[0]
                self.logger.info(f"检测到单个设备，自动连接: {device_id}")
                # 延迟1秒后自动连接，让设备稳定
                self.root.after(1000, lambda: self.auto_connect_device(device_id))
            elif len(new_devices) > 1:
                self.logger.info(f"检测到多个设备，请手动选择连接")
                if self.ui_manager:
                    self.ui_manager.status_var.set(f"检测到 {len(new_devices)} 个设备，请选择要连接的设备")
            
        except Exception as e:
            self.logger.error(f"处理新设备时出错: {e}")
    
    def auto_connect_device(self, device_id: str):
        """自动连接设备"""
        try:
            if self.device_serial:
                return  # 已有连接设备
            
            self.logger.info(f"开始自动连接设备: {device_id}")
            self.device_serial = device_id
            
            # 直接执行连接逻辑，不依赖UI选择
            self._connect_device_direct(device_id)
            
        except Exception as e:
            self.logger.error(f"自动连接设备失败: {e}")
    
    def _connect_device_direct(self, device_id: str):
        """直接连接设备（不依赖UI选择）"""
        try:
            if device_id not in self.available_devices:
                self.logger.error(f"设备 {device_id} 不在可用设备列表中")
                return
            
            device_info = self.available_devices[device_id]
            
            # 检查设备状态
            if '已连接' not in device_info['status']:
                self.logger.warning(f"设备 {device_id} 状态异常: {device_info['status']}")
                return
            
            # 更新UI状态
            if self.ui_manager:
                self.ui_manager.connection_status.config(text="正在连接...", foreground="orange")
                self.ui_manager.status_var.set(f"正在连接设备 {device_id}...")
            
            # 在后台线程中执行连接
            def connect_thread():
                try:
                    # 设置ADB端口转发
                    if not self.device_manager.setup_adb_forward(device_id, self.port):
                        self.root.after(0, lambda: self.ui_manager.connection_status.config(text="ADB转发失败", foreground="red"))
                        return
                    
                    # 连接到服务
                    if not self.data_receiver.connect_to_service(self.host, self.port):
                        self.root.after(0, lambda: self.ui_manager.connection_status.config(text="连接服务失败", foreground="red"))
                        self.root.after(0, lambda: self.ui_manager.status_var.set("连接服务失败，请检查设备状态"))
                        return
                    
                    # 连接成功
                    self.root.after(0, lambda: self.ui_manager.connection_status.config(text="已连接", foreground="green"))
                    self.root.after(0, lambda: self.ui_manager.info_label.config(text=f"已连接 - {device_id}"))
                    self.root.after(0, lambda: self.ui_manager.connect_btn.config(text="断开连接", command=self.disconnect_device))
                    self.root.after(0, lambda: self.ui_manager.status_var.set(f"已连接到设备 {device_id}"))
                    
                    # 清空之前的帧数据，确保从新开始
                    self.data_receiver.clear_frame_data()
                    
                    # 开始数据接收
                    self.running = True
                    self.data_receiver.start_receiving()
                    
                    # 启动连接状态监控
                    self.start_connection_monitor()
                    
                    self.logger.info(f"设备 {device_id} 自动连接成功，开始投屏")
                    
                except Exception as e:
                    self.logger.error(f"自动连接设备 {device_id} 失败: {e}")
                    self.root.after(0, lambda: self.ui_manager.connection_status.config(text=f"连接失败: {e}", foreground="red"))
            
            # 启动连接线程
            import threading
            threading.Thread(target=connect_thread, daemon=True).start()
            
        except Exception as e:
            self.logger.error(f"直接连接设备失败: {e}")
            if self.ui_manager:
                self.ui_manager.connection_status.config(text=f"连接错误: {e}", foreground="red")
    
    def start_connection_monitor(self):
        """启动连接状态监控"""
        if self.connection_monitor_timer:
            self.root.after_cancel(self.connection_monitor_timer)
        
        self.connection_monitor_timer = self.root.after(10000, self.check_connection_status)
    
    def stop_connection_monitor(self):
        """停止连接状态监控"""
        if self.connection_monitor_timer:
            self.root.after_cancel(self.connection_monitor_timer)
            self.connection_monitor_timer = None
    
    def check_connection_status(self):
        """检查连接状态"""
        try:
            if not self.device_serial or not self.running:
                return
            
            # 检查设备是否仍然在可用设备列表中
            if self.device_serial not in self.available_devices:
                self.logger.warning(f"设备 {self.device_serial} 已从设备列表中移除")
                self._handle_device_disconnect()
                return
            
            # 检查Socket连接状态 - 使用更温和的方式
            try:
                if self.data_receiver and self.data_receiver.socket:
                    # 设置较短的超时时间
                    self.data_receiver.socket.settimeout(1)
                    # 尝试发送一个小的数据包来测试连接
                    self.data_receiver.socket.send(b'')
                    self.data_receiver.socket.settimeout(5)  # 恢复原来的超时
            except (ConnectionError, OSError, socket.timeout):
                # 连接可能有问题，但不立即断开，再检查一次
                self.logger.debug("Socket连接检查异常，将在下次检查时确认")
                pass
            except Exception as e:
                self.logger.warning(f"Socket状态检查异常: {e}")
                # 只有确认连接真正断开时才处理
                if "10038" in str(e) or "Bad file descriptor" in str(e):
                    self.logger.warning("Socket连接已断开")
                    self._handle_device_disconnect()
                    return
            
            # 继续监控，增加检查间隔
            self.connection_monitor_timer = self.root.after(10000, self.check_connection_status)
            
        except Exception as e:
            self.logger.error(f"检查连接状态时出错: {e}")
            # 出错时也继续监控，但间隔更长
            self.connection_monitor_timer = self.root.after(15000, self.check_connection_status)
    
    def setup_realtime_display(self):
        """设置实时显示界面"""
        if not self.realtime_display:
            return
        
        self.root = tk.Tk()
        self.root.title("Recovery 实时屏幕捕获 ")
        self.root.geometry("1400x900")
        
        # 创建UI管理器
        self.ui_manager = UIManager(self.root, self)
        
        # 设置直接访问属性，简化调用链
        if self.ui_manager:
            self.video_display = self.ui_manager.video_display
            self.status_var = self.ui_manager.status_var
            self.frame_count_var = self.ui_manager.frame_count_var
        
        # 设置键盘控制
        if self.keyboard_controller:
            self.keyboard_controller.setup_keyboard_control(self.root)
        
        self.logger.info("实时显示界面已启动 ")
        
        # 延迟启动设备监听，确保UI完全初始化
        self.root.after(1000, self.start_device_monitoring)
    
    def start_device_monitoring(self):
        """启动设备监听"""
        if self.device_monitor:
            self.device_monitor.start_monitoring()
            self.logger.info("设备监听已启动")
    
    def stop_device_monitoring(self):
        """停止设备监听"""
        if self.device_monitor:
            self.device_monitor.stop_monitoring()
            self.logger.info("设备监听已停止")
    
    def connect_to_device(self):
        """连接到选中的设备"""
        if not self.realtime_display:
            return
        
        try:
            # 如果当前有连接，先断开
            if self.device_serial and self.data_receiver and self.data_receiver.socket:
                self.logger.info("断开当前连接...")
                self._handle_device_disconnect()
                time.sleep(1)  # 等待断开完成
            
            # 获取选中的设备
            if not self.ui_manager or not self.ui_manager.device_listbox:
                self.logger.error("设备列表不可用")
                return
            
            selection = self.ui_manager.device_listbox.curselection()
            if not selection:
                self.logger.warning("请先选择设备")
                return
            
            device_index = selection[0]
            device_list = list(self.available_devices.keys())
            if device_index >= len(device_list):
                self.logger.error("设备索引超出范围")
                return
            
            device_id = device_list[device_index]
            device_info = self.available_devices[device_id]
            
            # 检查设备状态
            if '已连接' not in device_info['status']:
                if self.ui_manager:
                    self.ui_manager.connection_status.config(text="设备未连接", foreground="red")
                return
            
            # 设置设备序列号
            self.device_serial = device_id
            if self.ui_manager:
                self.ui_manager.connection_status.config(text="正在连接...", foreground="orange")
            
            # 在后台线程中执行连接
            def connect_thread():
                try:
                    # 设置ADB端口转发
                    if not self.device_manager.setup_adb_forward(device_id, self.port):
                        self.root.after(0, lambda: self.ui_manager.connection_status.config(text="ADB转发失败", foreground="red"))
                        return
                    
                    # 连接到服务
                    if not self.data_receiver.connect_to_service(self.host, self.port):
                        self.root.after(0, lambda: self.ui_manager.connection_status.config(text="连接服务失败", foreground="red"))
                        self.root.after(0, lambda: self.ui_manager.status_var.set("连接服务失败，请检查设备状态"))
                        return
                    
                    # 连接成功
                    self.root.after(0, lambda: self.ui_manager.connection_status.config(text="已连接", foreground="green"))
                    self.root.after(0, lambda: self.ui_manager.info_label.config(text=f"已连接 - {device_id}"))
                    self.root.after(0, lambda: self.ui_manager.connect_btn.config(text="断开连接", command=self.disconnect_device))
                    self.root.after(0, lambda: self.ui_manager.status_var.set(f"已连接到设备 {device_id}"))
                    
                    # 清空之前的帧数据，确保从新开始
                    self.data_receiver.clear_frame_data()
                    
                    # 开始数据接收
                    self.running = True
                    self.data_receiver.start_receiving()
                    
                    # 启动连接状态监控
                    self.start_connection_monitor()
                    
                except Exception as e:
                    self.root.after(0, lambda: self.ui_manager.connection_status.config(text=f"连接失败: {e}", foreground="red"))
            
            # 启动连接线程
            import threading
            threading.Thread(target=connect_thread, daemon=True).start()
            
        except Exception as e:
            self.logger.error(f"连接设备失败: {e}")
            if self.ui_manager:
                self.ui_manager.connection_status.config(text=f"连接错误: {e}", foreground="red")
    
    def disconnect_device(self):
        """断开设备连接"""
        if not self.realtime_display:
            return
        
        # 停止连接监控
        self.stop_connection_monitor()
        
        # 停止数据接收
        self.running = False
        if self.data_receiver:
            self.data_receiver.stop_receiving()
        
        # 关闭Socket连接
        if self.data_receiver and self.data_receiver.socket:
            try:
                self.data_receiver.socket.close()
            except:
                pass
            self.data_receiver.socket = None
        
        # 清理设备信息
        self.device_serial = None
        self.connection_attempted = False
        
        # 清空帧数据信息
        if self.data_receiver:
            self.data_receiver.clear_frame_data()
        
        # 更新UI状态
        if self.ui_manager:
            self.ui_manager.connection_status.config(text="已断开", foreground="red")
            self.ui_manager.connect_btn.config(text="连接", command=self.connect_to_device)
            self.ui_manager.info_label.config(text="准备连接...")
            self.ui_manager.status_var.set("已断开连接")
        
        # 清空视频显示
        if self.ui_manager and self.ui_manager.video_display:
            # 重置帧计数
            self.ui_manager.video_display.frame_count = 0
            self.ui_manager.video_display.dropped_frames = 0
    
    def refresh_devices(self):
        """刷新设备列表"""
        if self.device_monitor:
            # 强制刷新设备列表
            devices = self.device_monitor._get_device_list()
            self.device_monitor._get_device_details(devices)
            self.on_device_list_changed(self.device_monitor.get_devices())
    
    def force_refresh(self):
        """强制刷新"""
        self.refresh_devices()
        if self.ui_manager:
            self.ui_manager.status_var.set("强制刷新完成")
    
    
    def show_debug_info(self):
        """显示调试信息"""
        if self.ui_manager:
            self.ui_manager.show_debug_info()
    
    def run(self):
        """运行客户端"""
        try:
            if self.realtime_display:
                self.setup_realtime_display()
                self.logger.info("实时显示界面已启动 ")
                
                # 延迟启动设备监听，确保UI完全初始化
                self.root.after(1000, self.start_device_monitoring)
                
                # 启动主循环
                self.root.mainloop()
            else:
                # 非实时模式，只启动设备监听
                self.start_device_monitoring()
                
                # 保持运行
                while True:
                    time.sleep(1)
                    
        except KeyboardInterrupt:
            self.logger.info("用户中断，正在退出...")
        except Exception as e:
            self.logger.error(f"运行错误: {e}")
        finally:
            # 清理资源
            self.stop_device_monitoring()
            if self.data_receiver:
                self.data_receiver.disconnect()
            self.logger.info("客户端已退出")
        
        return 0

def main():
    try:
        # 设置控制台重定向（防止PyInstaller打包后闪烁）
        setup_console_redirect()
        
        parser = argparse.ArgumentParser(description='Recovery Screen Capture Python Client ')
        parser.add_argument('-s', '--serial', help='设备序列号')
        parser.add_argument('--host', default='localhost', help='连接主机')
        parser.add_argument('--port', type=int, default=8080, help='连接端口')
        parser.add_argument('-r', '--realtime', default=True, action='store_true', help='启用实时显示模式')
        parser.add_argument('--debug', action='store_true', help='启用调试模式')
        
        args = parser.parse_args()
        
        # 设置日志
        logger = setup_logging(debug=args.debug)
        logger.info("Recovery Screen Capture Client  启动")
        
        client = RecoveryScreenClientV2(args.serial, args.host, args.port, args.realtime)
        return client.run()
        
    except Exception as e:
        # 在打包环境中，将错误写入文件
        try:
            # 确保日志目录存在
            log_dir = 'D:/RecoveryScreenClient'
            os.makedirs(log_dir, exist_ok=True)
            with open(f'{log_dir}/error.log', 'w', encoding='utf-8') as f:
                f.write(f"启动错误: {e}\n")
                import traceback
                f.write(traceback.format_exc())
        except:
            pass
        return 1

if __name__ == '__main__':
    sys.exit(main())
