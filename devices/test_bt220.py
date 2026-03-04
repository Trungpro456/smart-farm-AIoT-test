#!/usr/bin/env python3
from pymodbus.client.sync import ModbusSerialClient
import sqlite3
import time
import sys

# ================== CẤU HÌNH ==================
PORT_NAME = '/dev/ttyUSB0'
SLAVE_ID  = 1
DB_NAME   = "app/database/main.db"
READ_INTERVAL = 1.0
# ==============================================

client = ModbusSerialClient(
    method='rtu',
    port=PORT_NAME,
    baudrate=9600,
    parity='E',
    stopbits=1,
    bytesize=8,
    timeout=1
)

# ================== ĐỊA CHỈ MODBUS ==================
ADDR_READ_FREQ    = 12288    # Tần số đặt (*100)
ADDR_READ_CURRENT = 12291    # Dòng điện (*10)

ADDR_WRITE_FREQ   = 8193     # Ghi tần số (*100)
ADDR_RUN_COMMAND  = 8192     # RUN / STOP

CMD_RUN  = 1
CMD_STOP = 0

# ================== DATABASE ==================
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS INVTG20 (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            TanSo INTEGER NOT NULL,
            DongDien REAL NOT NULL,
            ThoiGian DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    return conn

def insert_data(conn, freq, current):
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO INVTG20 (TanSo, DongDien)
        VALUES (?, ?)
    """, (int(freq), current))
    conn.commit()

def get_device_control(conn):
    cursor = conn.cursor()
    cursor.execute("""
        SELECT device_status, bien_tan
        FROM Devices
        ORDER BY ThoiGian DESC
        LIMIT 1
    """)
    return cursor.fetchone()

# ================== MAIN ==================
def main():
    if not client.connect():
        print("❌ Không kết nối được Modbus RTU")
        sys.exit(1)

    print(f"✅ Đã kết nối Modbus RTU tại {PORT_NAME}")

    conn = init_db()

    last_status = None
    last_freq   = None

    try:
        while True:
            # ====== ĐỌC BIẾN TẦN ======
            rr = client.read_holding_registers(ADDR_READ_FREQ, 4, unit=SLAVE_ID)
            if not rr.isError():
                freq = rr.registers[0] / 100.0
                current = rr.registers[3] / 10.0

                print(f"📊 SetF={freq:.2f} Hz | I={current:.2f} A")
                insert_data(conn, freq, current)
            else:
                print("❌ Lỗi đọc Modbus")

            # ====== ĐIỀU KHIỂN TỪ DATABASE ======
            control = get_device_control(conn)
            if control:
                device_status, bien_tan = control

                if device_status != last_status or bien_tan != last_freq:

                    if device_status == "ON":
                        freq_value = int(bien_tan * 100)

                        # Ghi tần số
                        client.write_register(
                            ADDR_WRITE_FREQ,
                            freq_value,
                            unit=SLAVE_ID
                        )

                        # RUN
                        client.write_register(
                            ADDR_RUN_COMMAND,
                            CMD_RUN,
                            unit=SLAVE_ID
                        )

                        print(f"▶️ RUN | Set F={bien_tan} Hz")

                    elif device_status == "OFF":
                        # STOP motor
                        client.write_register(
                            ADDR_RUN_COMMAND,
                            CMD_STOP,
                            unit=SLAVE_ID
                        )

                        # Reset tần số về 0
                        client.write_register(
                            ADDR_WRITE_FREQ,
                            0,
                            unit=SLAVE_ID
                        )

                        print("⛔ STOP | Reset tần số về 0 Hz")

                    last_status = device_status
                    last_freq   = bien_tan

            time.sleep(READ_INTERVAL)

    except KeyboardInterrupt:
        print("\n⛔ Dừng chương trình")

    finally:
        conn.close()
        client.close()
        print("🔌 Đã đóng kết nối Modbus")

# ================== START ==================
if __name__ == "__main__":
    main()
