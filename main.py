"""水质传感器 Modbus RTU 命令行测试工具入口。"""

from device_config import DEVICE_CONFIGS
from modbus import (
    ModbusCommunicationError,
    build_read_request,
    open_serial_port,
    scan_modbus_addresses,
    scan_serial_ports,
    send_and_read,
)
from parser import PARSERS


def print_title():
    print("====================================")
    print("       水质传感器 Modbus 测试工具")
    print("====================================")


def choose_device():
    print("\n请选择需要测试的设备：")
    keys = list(DEVICE_CONFIGS)
    for index, key in enumerate(keys, start=1):
        print(f"{index}. {DEVICE_CONFIGS[key]['name']}")
    print("\n0. 退出程序")

    while True:
        choice = input("请输入选项：").strip()
        if choice == "0":
            return None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(keys):
                return DEVICE_CONFIGS[keys[index - 1]]
        print("无效选项，请重新输入。")


def parse_address(text, default_address):
    """解析十进制或带 0x 前缀的十六进制设备地址。"""
    text = text.strip()
    if not text:
        return default_address

    try:
        if text.lower().startswith("0x"):
            address = int(text, 16)
        else:
            address = int(text, 10)
    except ValueError:
        raise ValueError("地址格式错误，请输入十进制数字或以 0x 开头的十六进制数字")

    if not 1 <= address <= 254:
        raise ValueError("设备地址超出范围，必须为 1～254")
    return address


def prompt_address(config, ser):
    """确认设备地址，并在需要时自动扫描、匹配已有型号。"""
    default = config["default_address"]
    print(f"\n当前设备：{config['name']}")
    print(f"默认设备地址：0x{default:02X}")
    print("输入选项：")
    print("  直接回车：使用默认地址")
    print("  1：手动输入地址")
    print("  2：自动扫描所有地址（1～254）")

    while True:
        text = input("请选择操作或直接输入地址：").strip()

        if text == "":
            return default, config

        if text == "1":
            while True:
                manual_text = input("请输入设备地址（十进制或 0x 十六进制）：").strip()
                try:
                    return parse_address(manual_text, default), config
                except ValueError as exc:
                    print(f"输入错误：{exc}")

        if text == "2":
            print("\n[自动扫描] 正在扫描地址 1～254，请稍候...")

            def show_progress(address):
                if address == 1 or address % 16 == 0:
                    print(f"  已检查到地址 0x{address:02X} ({address}/254)")

            original_timeout = getattr(ser, "timeout", 0.2)
            ser.timeout = 0.12
            try:
                found_address = scan_modbus_addresses(
                    ser,
                    start_address=1,
                    end_address=254,
                    timeout=0.12,
                    progress_callback=show_progress,
                )
            finally:
                ser.timeout = original_timeout

            if found_address is None:
                print("\n[自动扫描] 未扫描到可通信设备。")
                continue

            print(f"\n[自动扫描] 已找到可通信设备，地址：0x{found_address:02X}（十进制 {found_address}）")

            matched_configs = [
                candidate
                for candidate in DEVICE_CONFIGS.values()
                if candidate["default_address"] == found_address
            ]

            if matched_configs:
                matched_config = matched_configs[0]
                print(f"地址已匹配现有型号：{matched_config['name']}")
                return found_address, matched_config

            print("该地址无法匹配现有 device_config 型号。")
            print("请手动选择型号；后续通信将使用已扫描到的地址。")
            selected_config = choose_device()
            if selected_config is None:
                return None, None
            return found_address, selected_config

        try:
            return parse_address(text, default), config
        except ValueError as exc:
            print(f"输入错误：{exc}")


def choose_port():
    ports = scan_serial_ports()
    if not ports:
        print("未扫描到可用串口，请检查 USB 转 RS485 连接。")
        return None

    print("\n可用串口：")
    for index, (device, description) in enumerate(ports, start=1):
        print(f"{index}. {device} - {description}")

    while True:
        choice = input("请选择串口编号：").strip()
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(ports):
                return ports[index - 1][0]
        print("无效串口编号，请重新输入。")


def format_hex(data):
    return data.hex(" ").upper()


def print_connection_header(config, port, address):
    print("\n====================================")
    print(f"设备：{config['name'].split()[0]}")
    print(f"串口：{port}")
    print(f"设备地址：0x{address:02X}")
    print(f"波特率：{config['baudrate']}")
    print("====================================")


def run_read(ser, config, address):
    request = build_read_request(
        address=address,
        start_address=config["start_address"],
        register_count=config["register_count"],
        function_code=config["function_code"],
    )

    print("\n[TX] 发送请求：")
    print(format_hex(request))

    try:
        response = send_and_read(ser, request, address, timeout=2.0)
    except ModbusCommunicationError as exc:
        print("[错误]", exc)
        print("排查建议：检查供电、A/B 接线、串口号、地址、波特率及接口占用。")
        return False

    print("\n[RX] 接收响应：")
    print(format_hex(response))
    print("\n[CRC] CRC校验通过")

    try:
        parser = PARSERS[config["parser"]]
        values = parser(response)
    except (KeyError, ValueError, OverflowError) as exc:
        print(f"[数据解析失败] {exc}")
        return False

    print("\n========== 测量结果 ==========")
    for item in config["items"]:
        name = item["name"]
        value = values[name]
        unit = item["unit"]
        print(f"{name}：{value:.6g} {unit}")
    print("==============================")
    return True


def read_menu(ser, config, address, port):
    print_connection_header(config, port, address)

    while True:
        run_read(ser, config, address)

        print("\n1. 再次读取")
        print("2. 更换设备")
        print("0. 退出程序")
        choice = input("请输入选项：").strip()

        if choice == "1":
            continue
        if choice == "2":
            return "change"
        if choice == "0":
            return "exit"
        print("无效选项，请重新输入。")


def main():
    print_title()

    while True:
        config = choose_device()
        if config is None:
            print("程序已退出。")
            return

        port = choose_port()
        if port is None:
            print("未建立串口连接，将返回设备选择菜单。")
            continue

        try:
            ser = open_serial_port(port, config["baudrate"], timeout=0.2)
        except ModbusCommunicationError as exc:
            print(f"\n[串口连接失败] {exc}")
            print("排查建议：关闭串口占用软件，确认端口号和接线。")
            continue

        print(f"\n串口连接成功：{port}")

        address, selected_config = prompt_address(config, ser)
        if address is None:
            ser.close()
            print("已取消当前操作。")
            continue

        if selected_config is not config:
            ser.close()
            config = selected_config
            try:
                ser = open_serial_port(port, config["baudrate"], timeout=0.2)
            except ModbusCommunicationError as exc:
                print(f"\n[串口连接失败] {exc}")
                continue
            print(f"\n已切换到型号：{config['name']}，串口重新连接：{port}")

        try:
            result = read_menu(ser, config, address, port)
        finally:
            try:
                ser.close()
            except Exception:
                pass
            print("串口已关闭")

        if result == "exit":
            print("程序已退出。")
            return


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n用户中止，程序已退出。")
