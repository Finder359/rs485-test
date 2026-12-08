"""Modbus RTU 串口通信层。"""

import time

import serial
import serial.tools.list_ports


class ModbusCommunicationError(Exception):
    """通信、响应格式或 Modbus 异常的统一异常类型。"""


def calculate_crc(data):
    """计算 Modbus RTU CRC16，返回整数（发送时低字节在前）。"""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc


def append_crc(data):
    """为报文追加低字节在前的 Modbus CRC。"""
    crc = calculate_crc(data)
    return bytes(data) + bytes((crc & 0xFF, (crc >> 8) & 0xFF))


def build_read_request(address, start_address, register_count, function_code=0x03):
    """动态生成读取保持寄存器请求帧。"""
    if not 1 <= address <= 254:
        raise ValueError("设备地址必须在 1～254 之间")
    if not 0 <= start_address <= 0xFFFF:
        raise ValueError("起始寄存器地址超出范围")
    if not 1 <= register_count <= 125:
        raise ValueError("读取寄存器数量必须在 1～125 之间")

    frame = bytes((
        address,
        function_code,
        (start_address >> 8) & 0xFF,
        start_address & 0xFF,
        (register_count >> 8) & 0xFF,
        register_count & 0xFF,
    ))
    return append_crc(frame)


def scan_serial_ports():
    """返回当前可用串口设备名及描述列表。"""
    ports = serial.tools.list_ports.comports()
    return [(port.device, port.description) for port in ports]


def open_serial_port(port, baudrate, timeout=2.0):
    """打开串口；串口占用或不存在时抛出中文友好异常。"""
    try:
        ser = serial.Serial(
            port=port,
            baudrate=baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=timeout,
        )
        return ser
    except serial.SerialException as exc:
        message = str(exc)
        if "PermissionError" in message or "拒绝访问" in message:
            raise ModbusCommunicationError(
                f"串口 {port} 无法打开，可能已被其他软件占用：{message}"
            ) from exc
        raise ModbusCommunicationError(
            f"串口 {port} 不存在或无法打开，请检查连接和线缆：{message}"
        ) from exc
    except Exception as exc:
        raise ModbusCommunicationError(f"打开串口失败：{exc}") from exc


def read_exactly(ser, length, timeout=2.0):
    """在超时时间内尽量拼接读取指定字节数。"""
    result = bytearray()
    deadline = time.monotonic() + timeout

    while len(result) < length:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        chunk = ser.read(min(length - len(result), 255))
        if chunk:
            result.extend(chunk)

    if len(result) != length:
        raise ModbusCommunicationError(
            f"接收超时或数据不完整：期望 {length} 字节，实际收到 {len(result)} 字节"
        )
    return bytes(result)


def receive_response(ser, timeout=2.0):
    """先读取响应头，再根据正常/异常响应读取完整帧。"""
    header = read_exactly(ser, 3, timeout)

    address = header[0]
    function_code = header[1]

    if function_code & 0x80:
        tail = read_exactly(ser, 2, timeout)
        response = header + tail
    else:
        if function_code != 0x03:
            tail = read_exactly(ser, 2, timeout)
            return header + tail
        byte_count = header[2]
        tail = read_exactly(ser, byte_count + 2, timeout)
        response = header + tail

    return response


def validate_response(response, expected_address, expected_function=0x03):
    """校验异常码、地址、功能码、CRC，并返回响应功能码。"""
    if len(response) < 5:
        raise ModbusCommunicationError(
            f"响应长度不足：只收到 {len(response)} 字节，传感器可能未供电或未接线"
        )

    received_address = response[0]
    if received_address != expected_address:
        raise ModbusCommunicationError(
            f"设备地址不一致：请求地址 0x{expected_address:02X}，"
            f"响应地址 0x{received_address:02X}"
        )

    function_code = response[1]

    if function_code & 0x80:
        if len(response) < 5:
            raise ModbusCommunicationError("Modbus 异常响应长度不完整")
        received_crc = int.from_bytes(response[-2:], "little")
        calculated_crc = calculate_crc(response[:-2])
        if received_crc != calculated_crc:
            raise ModbusCommunicationError("CRC 校验失败，异常响应数据可能不完整或有误")

        exception_code = response[2]
        exception_messages = {
            0x01: "功能码不被支持",
            0x02: "寄存器地址无效",
            0x03: "数据值或数量无效",
            0x04: "设备执行失败",
        }
        detail = exception_messages.get(exception_code, f"未知异常码 0x{exception_code:02X}")
        raise ModbusCommunicationError(
            f"传感器返回 Modbus 异常响应：{detail}（异常码 0x{exception_code:02X}）"
        )

    if function_code != expected_function:
        raise ModbusCommunicationError(
            f"返回功能码异常：期望 0x{expected_function:02X}，实际 0x{function_code:02X}"
        )

    received_crc = int.from_bytes(response[-2:], "little")
    calculated_crc = calculate_crc(response[:-2])
    if received_crc != calculated_crc:
        raise ModbusCommunicationError(
            f"CRC 校验失败：收到 0x{received_crc:04X}，"
            f"计算 0x{calculated_crc:04X}"
        )

    return function_code


def send_and_read(ser, request, expected_address, timeout=2.0):
    """清除残留数据、发送请求并读取并校验完整响应。"""
    ser.reset_input_buffer()
    ser.reset_output_buffer()

    written = ser.write(request)
    ser.flush()
    if written != len(request):
        raise ModbusCommunicationError(
            f"请求发送不完整：应发送 {len(request)} 字节，实际发送 {written} 字节"
        )

    response = receive_response(ser, timeout)
    validate_response(response, expected_address)
    return response


def scan_modbus_addresses(ser, start_address=1, end_address=254, timeout=0.12, progress_callback=None):
    """扫描地址，找到第一个有有效 Modbus 响应的地址后立即停止。

    扫描使用通用的功能码 3、起始地址 0、读取 1 个寄存器请求。
    正常响应或合法的 0x83 异常响应都会被视为可通信地址。
    """
    for address in range(start_address, end_address + 1):
        if progress_callback:
            progress_callback(address)

        try:
            ser.reset_input_buffer()
            ser.reset_output_buffer()

            request = build_read_request(address, 0x0000, 1, 0x03)
            written = ser.write(request)
            ser.flush()

            if written != len(request):
                continue

            response = receive_response(ser, timeout)
            if len(response) < 5:
                continue

            if response[0] != address:
                continue

            received_crc = int.from_bytes(response[-2:], "little")
            calculated_crc = calculate_crc(response[:-2])
            if received_crc != calculated_crc:
                continue

            function_code = response[1]
            if function_code == 0x03 or function_code == 0x83:
                return address
        except (ModbusCommunicationError, serial.SerialException, ValueError, OSError):
            continue

    return None
