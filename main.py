# hello.py - micro-gui "Hello world" upraveny pro kulaty displej 240x240
# (rohy displeje jsou oriznute kruhem, proto je obsah umisten ke stredu)
from hardware_setup import ssd  # Vytvori displej - musi byt prvni import
from hardware_setup import i2c,btn_switch,btn_sel
from bmi160 import BMI160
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
from settings import SETTINGS,SettingsScreen, MySettings, c, make_writer

#==================================================================================
#           GLOBALNI STAVY ODINEK
#==================================================================================

WATCH_STATE = {
    "steps": 0,
    "step_goal": 10000,
    "bmi_ok": False,
}
bmi = BMI160(i2c=i2c)
if bmi.check_id():
    bmi.setup_pedometer()
    WATCH_STATE["bmi_ok"] = True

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
               callback=lambda _: Screen.change(StepsScreen, mode=Screen.REPLACE))

        # Spuštění měření na pozadí (on_change=True úlohu ukončí při odchodu z obrazovky)
        self.reg_task(self.measure_health(), on_change=True)

    async def measure_health(self):
        sensor = MAX30102(i2c=i2c)
        
        # Kontrola, zda je senzor připojen
        if not sensor.check_part_id():
            self.lbl_status.value("Chyba senzoru!")
            return

        # Nastavení senzoru (střední jas LED, 100 vzorků za sekundu)
        sensor.setup_sensor()
        sensor.set_sample_rate(100)
        sensor.set_fifo_average(4)
        sensor.set_active_leds_amplitude(MAX30105_PULSE_AMP_MEDIUM)

        ir_avg = 0
        last_beat = time.ticks_ms()
        beats = []

        try:
            while True:
                sensor.check()  # Načte nová data z FIFO paměti senzoru
                
                while sensor.available():
                    red = sensor.pop_red_from_storage()
                    ir = sensor.pop_ir_from_storage()
                    

                    # 1. Detekce přiloženého prstu (IR hodnota vyskočí nad 50 000)
                    if ir < 50000:
                        self.lbl_status.value("Prilozte prst...")
                        self.lbl_bpm.value("Tep: -- BPM")
                        self.lbl_spo2.value("SpO2: -- %")
                        beats.clear()
                    else:
                        self.lbl_status.value("Merim...")
                        
                        # 2. Jednoduchý filtr a detekce úderu srdce
                        if ir_avg == 0:
                            ir_avg = ir

                        #print(ir-ir_avg)
                        
                        # Zjištění lokálního vrcholu pulzní vlny
                        diff = ir - ir_avg
                        ir_avg = ir_avg * 0.95 + ir * 0.05  # Klouzavý průměr (DC složka)

                        now = time.ticks_ms()
                        delta = time.ticks_diff(now, last_beat)

                        # Pokud signál prudce stoupne a od posledního tepu uběhlo min. 300 ms (max 200 BPM)
                        if diff > 400 and delta > 300:
                            last_beat = now
                            bpm = 60000 / delta
                            if 40 < bpm < 190:
                                beats.append(bpm)
                                if len(beats) > 5:
                                    beats.pop(0)
                                avg_bpm = int(sum(beats) / len(beats))
                                self.lbl_bpm.value(f"Tep: {avg_bpm} BPM")

                                # 3. Orientační výpočet SpO2 z poměru RED a IR
                                ratio = (red / ir)
                                spo2 = int(max(85, min(100, 110 - 15 * ratio)))
                                self.lbl_spo2.value(f"SpO2: {spo2} %")

                # Uvolnění procesoru pro vykreslování GUI a čtení tlačítek (20 ms = 50 Hz)
                await asyncio.sleep_ms(20)
        finally:
            # Při opuštění obrazovky uspí senzor a zhasne červenou LED
            sensor.shutdown()

            #jsfjsdkljsl;kfjsl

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

#===================================================================================
#           Obrazovka pro listovani obrazovkami
#===================================================================================

class ScreenSelectScreen(Screen):
    def __init__(self, return_cls=WatchScreen):
        super().__init__()
        self.return_cls = return_cls
        # wri_lbl = CWriter(ssd, arial10, YELLOW, BLACK, verbose=False)
        # wri_btn = CWriter(ssd, freesans20, WHITE, BLACK, verbose=False)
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
        Button(wri_btn,150,45,width = 100,height = 20,text="Kroky",
               callback=lambda _:Screen.change(StepsScreen,mode=Screen.REPLACE))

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



