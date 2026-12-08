import serial
import time


# 1. 串口参数
PORT = "COM4"       # 修改成你的传感器串口号
BAUD_RATE = 9600    # 波特率


# 2. RDO-106 读取指令
COMMAND = bytes.fromhex("09 03 00 00 00 04 45 41")


# 3. 计算 Modbus CRC 校验码
def calculate_crc(data):
    crc = 0xFFFF

    for byte in data:
        crc ^= byte

        for i in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1

    return crc


# 4. 打开串口
try:
    ser = serial.Serial(
        port=PORT,
        baudrate=BAUD_RATE,
        bytesize=8,
        parity="N",
        stopbits=1,
        timeout=2
    )

    print("串口连接成功！")

except Exception as e:
    print("串口连接失败：", e)
    exit()


# 5. 发送读取指令
print("发送指令：", COMMAND.hex(" ").upper())

ser.write(COMMAND)

# 等待传感器返回数据
time.sleep(0.2)


# 6. 接收数据
response = ser.read(13)

print("接收数据：", response.hex(" ").upper())


# 7. 解析数据
if len(response) != 13:
    print("接收数据长度错误！")

elif response[0] != 0x09 or response[1] != 0x03 or response[2] != 0x08:
    print("传感器返回的数据格式不正确！")

else:
    # 检查 CRC
    received_crc = int.from_bytes(response[-2:], "little")
    calculated_crc = calculate_crc(response[:-2])

    if received_crc != calculated_crc:
        print("CRC 校验失败！")

    else:
        # 提取测量数据
        data = response[3:11]

        # 溶解氧
        oxygen_raw = int.from_bytes(data[0:2], "big")
        oxygen_decimal = int.from_bytes(data[2:4], "big")
        oxygen = oxygen_raw / (10 ** oxygen_decimal)

        # 温度
        temperature_raw = int.from_bytes(data[4:6], "big")
        temperature_decimal = int.from_bytes(data[6:8], "big")
        temperature = temperature_raw / (10 ** temperature_decimal)

        print("----------------------")
        print("溶解氧：", oxygen, "mg/L")
        print("温度：", temperature, "℃")
        print("----------------------")


# 8. 关闭串口
ser.close()
print("串口已关闭")


# 兼容旧入口：统一从 main.py 启动命令行测试工具
from main import main


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n用户中止，程序已退出。")
    raise SystemExit
