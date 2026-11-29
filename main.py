# hello.py - micro-gui "Hello world" upraveny pro kulaty displej 240x240
# (rohy displeje jsou oriznute kruhem, proto je obsah umisten ke stredu)
from hardware_setup import ssd  # Vytvori displej - musi byt prvni import
from hardware_setup import i2c
from hardware_setup import btn_switch,btn_sel
from gui.core.ugui import Screen
from gui.core.writer import CWriter
from gui.core.colors import *
import time
import asyncio
import cmath

from gui.widgets import Label, Button,CloseButton,Dial,Pointer,Slider,Checkbox
from gui.primitives.pushbutton import Pushbutton
import gui.fonts.freesans20 as freesans20
import gui.fonts.arial10 as arial10

from max30102 import MAX30102, MAX30105_PULSE_AMP_MEDIUM

import settings
from settings import SETTINGS, SettingsScreen, c, make_writer





#===================================================================================
#           OBRAZOVKY HODINEK, HLAVNI SMYCKA
#===================================================================================

class WatchScreen(Screen):
    def __init__(self):
        super().__init__()

        #wri = CWriter(ssd, arial10, WHITE, BLACK, verbose=False)
        wri_big = make_writer(freesans20)
        wri_btn = make_writer(arial10, CYAN)
        if SETTINGS["analog"]:
        # Kruhový ciferník vycentrovaný na displeji 240x240 px (průměr 200 px)
            self.dial = Dial(wri_big, 20, 20, height=200, ticks=12, bdcolor=WHITE, pip=RED)
            
            # Vytvoření hodinové, minutové a vteřinové ručičky[cite: 4]
            self.ptr_hrs = Pointer(self.dial)
            self.ptr_mins = Pointer(self.dial)
            self.ptr_secs = Pointer(self.dial)
            Button(wri_btn, 140, 85, text='Konec', callback=lambda _: Screen.change(StopwatchScreen))
            self.reg_task(self.update_analog(),on_change=False)
        else:
            w = wri_big.stringlen("00:00:00")
            self.lbl_time = Label(wri_big, 70, (240 - w) // 2, w, justify=Label.CENTRE)
            Button(wri_btn, 140, 85, text='Konec', callback=lambda _: Screen.change(StopwatchScreen))
            self.reg_task(self.update_clock(),on_change=False)

        #self.reg_task(self.update_clock(),on_change=False)

              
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

            # Nastavení délky (0.5 až 0.9) a barvy jednotlivých ručiček[cite: 4]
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
        #wri_btn = CWriter(ssd, arial10, WHITE, BLACK, verbose=False)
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

        # 4. Ovládací tlačítka (pořadí určuje tab-order pro NXT a PREV)
        # První tlačítko má rovnou fokus (stisk SEL okamžitě spustí/zastaví stopky)
        self.btn_start = Button(wri_btn, 135, 42, width=72, text="Start", fgcolor=GREEN,
                                callback=self.toggle_start)
        
        # Druhé tlačítko slouží pro mezičas (když běží) nebo vynulování (když stojí)
        self.btn_lap_rst = Button(wri_btn, 135, 126, width=72, text="Reset", fgcolor=RED,
                                  callback=self.lap_or_reset)

        # Třetí tlačítko pro přechod na další obrazovku v kruhu
        Button(wri_btn, 175, 80, width=80, text="Dalsi ->", fgcolor=BLUE,
               callback=lambda _: Screen.change(HealthScreen, mode=Screen.REPLACE))

        # Úloha na pozadí pro překreslování času (on_change=True ji zastaví při odchodu)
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
            # Spuštění (odečte již naměřený čas pro plynulé pokračování po pauze)
            self.start_ticks = time.ticks_diff(time.ticks_ms(), self.elapsed_ms)
            self.running = True
            self.btn_start.text = "Stop"
            self.btn_start.fgcolor = RED
            self.btn_lap_rst.text = "Lap"
            self.btn_lap_rst.fgcolor = YELLOW
        else:
            # Pozastavení
            self.elapsed_ms = time.ticks_diff(time.ticks_ms(), self.start_ticks)
            self.running = False
            self.btn_start.text = "Start"
            self.btn_start.fgcolor = GREEN
            self.btn_lap_rst.text = "Reset"
            self.btn_lap_rst.fgcolor = RED

    def lap_or_reset(self, button):
        if self.running:
            # Uložení mezičasu za běhu
            self.lap_count += 1
            current_ms = time.ticks_diff(time.ticks_ms(), self.start_ticks)
            self.lbl_lap.value("Lap {}: {}".format(self.lap_count, self.format_time(current_ms)))
        else:
            # Vynulování při zastavených stopkách
            self.elapsed_ms = 0
            self.lap_count = 0
            self.lbl_time.value("00:00.0")
            self.lbl_lap.value("Vynulovano")

    async def update_timer(self):
        while True:
            if self.running:
                current_ms = time.ticks_diff(time.ticks_ms(), self.start_ticks)
                self.lbl_time.value(self.format_time(current_ms))
            # Obnovovací frekvence 10 Hz (každých 100 ms stačí pro desetiny sekundy)
            await asyncio.sleep_ms(100)

class HealthScreen(Screen):
    def __init__(self):
        super().__init__()
        # wri_big = CWriter(ssd, freesans20, WHITE, BLACK, verbose=False)
        # wri_lbl = CWriter(ssd, arial10, GREEN, BLACK, verbose=False)
        # wri_btn = CWriter(ssd, arial10, WHITE, BLACK, verbose=False)

        wri_big = make_writer(freesans20)
        wri_lbl = make_writer(freesans20)
        wri_btn = make_writer(arial10)

        # Nadpis obrazovky
        Label(wri_lbl, 25, 75, "ZDRAVI & TEP")

        # Dynamické popisky pro hodnoty (pevně definovaná šířka pro čisté překreslení)
        self.lbl_bpm = Label(wri_big, 55, 45, 150, justify=Label.CENTRE, fgcolor=RED)
        self.lbl_bpm.value("Tep: -- BPM")

        self.lbl_spo2 = Label(wri_big, 90, 45, 150, justify=Label.CENTRE, fgcolor=BLUE)
        self.lbl_spo2.value("SpO2: -- %")

        self.lbl_status = Label(wri_lbl, 125, 35, 170, justify=Label.CENTRE, fgcolor=YELLOW)
        self.lbl_status.value("Prilozte prst...")

        # Navigační tlačítka (stejná logika jako u hodin)
        Button(wri_btn, 160, 125, width=70, text="Dalsi ->", fgcolor=BLUE,
               callback=lambda _: Screen.change(WatchScreen, mode=Screen.REPLACE))
        Button(wri_btn, 160, 45, width=70, text="<- Zpet", fgcolor=YELLOW,
               callback=lambda _: Screen.change(StopwatchScreen, mode=Screen.REPLACE))

        # Spuštění měření na pozadí (on_change=True úlohu ukončí při odchodu z obrazovky)
        self.reg_task(self.measure_health(), on_change=True)

    async def measure_health(self):
        sensor = None
        try:
            sensor = MAX30102(i2c=i2c)
            if not sensor.check_part_id():
                self.lbl_status.value("Chyba senzoru!")
                return

            # Hardwarové převzorkování (400 Hz / 8 = 50 čistých vzorků za sekundu)
            sensor.setup_sensor()
            sensor.set_sample_rate(400)
            sensor.set_fifo_average(8)
            sensor.set_active_leds_amplitude(MAX30105_PULSE_AMP_MEDIUM)

            # Proměnné pásmového filtru
            ir_dc = 0.0
            red_dc = 0.0
            ir_filt = 0.0
            red_filt = 0.0
            prev_ir = 0.0

            # Proměnné pro detekci vrcholu a výpočet AC amplitudy
            ir_min = 0.0
            ir_max = 0.0
            red_min = 0.0
            red_max = 0.0
            peak_env = 300.0
            rising = False
            last_beat = time.ticks_ms()

            beats = []
            spo2_buf = []

            while True:
                sensor.check()

                while sensor.available():
                    red = sensor.pop_red_from_storage()
                    ir = sensor.pop_ir_from_storage()

                    if ir < 50000:
                        self.lbl_status.value("Prilozte prst...")
                        self.lbl_bpm.value("Tep: -- BPM")
                        self.lbl_spo2.value("SpO2: -- %")
                        ir_min = 0.0
                        ir_max = 0.0
                        red_min = 0.0
                        red_max = 0.0
                        prev_ir = 0.0
                        ir_dc = 0.0
                        red_dc = 0.0
                        ir_filt = 0.0
                        red_filt = 0.0
                        peak_env = 300.0
                        rising = False
                        beats.clear()
                        spo2_buf.clear()
                        continue

                    self.lbl_status.value("Merim...")

                    # Inicializace DC složky při prvním dotyku prstu
                    if ir_dc == 0.0:
                        ir_dc = float(ir)
                        red_dc = float(red)
                        continue

                    # 1. Horní propust (odstranění DC složky a pohybu prstu)
                    ir_dc = 0.95 * ir_dc + 0.05 * ir
                    red_dc = 0.95 * red_dc + 0.05 * red
                    ir_ac = ir - ir_dc
                    red_ac = red - red_dc

                    # 2. Dolní propust (odstranění vysokofrekvenčního digitálního šumu)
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

                    # 3. Adaptivní práh a detekce vrcholu pulzní vlny
                    threshold = max(120.0, peak_env * 0.45)

                    if ir_filt > threshold and ir_filt > prev_ir:
                        rising = True
                    elif rising and ir_filt < prev_ir:
                        # Právě jsme přešli přes lokální maximum (vrchol tepu)
                        rising = False
                        now = time.ticks_ms()
                        delta = time.ticks_diff(now, last_beat)

                        if 315 < delta < 1500:  # Rozsah 40 až 190 BPM
                            last_beat = now
                            bpm = 60000.0 / delta
                            beats.append(bpm)
                            if len(beats) > 7:
                                beats.pop(0)

                            # Medián z posledních měření (odolný proti ojedinělému šumu)
                            sorted_beats = sorted(beats)
                            med_bpm = int(sorted_beats[len(sorted_beats) // 2])
                            self.lbl_bpm.value(f"Tep: {med_bpm} BPM")

                            # 4. Výpočet SpO2 z AC/DC poměru
                            ac_ir_span = ir_max - ir_min
                            ac_red_span = red_max - red_min
                            if ac_ir_span > 50 and ir_dc > 0 and red_dc > 0:
                                peak_env = 0.8 * peak_env + 0.2 * (ac_ir_span * 0.5)
                                r = (ac_red_span / red_dc) / (ac_ir_span / ir_dc)
                                spo2 = max(85.0, min(100.0, 104.0 - 17.0 * r))
                                spo2_buf.append(spo2)
                                if len(spo2_buf) > 5:
                                    spo2_buf.pop(0)
                                avg_spo2 = int(sum(spo2_buf) / len(spo2_buf))
                                self.lbl_spo2.value(f"SpO2: {avg_spo2} %")

                        # Reset minim a maxim pro další tep
                        ir_min = ir_filt
                        ir_max = ir_filt
                        red_min = red_filt
                        red_max = red_filt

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

#===================================================================================
#           Obrazovka pro listovani obrazovkami
#===================================================================================

class ScreenSelectScreen(Screen):
    def __init__(self, return_cls=WatchScreen):
        super().__init__()
        self.return_cls = return_cls
        # wri_lbl = CWriter(ssd, arial10, YELLOW, BLACK, verbose=False)
        # wri_btn = CWriter(ssd, freesans20, WHITE, BLACK, verbose=False)
        wri_lbl = make_writer(arial10)
        wri_btn = make_writer(freesans20)

        Label(wri_lbl, 25, 62, "VYBER OBRAZOVKY")

        # Otáčením enkodéru se posouvá fokus mezi těmito položkami,
        # stiskem Tlačítka 1 (SEL) se zvolená obrazovka okamžitě otevře.
        Button(wri_btn, 60, 55, width=130, height=32, text="Hodiny", fgcolor=CYAN,
               callback=lambda _: Screen.change(WatchScreen, mode=Screen.REPLACE))
        Button(wri_btn, 102, 55, width=130, height=32, text="Stopky", fgcolor=YELLOW,
               callback=lambda _: Screen.change(StopwatchScreen, mode=Screen.REPLACE))
        Button(wri_btn, 144, 55, width=130, height=32, text="Zdravi", fgcolor=GREEN,
               callback=lambda _: Screen.change(HealthScreen, mode=Screen.REPLACE))

#===================================================================================
#           Settings obrazovka, nastavuju hodinky  
# ==================================================================================          
# class SettingsScreen(Screen):
#     def __init__(self):
#         super().__init__()
#         wri_lbl = CWriter(ssd, arial10, CYAN, BLACK, verbose=False)
#         wri_val = CWriter(ssd, arial10, WHITE, BLACK, verbose=False)

#         Label(wri_lbl, 25, 85, "NASTAVENI")

#         Label(wri_val, 60, 40, "Jas:")
#         Slider(wri_val, 55, 85, width=100, height=20, value=0.8,
#                callback=lambda s: print("Jas:", int(s.value() * 100), "%"))

#         Label(wri_val, 100, 40, "Vibrace:")
#         Checkbox(wri_val, 98, 110, value=True,
#                  callback=lambda cb: print("Vibrace:", cb.value()))

#         Button(wri_val, 145, 80, width=80, text="Hotovo", fgcolor=GREEN,
#                callback=lambda _: Screen.change(WatchScreen, mode=Screen.REPLACE))

#=============================================================================
#           Globalni obsluha tlacitek
#=============================================================================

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



