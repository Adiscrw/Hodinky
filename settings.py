from gui.core.ugui import Screen, ssd
from gui.core.writer import CWriter
from gui.core.colors import (
    color_map, FG, BG, FOCUS, PRECISION,
    WHITE, BLACK, GREEN, CYAN, BLUE, YELLOW, RED
)
from gui.widgets import Label, Button, Checkbox
import gui.fonts.arial10 as arial10

# Sdílený slovník nastavení — změny se okamžitě projeví v celém programu
SETTINGS = {
    "analog": False,      # False = digitální hodiny, True = analogové ručičky
    "light_mode": False,  # False = tmavý režim, True = světlý režim
    "mono_mode": False,   # False = barevný displej, True = monochromatický
}


DEFAULT_SCREEN = None


def apply_theme():
    """Aktualizuje globální paletu micro-gui podle zvoleného režimu."""
    if SETTINGS["light_mode"]:
        color_map[BG] = WHITE
        color_map[FG] = BLACK
        color_map[FOCUS] = BLACK if SETTINGS["mono_mode"] else BLUE
        color_map[PRECISION] = BLACK if SETTINGS["mono_mode"] else RED
    else:
        color_map[BG] = BLACK
        color_map[FG] = WHITE
        color_map[FOCUS] = WHITE
        color_map[PRECISION] = WHITE if SETTINGS["mono_mode"] else YELLOW


def c(color):
    """Vrátí plnou barvu nebo její monochromatický ekvivalent."""
    if SETTINGS["mono_mode"]:
        return BLACK if SETTINGS["light_mode"] else WHITE
    return color


def make_writer(font, fg=None):
    """Vytvoří CWriter respektující aktuální světlý/tmavý a mono režim."""
    fg_col = c(fg) if fg is not None else color_map[FG]
    return CWriter(ssd, font, fg_col, color_map[BG], verbose=False)


# Inicializace výchozího tématu při prvním importu modulu
apply_theme()


class SettingsScreen(Screen):
    def __init__(self, return_cls=None):
        super().__init__()
        self.return_cls = return_cls
        wri_lbl = make_writer(arial10, CYAN)
        wri_val = make_writer(arial10)

        Label(wri_lbl, 22, 85, "NASTAVENI")

        Label(wri_val, 55, 48, "Analog hodiny:")
        Checkbox(wri_val, 53, 165, value=SETTINGS["analog"],
                 callback=self.on_analog_change)

        Label(wri_val, 85, 48, "Svetly rezim:")
        Checkbox(wri_val, 83, 165, value=SETTINGS["light_mode"],
                 callback=self.on_light_change)

        Label(wri_val, 115, 48, "Mono rezim:")
        Checkbox(wri_val, 113, 165, value=SETTINGS["mono_mode"],
                 callback=self.on_mono_change)

        Button(wri_val, 152, 80, width=80, text="Hotovo", fgcolor=c(GREEN),
               callback=self.close_settings)

    def on_analog_change(self, cb):
        SETTINGS["analog"] = cb.value()

    def on_light_change(self, cb):
        SETTINGS["light_mode"] = cb.value()
        apply_theme()
        # Znovu vykreslí SettingsScreen v novém tématu a zachová návratovou obrazovku
        Screen.change(SettingsScreen, mode=Screen.REPLACE, kwargs={"return_cls": self.return_cls})

    def on_mono_change(self, cb):
        SETTINGS["mono_mode"] = cb.value()
        apply_theme()
        Screen.change(SettingsScreen, mode=Screen.REPLACE, kwargs={"return_cls": self.return_cls})

    def close_settings(self, _=None):
        target = self.return_cls
        #print("hotovo zmacknuto")
        if target is None or target is SettingsScreen:
            target = DEFAULT_SCREEN
            #print(f"target je {DEFAULT_SCREEN}")
            Screen.change(target,mode=Screen.REPLACE)
        if target is not None:
            #print(f"target neni None, vracim se na {target}")
            Screen.change(target, mode=Screen.REPLACE)


MySettings = SettingsScreen()