import tkinter as tk
from tkinter import ttk, messagebox
import serial
import serial.tools.list_ports
import threading
import time


# ==================== 设备参数 ====================

DEVICE_ADDRESS = 0x05
BAUD_RATE = 9600

# RDO-106 读取测量值的固定指令
READ_COMMAND = bytes.fromhex("05 03 00 00 00 04 45 8D")


# ==================== Modbus CRC16 ====================

def calculate_crc(data):
    """
    计算 Modbus RTU CRC16
    返回两个字节：低字节在前
    """
    crc = 0xFFFF

    for byte in data:
        crc ^= byte

        for _ in range(8):
            if crc & 0x0001:
                crc >>= 1
                crc ^= 0xA001
            else:
                crc >>= 1

    return bytes([crc & 0xFF, (crc >> 8) & 0xFF])


def check_crc(data):
    """检查收到的数据 CRC 是否正确"""
    if len(data) < 3:
        return False

    received_crc = data[-2:]
    calculated_crc = calculate_crc(data[:-2])

    return received_crc == calculated_crc


# ==================== 数据读取 ====================

def read_exactly(ser, length, timeout=2):
    """
    在指定时间内尽可能读取指定长度的数据。
    防止串口一次只返回部分数据。
    """
    result = bytearray()
    deadline = time.monotonic() + timeout

    while len(result) < length:
        if time.monotonic() >= deadline:
            break

        chunk = ser.read(length - len(result))

        if chunk:
            result.extend(chunk)

    if len(result) != length:
        raise TimeoutError(
            f"接收数据超时：需要 {length} 字节，"
            f"实际收到 {len(result)} 字节"
        )

    return bytes(result)


def decode_response(response):
    """
    解码 RDO-106 的测量响应帧。

    正常响应格式：
    地址 + 功能码 + 字节数 + 8字节数据 + CRC
    """

    if len(response) < 5:
        raise ValueError("响应数据长度不足")

    # 校验 CRC
    if not check_crc(response):
        raise ValueError("CRC 校验失败，收到的数据可能不完整或有误")

    address = response[0]
    function = response[1]

    if address != DEVICE_ADDRESS:
        raise ValueError(
            f"设备地址不匹配：收到 0x{address:02X}"
        )

    # Modbus 异常响应
    if function == 0x83:
        error_code = response[2]

        error_messages = {
            0x01: "功能码错误",
            0x03: "数据错误"
        }

        message = error_messages.get(
            error_code,
            f"未知错误代码：0x{error_code:02X}"
        )

        raise ValueError(f"设备返回异常响应：{message}")

    if function != 0x03:
        raise ValueError(
            f"功能码错误：收到 0x{function:02X}"
        )

    byte_count = response[2]

    if byte_count != 8 or len(response) != 13:
        raise ValueError(
            f"响应数据长度异常：字节数={byte_count}，"
            f"总长度={len(response)}"
        )

    # 提取 8 字节测量数据
    data = response[3:11]

    # 溶解氧原始值
    do_raw = int.from_bytes(data[0:2], byteorder="big")

    # 溶解氧小数位数
    do_decimal = int.from_bytes(data[2:4], byteorder="big")

    # 温度原始值
    temp_raw = int.from_bytes(data[4:6], byteorder="big")

    # 温度小数位数
    temp_decimal = int.from_bytes(data[6:8], byteorder="big")

    if do_decimal > 6 or temp_decimal > 6:
        raise ValueError("设备返回的小数位数异常，请检查通信数据")

    # 根据小数位数计算实际数值
    dissolved_oxygen = do_raw / (10 ** do_decimal)
    temperature = temp_raw / (10 ** temp_decimal)

    return dissolved_oxygen, temperature


# ==================== 图形界面 ====================

class RDO106App:

    def __init__(self, root):
        self.root = root
        self.root.title("RDO-106 溶解氧传感器测试工具")
        self.root.geometry("650x520")
        self.root.resizable(False, False)

        self.ser = None
        self.is_reading = False

        self.create_ui()
        self.refresh_ports()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def create_ui(self):

        # 标题
        title = ttk.Label(
            self.root,
            text="RDO-106 溶解氧传感器测试工具",
            font=("Microsoft YaHei", 16, "bold")
        )
        title.pack(pady=15)

        # 串口设置区域
        port_frame = ttk.LabelFrame(
            self.root,
            text="串口设置",
            padding=12
        )
        port_frame.pack(fill="x", padx=20, pady=5)

        ttk.Label(port_frame, text="串口：").grid(
            row=0, column=0, padx=5, pady=5
        )

        self.port_var = tk.StringVar()

        self.port_combo = ttk.Combobox(
            port_frame,
            textvariable=self.port_var,
            width=18,
            state="readonly"
        )
        self.port_combo.grid(row=0, column=1, padx=5)

        self.refresh_button = ttk.Button(
            port_frame,
            text="刷新串口",
            command=self.refresh_ports
        )
        self.refresh_button.grid(row=0, column=2, padx=5)

        ttk.Label(
            port_frame,
            text="波特率：9600    数据位：8    校验位：无    停止位：1"
        ).grid(row=1, column=0, columnspan=3, pady=8)

        self.connect_button = ttk.Button(
            port_frame,
            text="连接设备",
            command=self.connect_sensor
        )
        self.connect_button.grid(
            row=2, column=0, columnspan=3, pady=5
        )

        # 状态区域
        status_frame = ttk.LabelFrame(
            self.root,
            text="设备状态",
            padding=10
        )
        status_frame.pack(fill="x", padx=20, pady=8)

        self.status_var = tk.StringVar(value="未连接")

        self.status_label = ttk.Label(
            status_frame,
            textvariable=self.status_var,
            foreground="red",
            font=("Microsoft YaHei", 10)
        )
        self.status_label.pack()

        # 测量结果区域
        result_frame = ttk.LabelFrame(
            self.root,
            text="测量结果",
            padding=15
        )
        result_frame.pack(fill="x", padx=20, pady=8)

        self.do_var = tk.StringVar(value="--")
        self.temp_var = tk.StringVar(value="--")

        ttk.Label(
            result_frame,
            text="溶解氧",
            font=("Microsoft YaHei", 11)
        ).grid(row=0, column=0, padx=25, pady=10)

        ttk.Label(
            result_frame,
            text="温度",
            font=("Microsoft YaHei", 11)
        ).grid(row=0, column=1, padx=25, pady=10)

        ttk.Label(
            result_frame,
            textvariable=self.do_var,
            font=("Microsoft YaHei", 23, "bold"),
            foreground="#1677CC"
        ).grid(row=1, column=0, padx=25)

        ttk.Label(
            result_frame,
            textvariable=self.temp_var,
            font=("Microsoft YaHei", 23, "bold"),
            foreground="#1677CC"
        ).grid(row=1, column=1, padx=25)

        ttk.Label(
            result_frame,
            text="mg/L",
            font=("Microsoft YaHei", 10)
        ).grid(row=2, column=0)

        ttk.Label(
            result_frame,
            text="℃",
            font=("Microsoft YaHei", 10)
        ).grid(row=2, column=1)

        # 读取按钮
        self.read_button = ttk.Button(
            self.root,
            text="读取数据",
            command=self.start_read
        )
        self.read_button.pack(pady=10)

        # 通信数据区域
        log_frame = ttk.LabelFrame(
            self.root,
            text="通信数据记录",
            padding=8
        )
        log_frame.pack(fill="both", expand=True, padx=20, pady=5)

        self.log_text = tk.Text(
            log_frame,
            height=7,
            font=("Consolas", 10),
            state="disabled"
        )
        self.log_text.pack(fill="both", expand=True)

    # ==================== 日志 ====================

    def log(self, message):
        self.log_text.config(state="normal")
        self.log_text.insert(
            "end",
            f"[{time.strftime('%H:%M:%S')}] {message}\n"
        )
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    # ==================== 串口扫描 ====================

    def refresh_ports(self):

        ports = serial.tools.list_ports.comports()

        port_list = [port.device for port in ports]

        self.port_combo["values"] = port_list

        if port_list:
            if self.port_var.get() not in port_list:
                self.port_var.set(port_list[0])
        else:
            self.port_var.set("")

        self.log(f"扫描到串口：{port_list}")

    # ==================== 连接设备 ====================

    def connect_sensor(self):

        # 如果已经连接，则执行断开
        if self.ser and self.ser.is_open:
            self.disconnect_sensor()
            return

        port = self.port_var.get()

        if not port:
            messagebox.showwarning(
                "提示",
                "请先选择一个串口"
            )
            return

        try:
            self.ser = serial.Serial(
                port=port,
                baudrate=BAUD_RATE,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=0.2
            )

            self.status_var.set(f"已连接：{port}")
            self.status_label.config(foreground="green")

            self.connect_button.config(text="断开设备")

            self.log(f"成功连接设备：{port}")

        except Exception as e:

            self.ser = None

            messagebox.showerror(
                "连接失败",
                str(e)
            )

            self.log(f"连接失败：{e}")

    def disconnect_sensor(self):

        if self.ser:
            try:
                if self.ser.is_open:
                    self.ser.close()
            except Exception:
                pass

        self.ser = None

        self.status_var.set("未连接")
        self.status_label.config(foreground="red")
        self.connect_button.config(text="连接设备")

        self.log("设备已断开")

    # ==================== 读取数据 ====================

    def start_read(self):

        if not self.ser or not self.ser.is_open:
            messagebox.showwarning(
                "提示",
                "请先连接传感器"
            )
            return

        if self.is_reading:
            return

        self.is_reading = True
        self.read_button.config(state="disabled")

        # 放到后台线程执行，避免界面卡顿
        threading.Thread(
            target=self.read_sensor,
            daemon=True
        ).start()

    def read_sensor(self):

        try:
            # 清除上一次残留数据
            self.ser.reset_input_buffer()

            # 发送读取指令
            self.ser.write(READ_COMMAND)
            self.ser.flush()

            self.root.after(
                0,
                lambda: self.log(
                    f"发送 TX：{READ_COMMAND.hex(' ').upper()}"
                )
            )

            # 先读取响应头：地址、功能码、字节数
            header = read_exactly(self.ser, 3)

            # 异常响应：地址 + 异常功能码 + 错误码 + CRC
            if header[1] == 0x83:
                tail = read_exactly(self.ser, 2)
                response = header + tail

            else:
                # 正常响应：继续读取数据区和 CRC
                byte_count = header[2]
                tail = read_exactly(self.ser, byte_count + 2)
                response = header + tail

            self.root.after(
                0,
                lambda: self.log(
                    f"接收 RX：{response.hex(' ').upper()}"
                )
            )

            # 自动解码
            do_value, temp_value = decode_response(response)

            self.root.after(
                0,
                lambda: self.show_result(do_value, temp_value)
            )

        except Exception as e:

            self.root.after(
                0,
                lambda error=str(e): self.show_error(error)
            )

        finally:

            self.is_reading = False

            self.root.after(
                0,
                lambda: self.read_button.config(state="normal")
            )

    # ==================== 显示结果 ====================

    def show_result(self, do_value, temp_value):

        self.do_var.set(f"{do_value:.6g}")
        self.temp_var.set(f"{temp_value:.6g}")

        self.status_var.set("通信正常，读取成功")
        self.status_label.config(foreground="green")

        self.log(
            f"解码结果：溶解氧 = {do_value} mg/L，"
            f"温度 = {temp_value} ℃"
        )

    def show_error(self, error):

        self.status_var.set("读取失败")
        self.status_label.config(foreground="red")

        self.log(f"错误：{error}")

        messagebox.showerror(
            "读取失败",
            error
        )

    # ==================== 退出程序 ====================

    def on_close(self):

        if self.ser:
            try:
                if self.ser.is_open:
                    self.ser.close()
            except Exception:
                pass

        self.root.destroy()


# ==================== 程序入口 ====================

# 旧版图形界面入口已停用；请运行 main.py 使用命令行测试工具。
raise SystemExit("请运行 main.py，不再提供 Tkinter 图形界面")
