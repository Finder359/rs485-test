"""离线模拟串口，验证全地址扫描逻辑。"""

from modbus import append_crc, scan_modbus_addresses


class MockSerial:
    def __init__(self, available_address):
        self.available_address = available_address
        self.queue = b""

    def reset_input_buffer(self):
        pass

    def reset_output_buffer(self):
        pass

    def write(self, request):
        address = request[0]
        if address == self.available_address:
            self.queue = append_crc(bytes((address, 0x03, 0x02, 0x00, 0x01)))
        else:
            self.queue = b""
        return len(request)

    def flush(self):
        pass

    def read(self, length):
        value = self.queue[:length]
        self.queue = self.queue[length:]
        return value


if __name__ == "__main__":
    mock = MockSerial(0x09)
    found = scan_modbus_addresses(mock, timeout=0.01)
    print("扫描结果：", found)
    assert found == 0x09
