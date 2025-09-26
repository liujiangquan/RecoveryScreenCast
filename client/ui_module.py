#!/usr/bin/env python3
"""
UI模块 - 处理界面相关功能
"""

import tkinter as tk
from tkinter import ttk
import logging
from typing import Optional, Dict, Any
from PIL import Image, ImageTk, ImageDraw, ImageFont
import numpy as np
import threading
import time
import queue
from collections import deque

class VideoDisplayComponent:
    """专业视频显示组件 - 解决闪烁问题"""
    
    def __init__(self, canvas, width=800, height=600):
        self.canvas = canvas
        self.width = width
        self.height = height
        
        # 双缓冲系统
        self.front_buffer = None  # 前缓冲区（显示）
        self.back_buffer = None   # 后缓冲区（绘制）
        self.buffer_lock = threading.Lock()
        
        # 图像队列
        self.image_queue = queue.Queue(maxsize=10)
        self.display_queue = queue.Queue(maxsize=3)
        
        # 显示控制
        self.is_playing = False
        self.current_image = None
        self.image_item = None
        self.last_display_time = 0
        self.target_fps = 15
        self.frame_interval = 1.0 / self.target_fps
        
        # 性能统计
        self.frame_count = 0
        self.dropped_frames = 0
        self.last_stats_time = time.time()
        self.fps_samples = []  # FPS采样数组
        self.max_fps_samples = 10  # 最大采样数
        
        # 初始化缓冲区
        self._init_buffers()
        
        # 启动显示线程
        self.display_thread = threading.Thread(target=self._display_loop, daemon=True)
        self.display_thread.start()
    
    def _init_buffers(self):
        """初始化双缓冲区"""
        # 创建离屏图像缓冲区
        self.back_buffer = Image.new('RGB', (self.width, self.height), (0, 0, 0))
        self.front_buffer = Image.new('RGB', (self.width, self.height), (0, 0, 0))
    
    
    def add_frame(self, image: Image.Image):
        """添加新帧到队列 - 参考原始版本实现"""
        try:
            # 非阻塞添加，如果队列满了就丢弃旧帧
            if self.image_queue.full():
                try:
                    self.image_queue.get_nowait()
                    self.dropped_frames += 1
                except queue.Empty:
                    pass
            
            self.image_queue.put_nowait(image.copy())
        except queue.Full:
            self.dropped_frames += 1
    
    def _display_loop(self):
        """显示循环 - 在独立线程中运行"""
        while True:
            try:
                # 从队列获取图像，使用更长的超时时间
                try:
                    image = self.image_queue.get(timeout=2.0)  # 2秒超时，适应低帧率
                    
                    # 处理图像
                    processed_image = self._process_image(image)
                    
                    # 更新显示
                    self._update_display(processed_image)
                    
                    self.frame_count += 1
                    
                except queue.Empty:
                    # 队列为空时，保持当前显示，不闪烁
                    time.sleep(0.1)  # 100毫秒延迟
                    
            except Exception as e:
                import logging
                logger = logging.getLogger('RecoveryScreenClient.VideoDisplay')
                logger.error(f"显示循环错误: {e}")
                time.sleep(0.1)
    
    def _process_image(self, image: Image.Image) -> Image.Image:
        """处理图像 - 参考原始版本实现"""
        try:
            # 计算缩放比例，保持宽高比
            img_width, img_height = image.size
            scale_x = self.width / img_width
            scale_y = self.height / img_height
            scale = min(scale_x, scale_y)  # 允许放大和缩小以适应Canvas
            
            # 缩放图像 - 使用更快的BILINEAR算法
            new_width = int(img_width * scale)
            new_height = int(img_height * scale)
            if scale != 1.0:
                image = image.resize((new_width, new_height), Image.Resampling.BILINEAR)
            
            # 创建显示图像
            display_image = Image.new('RGB', (self.width, self.height), (32, 32, 32))
            
            # 计算居中位置
            x = (self.width - image.width) // 2
            y = (self.height - image.height) // 2
            
            # 粘贴图像到中心
            display_image.paste(image, (x, y))
            
            # # 添加信息覆盖层 - 大幅减少更新频率，避免闪烁
            # if self.frame_count % 30 == 0:  # 每30帧更新一次覆盖层
            self._add_info_overlay(display_image)
            
            return display_image
            
        except Exception as e:
            import logging
            logger = logging.getLogger('RecoveryScreenClient.VideoDisplay')
            logger.error(f"图像处理错误: {e}")
            return image
    
    def _add_info_overlay(self, image: Image.Image):
        """添加信息覆盖层 - 参考原始版本实现"""
        try:
            draw = ImageDraw.Draw(image)
            
            # 添加帧计数信息，显示稳定的FPS
            current_time = time.time()
            if not hasattr(self, 'last_stats_time'):
                self.last_stats_time = current_time
                self.fps_samples = []
            
            # 计算平滑的FPS
            time_diff = max(0.1, current_time - self.last_stats_time)
            current_fps = 1.0 / time_diff if time_diff > 0 else 0
            
            # 添加到采样数组
            self.fps_samples.append(current_fps)
            if len(self.fps_samples) > self.max_fps_samples:
                self.fps_samples.pop(0)
            
            # 计算平均FPS
            avg_fps = sum(self.fps_samples) / len(self.fps_samples) if self.fps_samples else 0
            
            info_text = f"帧: {self.frame_count} | 丢弃: {self.dropped_frames} | FPS: {avg_fps:.1f}"
            
            # 更新统计时间
            self.last_stats_time = current_time
            
            # 根据图像尺寸调整字体大小
            font_size = max(10, min(16, image.width // 60))
            try:
                # 尝试使用中文字体
                try:
                    font = ImageFont.truetype("msyh.ttc", font_size)
                except:
                    try:
                        font = ImageFont.truetype("arial.ttf", font_size)
                    except:
                        font = ImageFont.load_default()
            except:
                font = ImageFont.load_default()
            
            # 计算文本位置（左上角）
            bbox = draw.textbbox((0, 0), info_text, font=font)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
            
            x_pos = 10
            y_pos = 10
            
            # 绘制半透明背景
            draw.rectangle([x_pos - 5, y_pos - 2, x_pos + text_width + 5, y_pos + text_height + 2], 
                         fill=(0, 0, 0, 180))
            
            # 绘制文本
            draw.text((x_pos, y_pos), info_text, fill=(255, 255, 255, 255), font=font)
            
        except Exception as e:
            import logging
            logger = logging.getLogger('RecoveryScreenClient.VideoDisplay')
            logger.error(f"添加覆盖层错误: {e}")
    
    def _update_display(self, image: Image.Image):
        """更新显示 - 使用双缓冲，参考原始版本"""
        try:
            with self.buffer_lock:
                # 在后缓冲区绘制
                self.back_buffer.paste(image)
                
                # 交换缓冲区
                self.front_buffer, self.back_buffer = self.back_buffer, self.front_buffer
                
                # 在主线程中创建PhotoImage并更新Canvas
                self.canvas.after_idle(self._update_canvas_with_image, self.front_buffer)
                
        except Exception as e:
            import logging
            logger = logging.getLogger('RecoveryScreenClient.VideoDisplay')
            logger.error(f"更新显示错误: {e}")
    
    def _update_canvas_with_image(self, image_buffer):
        """在主线程中创建PhotoImage并更新Canvas"""
        try:
            # 在主线程中创建PhotoImage
            photo_image = ImageTk.PhotoImage(image_buffer)
            
            if self.image_item:
                # 更新现有图像项
                self.canvas.itemconfig(self.image_item, image=photo_image)
            else:
                # 创建新的图像项
                self.image_item = self.canvas.create_image(
                    self.width // 2, self.height // 2, 
                    anchor=tk.CENTER, image=photo_image
                )
            
            # 保存引用，防止被垃圾回收
            self.current_image = photo_image
            
        except Exception as e:
            import logging
            logger = logging.getLogger('RecoveryScreenClient.VideoDisplay')
            logger.error(f"更新Canvas错误: {e}")
    
    def _update_canvas(self, photo_image):
        """更新Canvas - 在主线程中执行，参考原始版本"""
        try:
            if self.image_item:
                # 更新现有图像项
                self.canvas.itemconfig(self.image_item, image=photo_image)
            else:
                # 创建新的图像项
                self.image_item = self.canvas.create_image(
                    self.width // 2, self.height // 2, 
                    anchor=tk.CENTER, image=photo_image
                )
            
            # 保存引用，防止被垃圾回收
            self.current_image = photo_image
            
        except Exception as e:
            import logging
            logger = logging.getLogger('RecoveryScreenClient.VideoDisplay')
            logger.error(f"更新Canvas错误: {e}")
    
    
    def get_stats(self):
        """获取统计信息"""
        elapsed = time.time() - self.last_stats_time
        if elapsed > 0:
            actual_fps = self.frame_count / elapsed
        else:
            actual_fps = 0
        
        return {
            'frame_count': self.frame_count,
            'dropped_frames': self.dropped_frames,
            'actual_fps': actual_fps,
            'target_fps': self.target_fps,
            'queue_size': self.image_queue.qsize()
        }
    
    def set_target_fps(self, fps):
        """设置目标帧率"""
        self.target_fps = max(1, min(60, fps))
        self.frame_interval = 1.0 / self.target_fps
    
    def resize(self, width, height):
        """调整显示尺寸"""
        if width > 0 and height > 0 and (width != self.width or height != self.height):
            self.width = width
            self.height = height
            self._init_buffers()
            
            # 清空当前显示
            if self.image_item:
                self.canvas.delete(self.image_item)
                self.image_item = None
    
    def on_canvas_resize(self, width, height):
        """处理Canvas大小变化"""
        try:
            if width > 0 and height > 0:
                self.resize(width, height)
                import logging
                logger = logging.getLogger('RecoveryScreenClient.VideoDisplay')
                logger.debug(f"Canvas尺寸更新: {width}x{height}")
        except Exception as e:
            import logging
            logger = logging.getLogger('RecoveryScreenClient.VideoDisplay')
            logger.error(f"处理Canvas大小变化错误: {e}")
    


class UIManager:
    """UI管理器 - 管理所有界面相关功能"""
    
    def __init__(self, root, client_instance):
        self.root = root
        self.client = client_instance
        self.logger = logging.getLogger('RecoveryScreenClient.UI')
        
        # UI组件
        self.video_display = None
        self.device_listbox = None
        self.connection_status = None
        self.connect_btn = None
        self.status_var = None
        self.frame_count_var = None
        self.info_label = None
        self.device_info_label = None
        
        # 设备信息
        self.available_devices = {}
        
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI界面"""
        self.root.title("Recovery 实时屏幕捕获")
        self.root.geometry("1400x900")
        
        # 创建主框架
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 左侧控制面板
        self._setup_control_panel(main_frame)
        
        # 右侧显示区域
        self._setup_display_area(main_frame)
    
    def _setup_control_panel(self, parent):
        """设置控制面板"""
        # 控制面板框架
        control_frame = ttk.LabelFrame(parent, text="设备控制面板", width=350)
        control_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        control_frame.pack_propagate(False)
        
        # 设备选择
        self._setup_device_selection(control_frame)
        
        # 连接控制
        self._setup_connection_control(control_frame)
        
        # 操作面板
        self._setup_operation_panel(control_frame)
        
        # 状态信息
        self._setup_status_info(control_frame)
        
        # 故障排除
        self._setup_troubleshooting(control_frame)
    
    def _setup_device_selection(self, parent):
        """设置设备选择"""
        device_frame = ttk.LabelFrame(parent, text="设备选择")
        device_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 设备列表
        self.device_listbox = tk.Listbox(device_frame, height=6)
        self.device_listbox.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 刷新按钮
        refresh_btn = ttk.Button(device_frame, text="刷新设备", command=self.client.refresh_devices)
        refresh_btn.pack(fill=tk.X, padx=5, pady=(0, 5))
    
    
    def _setup_connection_control(self, parent):
        """设置连接控制"""
        conn_frame = ttk.LabelFrame(parent, text="连接控制")
        conn_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 连接按钮
        self.connect_btn = ttk.Button(conn_frame, text="连接", command=self.client.connect_to_device)
        self.connect_btn.pack(fill=tk.X, padx=5, pady=5)
        
        # 连接状态
        self.connection_status = ttk.Label(conn_frame, text="未连接", foreground="red")
        self.connection_status.pack(anchor=tk.W, padx=5, pady=5)
    
    def _setup_operation_panel(self, parent):
        """设置操作面板"""
        op_frame = ttk.LabelFrame(parent, text="操作")
        op_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 操作按钮
        force_refresh_btn = ttk.Button(op_frame, text="强制刷新", command=self.client.force_refresh)
        force_refresh_btn.pack(fill=tk.X, padx=5, pady=2)
        
        debug_btn = ttk.Button(op_frame, text="调试信息", command=self.client.show_debug_info)
        debug_btn.pack(fill=tk.X, padx=5, pady=2)
    
    def _setup_status_info(self, parent):
        """设置状态信息"""
        status_frame = ttk.LabelFrame(parent, text="状态信息")
        status_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 状态变量
        self.status_var = tk.StringVar(value="Ready to connect...")
        self.frame_count_var = tk.StringVar(value="Frames: 0")
        
        # 状态标签
        status_label = ttk.Label(status_frame, textvariable=self.status_var, wraplength=250)
        status_label.pack(anchor=tk.W, pady=2)
        
        # 帧计数
        frame_count_label = ttk.Label(status_frame, textvariable=self.frame_count_var)
        frame_count_label.pack(anchor=tk.W, pady=2)
        
        # 连接信息
        self.info_label = ttk.Label(status_frame, text="Ready to connect...", wraplength=250)
        self.info_label.pack(anchor=tk.W, pady=2)
    
    def _setup_troubleshooting(self, parent):
        """设置故障排除"""
        troubleshooting_frame = ttk.LabelFrame(parent, text="故障排除")
        troubleshooting_frame.pack(fill=tk.X, padx=5, pady=5)
        
        troubleshooting_text = """1. 确保设备已连接USB
2. 确保设备已开启屏幕捕获服务
3. 确保设备Recovery下开启adb
4. 确保设备已连接USB
5. 点击"刷新设备"按钮"""
        
        troubleshooting_label = ttk.Label(troubleshooting_frame, text=troubleshooting_text, 
                                        font=("Microsoft YaHei", 8), wraplength=250, justify=tk.LEFT)
        troubleshooting_label.pack(anchor=tk.W)
    
    def _setup_display_area(self, parent):
        """设置显示区域"""
        # 投屏显示区域标题
        display_title = ttk.Label(parent, text="投屏显示区", font=("Arial", 14, "bold"))
        display_title.pack(anchor=tk.W, pady=(0, 5))
        
        # 显示区域框架
        display_frame = ttk.Frame(parent)
        display_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        # Canvas用于显示视频 - 不设置固定尺寸，让它自适应
        canvas = tk.Canvas(display_frame, bg='black', highlightthickness=0)
        canvas.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)
        
        # 创建视频显示组件
        self.video_display = VideoDisplayComponent(canvas)
        
        # 绑定窗口大小变化事件
        def on_canvas_configure(event):
            if self.video_display:
                self.video_display.on_canvas_resize(event.width, event.height)
        
        canvas.bind('<Configure>', on_canvas_configure)
    
    def update_device_list_display(self, devices=None):
        """更新设备列表显示"""
        try:
            if not self.device_listbox:
                return
            
            # 使用传入的设备列表或客户端的设备列表
            if devices is not None:
                self.available_devices = devices
            elif hasattr(self.client, 'available_devices'):
                self.available_devices = self.client.available_devices
            else:
                self.available_devices = {}
            
            # 先启用控件，然后清空现有列表
            self.device_listbox.configure(state='normal')
            self.device_listbox.delete(0, tk.END)
            
            if not self.available_devices:
                self.device_listbox.insert(tk.END, "No devices found")
                self.device_listbox.configure(state='disabled')
                return
            
            # 添加设备到列表
            for device_id, device_info in self.available_devices.items():
                # 创建更详细的显示文本，优先显示SN号
                status_icon = "●" if "已连接" in device_info['status'] else "○"
                sn = device_info.get('sn', device_id)
                model = device_info.get('model', 'Unknown')
                display_text = f"{status_icon} {model} (SN: {sn})"
                self.device_listbox.insert(tk.END, display_text)
            
            self.device_listbox.configure(state='normal')
            
        except Exception as e:
            self.logger.error(f"更新设备列表显示时出错: {e}")
    
    
    def update_connection_status(self, status: str, color: str = "black"):
        """更新连接状态"""
        try:
            if self.connection_status:
                self.connection_status.config(text=status, foreground=color)
        except Exception as e:
            self.logger.error(f"更新连接状态时出错: {e}")
    
    def update_status_info(self, status: str, frame_count: int = 0):
        """更新状态信息"""
        try:
            if self.status_var:
                self.status_var.set(status)
            if self.frame_count_var:
                self.frame_count_var.set(f"帧数: {frame_count}")
        except Exception as e:
            self.logger.error(f"更新状态信息时出错: {e}")
    
    
    def show_debug_info(self):
        """显示调试信息"""
        if not self.video_display:
            return
        
        try:
            stats = self.video_display.get_stats()
            
            debug_info = f"""Debug Info:
Connection Status: {self.connection_status.cget('text')}
Running Status: {'Running' if self.client.running else 'Stopped'}
Frame Count: {stats['frame_count']}
Dropped Frames: {stats['dropped_frames']}
Actual FPS: {stats['actual_fps']:.1f}
Target FPS: {stats['target_fps']}
Queue Size: {stats['queue_size']}
Display Component: Professional Video Display"""
            
            # 显示调试信息
            import tkinter.messagebox as msgbox
            msgbox.showinfo("Debug Information", debug_info)
            
        except Exception as e:
            self.logger.error(f"显示调试信息失败: {e}")
