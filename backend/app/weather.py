import threading
import time
from typing import Dict, Optional

import wiringpi

REG_START = 500
REG_COUNT = 14  # 500-513 inclusive


def _crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


class WeatherStation:
    def __init__(self, port: str = "/dev/ttyS5", baudrate: int = 4800, address: int = 1, poll_interval: float = 1.0) -> None:
        self.port = port
        self.baudrate = baudrate
        self.address = address
        self.poll_interval = poll_interval
        self.fd: Optional[int] = None
        self.last_data: Optional[Dict[str, float]] = None
        self.last_timestamp: Optional[float] = None
        self.running = False
        self.thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self.running:
            return
        try:
            self.fd = wiringpi.serialOpen(self.port, self.baudrate)
        except Exception:
            self.fd = None
        if self.fd is None or self.fd < 0:
            return
        wiringpi.serialFlush(self.fd)
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.running = False
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1)
        if self.fd is not None:
            try:
                wiringpi.serialClose(self.fd)
            except Exception:
                pass
            self.fd = None

    def _loop(self) -> None:
        while self.running:
            try:
                self._poll_once()
            except Exception:
                self.last_data = None
            time.sleep(self.poll_interval)

    def _poll_once(self) -> None:
        if self.fd is None or self.fd < 0:
            self.last_data = None
            return
        request = self._build_request()
        wiringpi.serialFlush(self.fd)
        for b in request:
            wiringpi.serialPutchar(self.fd, b)
        expected_len = 1 + 1 + 1 + REG_COUNT * 2 + 2
        deadline = time.time() + 0.5
        buf = bytearray()
        while time.time() < deadline and len(buf) < expected_len:
            if wiringpi.serialDataAvail(self.fd) > 0:
                ch = wiringpi.serialGetchar(self.fd)
                if ch >= 0:
                    buf.append(ch & 0xFF)
            else:
                time.sleep(0.005)
        if len(buf) < expected_len:
            self.last_data = None
            return
        if not self._validate_response(buf):
            self.last_data = None
            return
        regs = self._parse_regs(buf[3:-2])
        self.last_data = regs
        self.last_timestamp = time.time()

    def _build_request(self) -> bytes:
        payload = bytearray()
        payload.append(self.address & 0xFF)
        payload.append(0x03)
        payload.append((REG_START >> 8) & 0xFF)
        payload.append(REG_START & 0xFF)
        payload.append((REG_COUNT >> 8) & 0xFF)
        payload.append(REG_COUNT & 0xFF)
        crc = _crc16(payload)
        payload.append(crc & 0xFF)
        payload.append((crc >> 8) & 0xFF)
        return bytes(payload)

    def _validate_response(self, buf: bytearray) -> bool:
        if len(buf) < 5:
            return False
        addr, func, byte_count = buf[0], buf[1], buf[2]
        if addr != self.address or func != 0x03 or byte_count != REG_COUNT * 2:
            return False
        data = bytes(buf[:-2])
        recv_crc = buf[-2] | (buf[-1] << 8)
        calc_crc = _crc16(data)
        return recv_crc == calc_crc

    def _parse_regs(self, data_bytes: bytes) -> Dict[str, float]:
        regs = []
        for i in range(0, len(data_bytes), 2):
            regs.append((data_bytes[i] << 8) | data_bytes[i + 1])
        mapping = {
            "wind_speed": regs[0] / 100.0,
            "wind_direction": regs[3],
            "humidity": regs[4] / 10.0,
            "temperature": self._to_signed(regs[5]) / 10.0,
            "noise": regs[6] / 10.0,
            "pm25": regs[7],
            "pm10": regs[8],
            "pressure": regs[9] / 10.0,
            "illuminance": regs[12] * 100.0,
            "rainfall": regs[13] / 10.0,
        }
        return mapping

    def _to_signed(self, value: int) -> int:
        return value - 0x10000 if value & 0x8000 else value

    def get_latest(self) -> Optional[Dict[str, float]]:
        return None if self.last_data is None else dict(self.last_data)
