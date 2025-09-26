#!/usr/bin/env python3
"""
按键注入模块 - 处理键盘控制和按键注入
"""

import time
import logging
from typing import Optional

class KeyboardController:
    """键盘控制器 - 处理键盘事件和按键注入"""
    
    def __init__(self, client_instance):
        self.client = client_instance
        self.logger = logging.getLogger('RecoveryScreenClient.Keyboard')
        
        # 键盘控制状态
        self.keyboard_control_enabled = False
        self.key_commands = {
            'Up': 'VOLUME_UP',
            'Down': 'VOLUME_DOWN', 
            'Return': 'POWER',
            'Escape': 'CLEAR_DISPLAY'
        }
        
        # 防抖机制
        self.last_key_time = 0
        self.key_debounce_interval = 0.1  # 100ms防抖间隔
    
    def setup_keyboard_control(self, root):
        """设置键盘控制"""
        try:
            # 绑定键盘事件到主窗口
            root.bind('<KeyPress>', self.on_key_press)
            root.focus_set()  # 确保窗口可以接收键盘事件
            
            self.keyboard_control_enabled = True
            self.logger.info("键盘控制已启用: Up=音量+, Down=音量-, Enter=电源键")
            
        except Exception as e:
            self.logger.error(f"设置键盘控制失败: {e}")
    
    def on_key_press(self, event):
        """处理按键事件"""
        try:
            if not self.keyboard_control_enabled:
                return
            
            # 防抖检查
            current_time = time.time()
            if current_time - self.last_key_time < self.key_debounce_interval:
                return
            
            self.last_key_time = current_time
            
            # 获取按键名称
            key_name = event.keysym
            
            # 检查是否是支持的按键
            if key_name in self.key_commands:
                command = self.key_commands[key_name]
                
                # 处理特殊命令
                if command == 'CLEAR_DISPLAY':
                    self._handle_clear_display()
                else:
                    # 发送按键命令到服务端
                    self._send_key_command(command)
                
                self.logger.debug(f"处理按键: {key_name} -> {command}")
            
        except Exception as e:
            self.logger.error(f"处理按键事件失败: {e}")
    
    def _send_key_command(self, command: str):
        """发送按键命令到服务端"""
        try:
            if hasattr(self.client, 'data_receiver'):
                success = self.client.data_receiver.send_key_command(command)
                if success:
                    self.logger.info(f"按键命令发送成功: {command}")
                else:
                    self.logger.warning(f"按键命令发送失败: {command}")
            else:
                self.logger.warning("数据接收器不可用，无法发送按键命令")
                
        except Exception as e:
            self.logger.error(f"发送按键命令失败: {e}")
    
    def _handle_clear_display(self):
        """处理清空显示命令"""
        try:
            if hasattr(self.client, 'ui_manager'):
                self.client.ui_manager.clear_display()
                self.logger.info("执行清空显示")
            else:
                self.logger.warning("UI管理器不可用，无法清空显示")
                
        except Exception as e:
            self.logger.error(f"清空显示失败: {e}")
    
    def enable_keyboard_control(self):
        """启用键盘控制"""
        self.keyboard_control_enabled = True
        self.logger.info("键盘控制已启用")
    
    def disable_keyboard_control(self):
        """禁用键盘控制"""
        self.keyboard_control_enabled = False
        self.logger.info("键盘控制已禁用")
    
    def is_keyboard_control_enabled(self) -> bool:
        """检查键盘控制是否启用"""
        return self.keyboard_control_enabled
    
    def get_supported_keys(self) -> dict:
        """获取支持的按键列表"""
        return self.key_commands.copy()
    
    def add_key_mapping(self, key: str, command: str):
        """添加按键映射"""
        self.key_commands[key] = command
        self.logger.info(f"添加按键映射: {key} -> {command}")
    
    def remove_key_mapping(self, key: str):
        """移除按键映射"""
        if key in self.key_commands:
            del self.key_commands[key]
            self.logger.info(f"移除按键映射: {key}")
    
    def update_debounce_interval(self, interval: float):
        """更新防抖间隔"""
        self.key_debounce_interval = interval
        self.logger.info(f"防抖间隔更新为: {interval}秒")
    
    def get_keyboard_stats(self) -> dict:
        """获取键盘控制统计信息"""
        return {
            'enabled': self.keyboard_control_enabled,
            'supported_keys': len(self.key_commands),
            'debounce_interval': self.key_debounce_interval,
            'last_key_time': self.last_key_time
        }
