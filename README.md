# 水质传感器 Modbus RTU 命令行测试工具

支持 RDO-106、COD-408 和 NHN-206，不提供 GUI。

## 安装与运行

```powershell
cd d:\data\vs-code-project\rs485-test
python -m pip install -r requirements.txt
python main.py
```

也可以运行旧入口：

```powershell
python simple.py
```

## 文件结构

- `main.py`：命令行菜单、串口选择、设备地址输入和读取循环
- `device_config.py`：设备配置集中管理
- `modbus.py`：CRC、报文生成、串口收发和响应校验
- `parser.py`：RDO-106、COD-408、NHN-206 数据解析
- `requirements.txt`：Python依赖

## 注意

- 地址支持十进制（如 `9`）或十六进制（如 `0x09`）。
- 地址确认时可选择自动扫描，程序会从地址 1 扫描到 254，找到第一个有效 Modbus 响应后停止。
- 如果扫描地址与现有型号默认地址一致，程序自动切换型号；无法匹配时会提示手动选择型号。
- 有效地址范围为 1～254。
- COD-408 只读取前 6 个寄存器（0x0000～0x0005），不读取 BOD、TOC。
- 说明书未明确浊度单位时，本程序按 `NTU` 显示，实际单位以设备技术参数为准。
