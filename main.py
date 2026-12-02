# hello.py - micro-gui "Hello world" upraveny pro kulaty displej 240x240
# (rohy displeje jsou oriznute kruhem, proto je obsah umisten ke stredu)
from hardware_setup import ssd  # Vytvori displej - musi byt prvni import
from hardware_setup import i2c, btn_switch, btn_sel
from bmi160 import BMI160
from gui.core.ugui import Screen
from gui.core.writer import CWriter
from gui.core.colors import *
import time
import asyncio
import cmath

from gui.widgets import Label, Button, CloseButton, Dial, Pointer, Slider, Checkbox
from gui.primitives.pushbutton import Pushbutton
import gui.fonts.freesans20 as freesans20
import gui.fonts.arial10 as arial10

from max30102 import MAX30102, MAX30105_PULSE_AMP_MEDIUM

import settings
from settings import SETTINGS, SettingsScreen, MySettings, c, make_writer

# ==================================================================================
#           GLOBALNI STAVY HODINEK
# ==================================================================================

WATCH_STATE = {
    "steps": 0,
    "step_goal": 10000,
    "bmi_ok": False,
}
bmi = BMI160(i2c=i2c)
if bmi.check_id():
    bmi.setup_pedometer()
    WATCH_STATE["bmi_ok"] = True


# ===================================================================================
#           OBRAZOVKY HODINEK, HLAVNI SMYCKA
# ===================================================================================

class WatchScreen(Screen):
    def __init__(self):
        super().__init__()

        wri_big = make_writer(freesans20)
        wri_btn = make_writer(arial10, CYAN)
        if SETTINGS["analog"]:
            # Kruhový ciferník vycentrovaný na displeji 240x240 px (průměr 200 px)
            self.dial = Dial(wri_big, 20, 20, height=200, ticks=12, bdcolor=WHITE, pip=RED)

            # Vytvoření hodinové, minutové a vteřinové ručičky
            self.ptr_hrs = Pointer(self.dial)
            self.ptr_mins = Pointer(self.dial)
            self.ptr_secs = Pointer(self.dial)
            Button(wri_btn, 140, 85, text='Konec', callback=lambda _: Screen.change(StopwatchScreen))
            self.reg_task(self.update_analog(), on_change=False)
        else:
            w = wri_big.stringlen("00:00:00")
            self.lbl_time = Label(wri_big, 70, (240 - w) // 2, w, justify=Label.CENTRE)
            Button(wri_btn, 140, 85, text='Konec', callback=lambda _: Screen.change(StopwatchScreen))
            self.reg_task(self.update_clock(), on_change=False)

    async def update_analog(self):
        while True:
            t = time.localtime()
            hrs = t[3] % 12
            mins = t[4]
            secs = t[5]

            # Výpočet úhlů (12 hodin je nahoře = úhel pi/2 v komplexní rovině)
            angle_s = (cmath.pi / 2) - (secs / 60) * 2 * cmath.pi
            angle_m = (cmath.pi / 2) - ((mins + secs / 60) / 60) * 2 * cmath.pi
            angle_h = (cmath.pi / 2) - ((hrs + mins / 60) / 12) * 2 * cmath.pi

            # Nastavení délky (0.5 až 0.9) a barvy jednotlivých ručiček
            self.ptr_hrs.value(cmath.rect(0.55, angle_h), WHITE)
            self.ptr_mins.value(cmath.rect(0.80, angle_m), YELLOW)
            self.ptr_secs.value(cmath.rect(0.90, angle_s), RED)
            await asyncio.sleep(1)

    async def update_clock(self):
        while True:
            t = time.localtime()
            self.lbl_time.value("{:02d}:{:02d}:{:02d}".format(t[3], t[4], t[5]))
            await asyncio.sleep(1)


settings.DEFAULT_SCREEN = WatchScreen


class StopwatchScreen(Screen):
    def __init__(self):
        super().__init__()
        wri_big = make_writer(freesans20)
        wri_lbl = make_writer(freesans20)
        wri_btn = make_writer(arial10)

        # Stavové proměnné stopek
        self.running = False
        self.start_ticks = 0
        self.elapsed_ms = 0
        self.lap_count = 0

        # 1. Nadpis
        Label(wri_lbl, 25, 95, "STOPKY")

        # 2. Hlavní časomíra uprostřed (vycentrovaná)
        time_w = wri_big.stringlen("00:00.0")
        self.lbl_time = Label(wri_big, 65, (240 - time_w) // 2, time_w, justify=Label.CENTRE)
        self.lbl_time.value("00:00.0")

        # 3. Zobrazení mezičasu (Lap)
        lap_w = wri_lbl.stringlen("Lap 99: 00:00.0")
        self.lbl_lap = Label(wri_lbl, 100, (240 - lap_w) // 2, lap_w, justify=Label.CENTRE, fgcolor=YELLOW)
        self.lbl_lap.value("Pripraveno")

        # 4. Ovládací tlačítka
        self.btn_start = Button(wri_btn, 135, 42, width=72, text="Start", fgcolor=GREEN,
                                callback=self.toggle_start)

        self.btn_lap_rst = Button(wri_btn, 135, 126, width=72, text="Reset", fgcolor=RED,
                                  callback=self.lap_or_reset)

        Button(wri_btn, 175, 80, width=80, text="Dalsi ->", fgcolor=BLUE,
               callback=lambda _: Screen.change(HealthScreen, mode=Screen.REPLACE))

        self.reg_task(self.update_timer(), on_change=True)

    def format_time(self, ms):
        total_tenths = ms // 100
        tenths = total_tenths % 10
        total_secs = total_tenths // 10
        secs = total_secs % 60
        mins = (total_secs // 60) % 100
        return "{:02d}:{:02d}.{:1d}".format(mins, secs, tenths)

    def toggle_start(self, button):
        if not self.running:
            self.start_ticks = time.ticks_diff(time.ticks_ms(), self.elapsed_ms)
            self.running = True
            self.btn_start.text = "Stop"
            self.btn_start.fgcolor = RED
            self.btn_lap_rst.text = "Lap"
            self.btn_lap_rst.fgcolor = YELLOW
        else:
            self.elapsed_ms = time.ticks_diff(time.ticks_ms(), self.start_ticks)
            self.running = False
            self.btn_start.text = "Start"
            self.btn_start.fgcolor = GREEN
            self.btn_lap_rst.text = "Reset"
            self.btn_lap_rst.fgcolor = RED

    def lap_or_reset(self, button):
        if self.running:
            self.lap_count += 1
            current_ms = time.ticks_diff(time.ticks_ms(), self.start_ticks)
            self.lbl_lap.value("Lap {}: {}".format(self.lap_count, self.format_time(current_ms)))
        else:
            self.elapsed_ms = 0
            self.lap_count = 0
            self.lbl_time.value("00:00.0")
            self.lbl_lap.value("Vynulovano")

    async def update_timer(self):
        while True:
            if self.running:
                current_ms = time.ticks_diff(time.ticks_ms(), self.start_ticks)
                self.lbl_time.value(self.format_time(current_ms))
            await asyncio.sleep_ms(100)


class HealthScreen(Screen):
    def __init__(self):
        super().__init__()
        wri_big = make_writer(freesans20)
        wri_lbl = make_writer(freesans20)
        wri_btn = make_writer(arial10)

        # Nadpis obrazovky
        Label(wri_lbl, 25, 75, "ZDRAVI & TEP")

        # Dynamické popisky pro hodnoty
        self.lbl_bpm = Label(wri_big, 55, 45, 150, justify=Label.CENTRE, fgcolor=RED)
        self.lbl_bpm.value("Tep: -- BPM")

        self.lbl_spo2 = Label(wri_big, 90, 45, 150, justify=Label.CENTRE, fgcolor=BLUE)
        self.lbl_spo2.value("SpO2: -- %")

        self.lbl_status = Label(wri_lbl, 125, 35, 170, justify=Label.CENTRE, fgcolor=YELLOW)
        self.lbl_status.value("Prilozte prst...")

        # Navigační tlačítka
        Button(wri_btn, 160, 125, width=70, text="Dalsi ->", fgcolor=BLUE,
               callback=lambda _: Screen.change(WatchScreen, mode=Screen.REPLACE))
        Button(wri_btn, 160, 45, width=70, text="<- Zpet", fgcolor=YELLOW,
               callback=lambda _: Screen.change(StopwatchScreen, mode=Screen.REPLACE))

        self.reg_task(self.measure_health(), on_change=True)

    async def measure_health(self):
        sensor = None
        try:
            sensor = MAX30102(i2c=i2c)
            if not sensor.check_part_id():
                self.lbl_status.value("Chyba senzoru!")
                return

            # Hardwarové převzorkování (400 Hz / 8 = 50 vzorků za sekundu)
            sensor.setup_sensor()
            sensor.set_sample_rate(400)
            sensor.set_fifo_average(8)
            sensor.set_active_leds_amplitude(0x3F)

            # Proměnné pásmového filtru
            ir_dc = 0.0
            red_dc = 0.0
            ir_filt = 0.0
            red_filt = 0.0
            prev_ir = 0.0

            # Proměnné pro ustálení, detekci vrcholu a výpočet AC amplitudy
            settle_samples = 0
            ir_min = 0.0
            ir_max = 0.0
            red_min = 0.0
            red_max = 0.0
            peak_env = 50.0
            rising = False
            last_beat = 0
            touch_start = 0
            values_shown = False
            last_status = "Prilozte prst..."

            beats = []
            spo2_buf = []

            while True:
                sensor.check()

                while sensor.available():
                    red = sensor.pop_red_from_storage()
                    ir = sensor.pop_ir_from_storage()
                    now = time.ticks_ms()

                    if ir < 50000:
                        if last_status != "Prilozte prst...":
                            last_status = "Prilozte prst..."
                            self.lbl_status.value(last_status)
                            self.lbl_bpm.value("Tep: -- BPM")
                            self.lbl_spo2.value("SpO2: -- %")
                        settle_samples = 0
                        ir_min = 0.0
                        ir_max = 0.0
                        red_min = 0.0
                        red_max = 0.0
                        prev_ir = 0.0
                        ir_dc = 0.0
                        red_dc = 0.0
                        ir_filt = 0.0
                        red_filt = 0.0
                        peak_env = 50.0
                        rising = False
                        last_beat = 0
                        touch_start = 0
                        values_shown = False
                        beats.clear()
                        spo2_buf.clear()
                        continue

                    if touch_start == 0:
                        touch_start = now

                    if last_status != "Merim...":
                        last_status = "Merim..."
                        self.lbl_status.value(last_status)

                    # Fáze 1: Ustálení po dotyku prstu (prvních 40 vzorků = 0,8 s)
                    # Rychle srovná DC složku, aby skok z přiložení prstu nevytvořil falešný tep
                    if settle_samples < 40:
                        if settle_samples == 0:
                            ir_dc = float(ir)
                            red_dc = float(red)
                        else:
                            ir_dc = 0.80 * ir_dc + 0.20 * ir
                            red_dc = 0.80 * red_dc + 0.20 * red
                        ir_filt = 0.65 * ir_filt + 0.35 * (ir - ir_dc)
                        red_filt = 0.65 * red_filt + 0.35 * (red - red_dc)
                        prev_ir = ir_filt
                        settle_samples += 1
                        continue

                    # Fáze 2: Horní propust (odstranění DC složky a pomalého pohybu)
                    ir_dc = 0.95 * ir_dc + 0.05 * ir
                    red_dc = 0.95 * red_dc + 0.05 * red
                    ir_ac = ir - ir_dc
                    red_ac = red - red_dc

                    # Dolní propust (odstranění vysokofrekvenčního šumu)
                    ir_filt = 0.65 * ir_filt + 0.35 * ir_ac
                    red_filt = 0.65 * red_filt + 0.35 * red_ac

                    # Sledování minima a maxima vlny v aktuálním tepovém cyklu
                    if ir_filt < ir_min:
                        ir_min = ir_filt
                    if ir_filt > ir_max:
                        ir_max = ir_filt
                    if red_filt < red_min:
                        red_min = red_filt
                    if red_filt > red_max:
                        red_max = red_filt

                    # Postupný pokles obálky zabrání zamrznutí prahu při slabším pulzu
                    peak_env = max(40.0, peak_env * 0.996)
                    threshold = max(22.0, peak_env * 0.45)

                    elapsed = time.ticks_diff(now, touch_start)

                    if ir_filt > threshold and ir_filt > prev_ir:
                        rising = True
                    elif rising and ir_filt < prev_ir:
                        rising = False

                        ac_ir_span = ir_max - ir_min
                        ac_red_span = red_max - red_min

                        # Ignoruje pohybové rázy (> 2500) i mikrošum (<= 20)
                        if 20 < ac_ir_span < 2500:
                            peak_env = 0.75 * peak_env + 0.25 * (ac_ir_span * 0.5)

                            if last_beat == 0 or time.ticks_diff(now, last_beat) >= 1600:
                                last_beat = now
                            else:
                                delta = time.ticks_diff(now, last_beat)
                                if delta > 330:  # Max ~180 BPM
                                    last_beat = now
                                    bpm = 60000.0 / delta
                                    beats.append(bpm)
                                    if len(beats) > 7:
                                        beats.pop(0)

                                    if ac_red_span > 10 and ir_dc > 0 and red_dc > 0:
                                        r = (ac_red_span / red_dc) / (ac_ir_span / ir_dc)
                                        spo2 = max(85.0, min(100.0, 104.0 - 17.0 * r))
                                        spo2_buf.append(spo2)
                                        if len(spo2_buf) > 5:
                                            spo2_buf.pop(0)

                                    # Vypisujeme až po uplynutí 4 sekund od přiložení prstu
                                    if elapsed >= 12000:
                                        sorted_beats = sorted(beats)
                                        med_bpm = int(sorted_beats[len(sorted_beats) // 2])
                                        self.lbl_bpm.value(f"Tep: {med_bpm} BPM")
                                        if spo2_buf:
                                            avg_spo2 = int(sum(spo2_buf) / len(spo2_buf))
                                            self.lbl_spo2.value(f"SpO2: {avg_spo2} %")
                                        values_shown = True

                        # Reset minim a maxim pro další tep
                        ir_min = ir_filt
                        ir_max = ir_filt
                        red_min = red_filt
                        red_max = red_filt

                    # Pokud 4 s právě uplynuly mezi dvěma údery, vypiš hned hodnotu z pozadí
                    if elapsed >= 12000 and not values_shown and beats:
                        sorted_beats = sorted(beats)
                        med_bpm = int(sorted_beats[len(sorted_beats) // 2])
                        self.lbl_bpm.value(f"Tep: {med_bpm} BPM")
                        if spo2_buf:
                            avg_spo2 = int(sum(spo2_buf) / len(spo2_buf))
                            self.lbl_spo2.value(f"SpO2: {avg_spo2} %")
                        values_shown = True

                    prev_ir = ir_filt

                await asyncio.sleep_ms(20)
        except OSError:
            self.lbl_status.value("Senzor odpojen!")
        finally:
            if sensor is not None:
                try:
                    sensor.shutdown()
                except OSError:
                    pass


class StepsScreen(Screen):
    def __init__(self):
        super().__init__()
        wri_title = make_writer(arial10, CYAN)
        wri_big = make_writer(freesans20, GREEN)
        wri_sub = make_writer(arial10, YELLOW)
        wri_btn = make_writer(arial10)

        # Nadpis obrazovky
        Label(wri_title, 28, 92, "KROKY")

        # Hlavní číslo počtu kroků (vycentrované)
        self.lbl_steps = Label(wri_big, 65, 35, 170, justify=Label.CENTRE)

        # Orientační vzdálenost v km (cca 0.75 m na krok) a cíl
        self.lbl_info = Label(wri_sub, 102, 30, 180, justify=Label.CENTRE)

        # Tlačítka pro ovládání enkodérem a tlačítkem SELECT
        Button(wri_btn, 145, 45, width=68, text="Reset", fgcolor=c(RED),
               callback=self.on_reset_steps)
        Button(wri_btn, 145, 127, width=68, text="Hodiny", fgcolor=c(CYAN),
               callback=lambda _: Screen.change(WatchScreen, mode=Screen.REPLACE))

        # Aktualizace zobrazení na obrazovce (zastaví se při odchodu z obrazovky)
        self.reg_task(self.update_ui(), on_change=True)

    def on_reset_steps(self, _):
        if WATCH_STATE["bmi_ok"]:
            bmi.reset_steps()
        WATCH_STATE["steps"] = 0
        self.refresh_values()

    def refresh_values(self):
        if not WATCH_STATE["bmi_ok"]:
            self.lbl_steps.value("Chyba BMI160")
            self.lbl_info.value("Zkontrolujte I2C")
            return

        steps = WATCH_STATE["steps"]
        dist_km = (steps * 0.75) / 1000
        self.lbl_steps.value(f"{steps}")
        self.lbl_info.value(f"{dist_km:.2f} km / cil {WATCH_STATE['step_goal']}")

    async def update_ui(self):
        while True:
            self.refresh_values()
            await asyncio.sleep(1)


# ===================================================================================
#           Obrazovka pro listovani obrazovkami
# ===================================================================================

class ScreenSelectScreen(Screen):
    def __init__(self, return_cls=WatchScreen):
        super().__init__()
        self.return_cls = return_cls
        wri_lbl = make_writer(freesans20)
        wri_btn = make_writer(arial10)

        Label(wri_lbl, 25, 62, "VYBER OBRAZOVKY")

        # Otáčením enkodéru se posouvá fokus mezi těmito položkami,
        # stiskem Tlačítka 1 (SEL) se zvolená obrazovka okamžitě otevře.
        Button(wri_btn, 60, 45, width=100, height=20, text="Hodiny", fgcolor=CYAN,
               callback=lambda _: Screen.change(WatchScreen, mode=Screen.REPLACE))
        Button(wri_btn, 90, 45, width=100, height=20, text="Stopky", fgcolor=YELLOW,
               callback=lambda _: Screen.change(StopwatchScreen, mode=Screen.REPLACE))
        Button(wri_btn, 120, 45, width=100, height=20, text="Zdravi", fgcolor=GREEN,
               callback=lambda _: Screen.change(HealthScreen, mode=Screen.REPLACE))
        Button(wri_btn, 150, 45, width=100, height=20, text="Kroky",
               callback=lambda _: Screen.change(StepsScreen, mode=Screen.REPLACE))


# =============================================================================
#           Globalni obsluha tlacitek
# =============================================================================

def toggle_screen_selector():
    current = Screen.current_screen
    if isinstance(current, ScreenSelectScreen):
        Screen.change(current.return_cls, mode=Screen.REPLACE)
    else:
        return_cls = type(current) if current is not None else WatchScreen
        Screen.change(ScreenSelectScreen, mode=Screen.REPLACE, kwargs={"return_cls": return_cls})


def toggle_settings():
    current = Screen.current_screen
    if isinstance(current, SettingsScreen):
        current.close_settings()
    else:
        if isinstance(current, ScreenSelectScreen):
            ret = current.return_cls
        else:
            ret = type(current) if current is not None else WatchScreen
        if ret is SettingsScreen:
            ret = WatchScreen
        Screen.change(SettingsScreen, mode=Screen.REPLACE, kwargs={"return_cls": ret})


async def handle_switch_press():
    # Krátké okno (80 ms) zachytí současný stisk select + switch_to_change
    await asyncio.sleep_ms(80)
    if btn_sel.value() == 0:
        toggle_settings()
    else:
        toggle_screen_selector()


def on_switch_trigger():
    asyncio.create_task(handle_switch_press())


pb_switch = Pushbutton(btn_switch)
pb_switch.press_func(on_switch_trigger)  # type: ignore

# Spuštění hodinek
Screen.change(WatchScreen)


