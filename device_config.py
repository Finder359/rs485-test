"""水质传感器设备预设配置。

新增型号时，优先在这里补充配置，再按需要提供专用解析函数。
"""

DEVICE_CONFIGS = {
    "RDO-106": {
        "name": "RDO-106 荧光溶解氧传感器",
        "default_address": 0x05,
        "baudrate": 9600,
        "bytesize": 8,
        "parity": "N",
        "stopbits": 1,
        "protocol": "Modbus RTU",
        "function_code": 0x03,
        "start_address": 0x0000,
        "register_count": 4,
        "parser": "parse_rdo106",
        "items": [
            {"name": "溶解氧", "unit": "mg/L"},
            {"name": "温度", "unit": "℃"},
        ],
    },
    "COD-408": {
        "name": "COD-408 COD、温度、浊度传感器",
        "default_address": 0x09,
        "baudrate": 9600,
        "bytesize": 8,
        "parity": "N",
        "stopbits": 1,
        "protocol": "Modbus RTU",
        "function_code": 0x03,
        "start_address": 0x0000,
        "register_count": 6,
        "parser": "parse_cod408",
        "items": [
            {"name": "COD", "unit": "mg/L"},
            {"name": "温度", "unit": "℃"},
            # 技术参数未在当前说明中明确浊度单位，运行时先采用 NTU
            {"name": "浊度", "unit": "NTU"},
        ],
    },
    "NHN-206": {
        "name": "NHN-206 氨氮传感器",
        "default_address": 0x06,
        "baudrate": 9600,
        "bytesize": 8,
        "parity": "N",
        "stopbits": 1,
        "protocol": "Modbus RTU",
        "function_code": 0x03,
        "start_address": 0x0000,
        "register_count": 4,
        "parser": "parse_nhn206",
        "items": [
            {"name": "氨氮", "unit": "mg/L"},
            {"name": "温度", "unit": "℃"},
        ],
    },
}
