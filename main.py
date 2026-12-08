"""水质传感器 Modbus RTU 命令行测试工具入口。"""

from device_config import DEVICE_CONFIGS
from modbus import (
    ModbusCommunicationError,
    build_read_request,
    open_serial_port,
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


def prompt_address(config):
    default = config["default_address"]
    print(f"\n当前设备：{config['name']}")
    print(f"默认设备地址：0x{default:02X}")

    while True:
        text = input("请输入设备地址（直接回车使用默认地址，例如 9 或 0x09）：").strip()
        try:
            return parse_address(text, default)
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

        address = prompt_address(config)
        port = choose_port()
        if port is None:
            print("未建立串口连接，将返回设备选择菜单。")
            continue

        try:
            ser = open_serial_port(port, config["baudrate"])
        except ModbusCommunicationError as exc:
            print(f"\n[串口连接失败] {exc}")
            print("排查建议：关闭串口占用软件，确认端口号和接线。")
            continue

        print(f"\n串口连接成功：{port}")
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
