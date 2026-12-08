"""传感器响应数据解析。

所有寄存器按 Modbus 常见的高字节在前（Big-Endian）读取。
"""


def _checked_pair_registers(response, expected_register_bytes):
    """校验正常响应的数据区长度，并返回寄存器字节数据。"""
    if len(response) < 5:
        raise ValueError("响应帧长度不足")

    byte_count = response[2]
    if byte_count != expected_register_bytes:
        raise ValueError(
            f"响应字节数异常：期望 {expected_register_bytes}，实际收到 {byte_count}"
        )

    expected_total = 3 + byte_count + 2
    if len(response) != expected_total:
        raise ValueError(
            f"响应总长度异常：期望 {expected_total} 字节，实际收到 {len(response)} 字节"
        )

    return response[3:3 + byte_count]


def _decode_scaled_registers(data, pair_count, label):
    """将“原始值、小数位数”成对的寄存器转换为实际数值。"""
    if len(data) != pair_count * 4:
        raise ValueError(f"{label} 数据区长度异常")

    values = []
    for index in range(pair_count):
        offset = index * 4
        raw = int.from_bytes(data[offset:offset + 2], byteorder="big")
        decimal_places = int.from_bytes(data[offset + 2:offset + 4], byteorder="big")

        if decimal_places > 308:
            raise ValueError(
                f"{label} 第 {index + 1}组小数位数异常：{decimal_places}"
            )

        try:
            values.append(raw / (10 ** decimal_places))
        except (OverflowError, ZeroDivisionError) as exc:
            raise ValueError(f"{label} 第 {index + 1}组数值无法转换") from exc

    return values


def parse_rdo106(response):
    """解析 RDO-106：4 个寄存器，即 8 字节数据区。"""
    data = _checked_pair_registers(response, expected_register_bytes=8)
    do_value, temperature = _decode_scaled_registers(data, 2, "RDO-106")
    return {
        "溶解氧": do_value,
        "温度": temperature,
    }


def parse_cod408(response):
    """解析 COD-408 前 6 个寄存器：COD、温度、浊度。"""
    data = _checked_pair_registers(response, expected_register_bytes=12)
    cod, temperature, turbidity = _decode_scaled_registers(data, 3, "COD-408")
    return {
        "COD": cod,
        "温度": temperature,
        "浊度": turbidity,
    }

def parse_nhn206(response):
    """解析 NHN-206 前 4 个寄存器：氨氮、温度。"""
    data = _checked_pair_registers(response, expected_register_bytes=8)
    nhn, temperature = _decode_scaled_registers(data, 2, "NHN-206")
    return {
        "氨氮": nhn,
        "温度": temperature,
    }


PARSERS = {
    "parse_rdo106": parse_rdo106,
    "parse_cod408": parse_cod408,
    "parse_nhn206": parse_nhn206,
}
