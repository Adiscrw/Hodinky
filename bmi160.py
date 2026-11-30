import time

class BMI160:
    REG_CHIP_ID    = 0x00  # Očekávaná hodnota 0xD1
    REG_ACC_CONF   = 0x40
    REG_ACC_RANGE  = 0x41
    REG_STEP_CNT_0 = 0x78  # Spodní bajt počítadla kroků
    REG_STEP_CONF_0 = 0x7A
    REG_STEP_CONF_1 = 0x7B
    REG_CMD        = 0x7E

    def __init__(self, i2c, address=None):
        self.i2c = i2c
        # Automatická detekce adresy 0x69 nebo 0x68
        if address is not None:
            self.address = address
        else:
            devices = self.i2c.scan()
            if 0x69 in devices:
                self.address = 0x69
            elif 0x68 in devices:
                self.address = 0x68
            else:
                self.address = 0x69

    def _write_reg(self, reg, val):
        self.i2c.writeto_mem(self.address, reg, bytes([val]))

    def _read_reg(self, reg, nbytes=1):
        return self.i2c.readfrom_mem(self.address, reg, nbytes)

    def check_id(self):
        try:
            return self._read_reg(self.REG_CHIP_ID)[0] == 0xD1
        except OSError:
            return False

    def setup_pedometer(self):
        """Inicializuje akcelerometr a zapne hardwarový krokoměr."""
        # 1. Softwarový reset senzoru
        self._write_reg(self.REG_CMD, 0xB6)
        time.sleep_ms(50)

        # 2. Přepnutí akcelerometru do Normal Mode (0x11)
        self._write_reg(self.REG_CMD, 0x11)
        time.sleep_ms(10)

        # 3. Nastavení vzorkování akcelerometru (50 Hz, normální filtr) a rozsahu +-4g
        self._write_reg(self.REG_ACC_CONF, 0x27)
        self._write_reg(self.REG_ACC_RANGE, 0x05)

        # 4. Konfigurace krokoměru pro běžnou chůzi (Normal mode podle datasheetu Bosch)
        # STEP_CONF_0 = 0x15, STEP_CONF_1 = 0x03 (bit 3 = 1 povoluje počítání kroků -> 0x0B)
        self._write_reg(self.REG_STEP_CONF_0, 0x15)
        self._write_reg(self.REG_STEP_CONF_1, 0x0B)

        # 5. Vynulování interního čítače kroků
        self.reset_steps()

    def get_steps(self):
        """Vrátí aktuální počet kroků z 16bitového registru senzoru."""
        try:
            data = self._read_reg(self.REG_STEP_CNT_0, 2)
            return data[0] | (data[1] << 8)
        except OSError:
            return 0

    def reset_steps(self):
        """Vynuluje hardwarové počítadlo kroků v senzoru."""
        try:
            self._write_reg(self.REG_CMD, 0xB2)
        except OSError:
            pass