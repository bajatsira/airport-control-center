from __future__ import annotations

import math
import zlib
import tkinter as tk
from tkinter import ttk, messagebox
from dataclasses import replace
from datetime import datetime
from collections import Counter

from model_annotated import Config, SimController, build_gates, build_schedule, summary


C = {
    "bg": "#07101d", "bg2": "#0b1726", "panel": "#0e1c2d", "panel2": "#12243a",
    "panel3": "#172b43", "line": "#203953", "line2": "#2d4d69",
    "text": "#e4f0fb", "muted": "#7892aa", "dim": "#526b82",
    "cyan": "#49d9ee", "blue": "#579cff", "mint": "#64e6b2",
    "lime": "#a5e66d", "amber": "#ffbd69", "orange": "#ff9666",
    "red": "#ff647c", "violet": "#b59bff", "white": "#ffffff",
}
FONT = "Segoe UI"
MONO = "Consolas"

STATE_LABELS = {
    "ожидается": "Запланирован", "to_entry": "Путь от парковки", "entered": "В зале вылета",
    "to_checkin": "Путь к регистрации", "checkin_q": "Очередь регистрации",
    "checkin": "Регистрация", "reticket_q": "Возврат за талоном", "reticket": "Повторное оформление",
    "to_kiosk": "Путь к киоску", "kiosk_q": "Очередь киоска", "kiosk": "Саморегистрация",
    "to_bag": "Путь к сдаче багажа", "bag_q": "Очередь сдачи багажа", "bag": "Сдача багажа",
    "to_security": "Путь к досмотру", "std_doc_q": "Очередь документов · СТАНДАРТ",
    "std_doc": "Документы · СТАНДАРТ", "std_prep_q": "Очередь подготовки · СТАНДАРТ",
    "std_prep": "Подготовка вещей · СТАНДАРТ", "std_xray_q": "Очередь рентген · СТАНДАРТ",
    "std_xray": "Рентген · СТАНДАРТ", "std_metal_q": "Очередь металлодетектора · СТАНДАРТ",
    "std_metal": "Металлодетектор · СТАНДАРТ", "std_pickup_q": "Очередь получения · СТАНДАРТ",
    "std_pickup": "Получение вещей · СТАНДАРТ", "fast_doc_q": "Очередь документов · УСКОРЕННЫЙ",
    "fast_doc": "Документы · УСКОРЕННЫЙ", "fast_prep_q": "Очередь подготовки · УСКОРЕННЫЙ",
    "fast_prep": "Подготовка вещей · УСКОРЕННЫЙ", "fast_xray_q": "Очередь рентген · УСКОРЕННЫЙ",
    "fast_xray": "Рентген · УСКОРЕННЫЙ", "fast_metal_q": "Очередь металлодетектора · УСКОРЕННЫЙ",
    "fast_metal": "Металлодетектор · УСКОРЕННЫЙ", "fast_pickup_q": "Очередь получения · УСКОРЕННЫЙ",
    "fast_pickup": "Получение вещей · УСКОРЕННЫЙ", "manual_bag_q": "Очередь ручного досмотра",
    "manual_bag": "Ручной досмотр багажа", "personal_q": "Очередь личного досмотра",
    "personal": "Личный досмотр", "to_gate": "Путь к выходу", "at_gate": "У выхода · вовремя",
    "missed": "Опоздание на рейс",
}

STATE_COLORS = {
    "ожидается": C["dim"], "at_gate": C["mint"], "missed": C["red"],
    "to_entry": C["blue"], "to_checkin": C["blue"], "to_bag": C["blue"],
    "to_security": C["blue"], "to_gate": C["blue"], "to_kiosk": C["blue"],
    "reticket_q": C["violet"], "reticket": C["violet"],
    "bag_q": C["amber"], "bag": C["amber"], "manual_bag_q": C["amber"], "manual_bag": C["amber"],
    "personal_q": C["orange"], "personal": C["orange"],
}

MAP_W, MAP_H = 1200, 650
MAP_POINTS = {
    "parking": (62, 334), "curb": (125, 475), "entrance": (170, 334),
    "checkin": (315, 300), "kiosk": (270, 405), "bag_drop": (485, 300),
    "security_entry": (585, 334), "security_exit": (875, 334),
    "missed": (880, 585),
    "fast_doc": (635, 190), "fast_prep": (695, 190), "fast_xray": (755, 190),
    "fast_metal": (755, 237), "fast_pickup": (820, 190),
    "std_doc": (635, 455), "std_prep": (695, 455), "std_xray": (755, 455),
    "std_metal": (755, 502), "std_pickup": (820, 455),
}
for _g in range(1, 11):
    _ix = (_g - 1) % 5
    MAP_POINTS[f"gate_{_g}"] = (952 + _ix * 47, 166 if _g <= 5 else 482)


# -----------------------------------------------------------------------------
# Small UI helpers
# -----------------------------------------------------------------------------
# Создаёт единообразную текстовую метку Tkinter с цветом и шрифтом проекта.
def make_label(parent, text="", *, color=None, size=9, bold=False, mono=False, **kwargs):
    return tk.Label(parent, text=text, bg=kwargs.pop("bg", C["panel"]),
                    fg=color or C["text"], font=(MONO if mono else FONT, size, "bold" if bold else "normal"),
                    **kwargs)


# Фабрика кнопок: внешний вид общий, а действие передаётся параметром command.
def make_button(parent, text, command, *, accent=None, compact=False, outline=False):
    bg = accent or C["panel3"]
    fg = C["bg"] if accent else C["text"]
    if outline:
        bg, fg = C["panel"], C["cyan"]
    return tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                     activebackground=C["line2"], activeforeground=C["white"],
                     relief="flat", bd=0, cursor="hand2", padx=10 if compact else 13,
                     pady=6 if compact else 9, font=(FONT, 9, "bold"),
                     highlightthickness=1 if outline else 0,
                     highlightbackground=accent or C["line"],
                     highlightcolor=accent or C["line"])


# Рисует сглаженный многоугольник, имитирующий прямоугольник с закруглёнными углами.
def rounded(canvas, x1, y1, x2, y2, *, fill, outline=None, width=1, radius=10, tags=None):
    r = min(radius, max(2, (x2-x1)/3), max(2, (y2-y1)/3))
    pts = [x1+r,y1, x2-r,y1, x2,y1, x2,y1+r, x2,y2-r, x2,y2,
           x2-r,y2, x1+r,y2, x1,y2, x1,y2-r, x1,y1+r, x1,y1]
    return canvas.create_polygon(pts, smooth=True, fill=fill,
                                 outline=outline or fill, width=width, tags=tags)


# Переводит модельное время (минуты от начала) в строку часов HH:MM для интерфейса.
def fmt_clock(minutes: float, start_hour: int = 8) -> str:
    total = int(max(0, minutes)) + start_hour * 60
    return f"{(total // 60) % 24:02d}:{total % 60:02d}"


# Форматирует долю 0..1 в проценты для индикаторов загрузки.
def pct(v: float) -> str:
    return f"{100*v:.0f}%"



# Главное окно приложения. Оно не рассчитывает маршруты само: за логику отвечает SimController
# из model.py, а этот класс управляет запуском, отрисовкой и отображением результатов.
class AirportControlApp(tk.Tk):
    FRAME_MS = 50
    FRAME_SECONDS = FRAME_MS / 1000.0

    # Создаём состояние GUI, связываем виджеты и готовим карту/табло в исходном состоянии.
    # controller остаётся None, пока пользователь не нажмёт «Старт» или «Шаг +1 мин».
    def __init__(self):
        super().__init__()
        self.title("SRA · Центр управления аэропортом")
        self.geometry("1660x980")
        self.minsize(1280, 820)
        self.configure(bg=C["bg"])

        self.config_model = Config()
        self.controller: SimController | None = None
        self.playing = False
        self.tick_after_id = None
        self.speed = tk.DoubleVar(value=24.0)
        self.speed_label_var = tk.StringVar(value="24×")
        self.filter_mode = tk.StringVar(value="ALL")
        self.flight_filter: int | None = None
        self.selected_passenger = None
        self.passenger_items: dict[str, int] = {}
        self.item_passengers: dict[int, object] = {}
        self.last_states: dict[str, str] = {}
        self.event_log: list[str] = []
        self.event_window = None
        self.analytics_window = None
        self.parameters_window = None
        self.scenario_window = None
        self.param_vars: dict[str, tk.StringVar] = {}
        self._map_size = (0, 0)
        self._last_hud_time = -1.0

        self._configure_ttk()
        self._build_header()
        self._build_layout()
        self._draw_map()
        self._render_idle_board()
        self._set_status("ГОТОВ К ЗАПУСКУ", C["muted"])
        self.bind_all("<space>", self._hotkey_space)
        self.bind_all("<r>", self._hotkey_reset)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    # Не перехватываем пробел/R, когда пользователь редактирует текстовое поле.
    def _hotkey_allowed(self):
        widget = self.focus_get()
        return not isinstance(widget, (tk.Entry, tk.Text, tk.Spinbox, ttk.Entry, ttk.Combobox))

    def _hotkey_space(self, _event=None):
        if self._hotkey_allowed():
            self.toggle_play()

    def _hotkey_reset(self, _event=None):
        if self._hotkey_allowed():
            self.reset_sim()

    # Настраивает тему ttk для вкладок и полей параметров в общей цветовой схеме.
    def _configure_ttk(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Dark.TNotebook", background=C["panel"], borderwidth=0)
        style.configure("Dark.TNotebook.Tab", background=C["panel2"], foreground=C["muted"],
                        padding=(12, 8), font=(FONT, 9, "bold"))
        style.map("Dark.TNotebook.Tab", background=[("selected", C["panel3"])],
                  foreground=[("selected", C["cyan"])])
        style.configure("Dark.TEntry", fieldbackground=C["bg2"], foreground=C["cyan"],
                        bordercolor=C["line"], lightcolor=C["line"], darkcolor=C["line"],
                        insertcolor=C["cyan"], padding=5)

    # Верхняя панель: название проекта, виртуальные часы, статус и кнопки окон аналитики.
    def _build_header(self):
        header = tk.Frame(self, bg=C["bg2"], height=66,
                          highlightthickness=0)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)
        left = tk.Frame(header, bg=C["bg2"])
        left.pack(side="left", padx=20)
        logo = tk.Canvas(left, width=38, height=38, bg=C["bg2"], highlightthickness=0)
        logo.pack(side="left", pady=12)
        logo.create_oval(3, 3, 35, 35, outline=C["cyan"], width=1.5)
        logo.create_line(19, 7, 19, 31, fill=C["cyan"], width=1)
        logo.create_line(7, 19, 31, 19, fill=C["cyan"], width=1)
        logo.create_polygon(19, 7, 23, 19, 19, 31, 15, 19, fill=C["cyan"], outline="")
        title_box = tk.Frame(left, bg=C["bg2"])
        title_box.pack(side="left", padx=9)
        make_label(title_box, "SRA  /  ЦЕНТР УПРАВЛЕНИЯ АЭРОПОРТОМ", color=C["text"],
                   size=12, bold=True, mono=True, bg=C["bg2"]).pack(anchor="w")
        make_label(title_box, "ИМИТАЦИОННАЯ МОДЕЛЬ  ·  ПОТОКИ ПАССАЖИРОВ", color=C["muted"],
                   size=8, mono=True, bg=C["bg2"]).pack(anchor="w", pady=(2, 0))

        center = tk.Frame(header, bg=C["bg2"])
        center.pack(side="left", expand=True)
        self.clock_lbl = make_label(center, "08:00", color=C["amber"], size=20,
                                    bold=True, mono=True, bg=C["bg2"])
        self.clock_lbl.pack(side="left", padx=18)
        self.status_dot = tk.Canvas(center, width=10, height=10, bg=C["bg2"], highlightthickness=0)
        self.status_dot.pack(side="left", padx=(14, 4))
        self.status_dot.create_oval(1, 1, 9, 9, fill=C["muted"], outline="", tags="dot")
        self.status_lbl = make_label(center, "ГОТОВ К ЗАПУСКУ", color=C["muted"], size=8,
                                     bold=True, mono=True, bg=C["bg2"])
        self.status_lbl.pack(side="left")

        actions = tk.Frame(header, bg=C["bg2"])
        actions.pack(side="right", padx=16)
        for caption, fn in (("АНАЛИТИКА", self.open_analytics),
                            ("СЦЕНАРИИ", self.open_scenarios),
                            ("ПАРАМЕТРЫ", self.open_parameters),
                            ("ЖУРНАЛ СОБЫТИЙ", self.open_event_log)):
            make_button(actions, caption, fn, compact=True, outline=True, accent=C["line2"]).pack(side="left", padx=3)

    # Собирает компоновку: управление слева, схема по центру, рейсы/пассажир справа, KPI снизу.
    def _build_layout(self):
        self.body = tk.Frame(self, bg=C["bg"])
        self.body.pack(fill="both", expand=True, padx=8, pady=(8, 5))

        self.left_panel = tk.Frame(self.body, bg=C["panel"], width=246,
                                   highlightthickness=1, highlightbackground=C["line"])
        self.left_panel.pack(side="left", fill="y")
        self.left_panel.pack_propagate(False)
        self._build_controls(self.left_panel)

        self.right_panel = tk.Frame(self.body, bg=C["panel"], width=330,
                                    highlightthickness=1, highlightbackground=C["line"])
        self.right_panel.pack(side="right", fill="y")
        self.right_panel.pack_propagate(False)
        self._build_right_panel(self.right_panel)

        self.center_panel = tk.Frame(self.body, bg=C["bg"])
        self.center_panel.pack(side="left", fill="both", expand=True, padx=8)
        self._build_map_panel(self.center_panel)

        self.bottom_panel = tk.Frame(self, bg=C["panel"], height=178,
                                     highlightthickness=1, highlightbackground=C["line"])
        self.bottom_panel.pack(side="bottom", fill="x", padx=8, pady=(0, 8))
        self.bottom_panel.pack_propagate(False)
        self._build_bottom(self.bottom_panel)

    # Левая панель: запуск/пауза, сброс, пошаговый режим, скорость и фильтры карты.
    def _build_controls(self, parent):
        head = tk.Frame(parent, bg=C["panel2"], height=42)
        head.pack(fill="x")
        head.pack_propagate(False)
        make_label(head, "  ПАНЕЛЬ УПРАВЛЕНИЯ", color=C["cyan"], size=9, bold=True,
                   mono=True, bg=C["panel2"]).pack(side="left", padx=8, pady=12)

        section = tk.Frame(parent, bg=C["panel"])
        section.pack(fill="x", padx=13, pady=(14, 5))
        make_label(section, "МОДЕЛИРОВАНИЕ", color=C["muted"], size=8, bold=True,
                   mono=True).pack(anchor="w", pady=(0, 8))
        row = tk.Frame(section, bg=C["panel"])
        row.pack(fill="x")
        self.play_btn = make_button(row, "▶  СТАРТ", self.toggle_play, accent=C["mint"])
        self.play_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.reset_btn = make_button(row, "↻", self.reset_sim, outline=True, accent=C["cyan"])
        self.reset_btn.pack(side="left")
        row2 = tk.Frame(section, bg=C["panel"])
        row2.pack(fill="x", pady=(6, 0))
        make_button(row2, "ШАГ  +1 МИН", self.step_once, outline=True,
                    accent=C["line2"], compact=True).pack(side="left", fill="x", expand=True)

        sep = tk.Frame(parent, bg=C["line"], height=1)
        sep.pack(fill="x", padx=13, pady=11)
        speedbox = tk.Frame(parent, bg=C["panel"])
        speedbox.pack(fill="x", padx=13)
        speedhead = tk.Frame(speedbox, bg=C["panel"])
        speedhead.pack(fill="x")
        make_label(speedhead, "СКОРОСТЬ МОДЕЛИРОВАНИЯ", color=C["muted"], size=8,
                   bold=True, mono=True).pack(side="left")
        make_label(speedhead, textvariable=self.speed_label_var if hasattr(self, "speed_label_var") else "24×",
                   color=C["cyan"], size=9, bold=True, mono=True).pack(side="right")
        self.speed_scale = tk.Scale(speedbox, variable=self.speed, from_=1, to=100,
                                    orient="horizontal", showvalue=False, resolution=1,
                                    command=self._speed_changed, bg=C["panel"], fg=C["cyan"],
                                    troughcolor=C["bg2"], activebackground=C["cyan"],
                                    highlightthickness=0, bd=0, sliderrelief="flat", length=190)
        self.speed_scale.pack(fill="x", pady=(5, 0))
        make_label(speedbox, "1×  РЕАЛЬНОЕ ВРЕМЯ                           100×  УСКОРЕНИЕ",
                   color=C["dim"], size=7, mono=True).pack(fill="x")

        sep2 = tk.Frame(parent, bg=C["line"], height=1)
        sep2.pack(fill="x", padx=13, pady=11)
        make_label(parent, "ФИЛЬТР КАРТЫ", color=C["muted"], size=8, bold=True,
                   mono=True).pack(anchor="w", padx=13, pady=(0, 7))
        filter_frame = tk.Frame(parent, bg=C["panel"])
        filter_frame.pack(fill="x", padx=11)
        modes = [("ALL", "ВСЕ ПАССАЖИРЫ"), ("ACTIVE", "В ТЕРМИНАЛЕ"),
                 ("FAST", "УСКОРЕННЫЙ ДОСМОТР"), ("STD", "СТАНДАРТНЫЙ ДОСМОТР"), ("ALERT", "ОПОЗДАВШИЕ")]
        for value, label in modes:
            b = tk.Radiobutton(filter_frame, text=label, variable=self.filter_mode,
                               value=value, command=self._apply_filter,
                               bg=C["panel"], fg=C["text"], selectcolor=C["panel3"],
                               activebackground=C["panel"], activeforeground=C["cyan"],
                               font=(FONT, 8, "bold"), anchor="w", padx=7,
                               indicatoron=0, relief="flat", bd=0,
                               pady=5, cursor="hand2")
            b.pack(fill="x", pady=1)

        sep3 = tk.Frame(parent, bg=C["line"], height=1)
        sep3.pack(fill="x", padx=13, pady=11)
        make_label(parent, "СОСТОЯНИЕ АЭРОПОРТА", color=C["muted"], size=8,
                   bold=True, mono=True).pack(anchor="w", padx=13, pady=(0, 7))
        self.snapshot_values = {}
        for key, label in (("planned", "Пассажиров по рейсам"), ("started", "В терминале"),
                           ("complete", "Обслужено"), ("queues", "В очередях")):
            row = tk.Frame(parent, bg=C["panel"])
            row.pack(fill="x", padx=13, pady=4)
            make_label(row, label, color=C["muted"], size=8).pack(side="left")
            val = make_label(row, "—", color=C["text"], size=9, bold=True, mono=True)
            val.pack(side="right")
            self.snapshot_values[key] = val

        footer = tk.Frame(parent, bg=C["panel2"])
        footer.pack(side="bottom", fill="x")
        make_label(footer, "ПРОБЕЛ  ПУСК / ПАУЗА     R  СБРОС", color=C["dim"],
                   size=7, mono=True, bg=C["panel2"]).pack(padx=10, pady=10)

    # Обновляет только подпись множителя скорости; само продвижение времени выполняется в _tick.
    def _speed_changed(self, value):
        self.speed_label_var.set(f"{int(float(value))}×")

    # карта
    def _build_map_panel(self, parent):
        head = tk.Frame(parent, bg=C["panel"], height=42,
                        highlightthickness=1, highlightbackground=C["line"])
        head.pack(fill="x")
        head.pack_propagate(False)
        make_label(head, "  СХЕМА ТЕРМИНАЛА  /  ПОТОК ПАССАЖИРОВ", color=C["cyan"],
                   size=9, bold=True, mono=True).pack(side="left", pady=11)
        make_label(head, "СХЕМА · НЕ В МАСШТАБЕ", color=C["muted"],
                   size=7, mono=True).pack(side="right", padx=12)

        self.map_canvas = tk.Canvas(parent, bg="#091522", highlightthickness=1,
                                    highlightbackground=C["line"], cursor="crosshair")
        self.map_canvas.pack(fill="both", expand=True, pady=(5, 0))
        self.map_canvas.bind("<Configure>", self._on_map_resize)

    # рпавая панелька
    def _build_right_panel(self, parent):
        head = tk.Frame(parent, bg=C["panel2"], height=42)
        head.pack(fill="x")
        head.pack_propagate(False)
        make_label(head, "  ИНФОРМАЦИЯ О РЕЙСАХ", color=C["cyan"], size=9,
                   bold=True, mono=True, bg=C["panel2"]).pack(side="left", pady=12)

        flight_header = tk.Frame(parent, bg=C["panel"])
        flight_header.pack(fill="x", padx=12, pady=(9, 3))
        make_label(flight_header, "РАСПИСАНИЕ / ВЫЛЕТЫ", color=C["muted"], size=8,
                   bold=True, mono=True).pack(side="left")
        self.flight_count_label = make_label(flight_header, "0 РЕЙСОВ", color=C["muted"], size=7,
                                             mono=True)
        self.flight_count_label.pack(side="right")
        flight_wrap = tk.Frame(parent, bg=C["panel"])
        flight_wrap.pack(fill="x", padx=8)
        self.flight_canvas = tk.Canvas(flight_wrap, bg=C["panel"], height=190,
                                       highlightthickness=0, yscrollincrement=36)
        self.flight_scroll = ttk.Scrollbar(flight_wrap, orient="vertical",
                                           command=self.flight_canvas.yview)
        self.flight_canvas.configure(yscrollcommand=self.flight_scroll.set)
        self.flight_scroll.pack(side="right", fill="y")
        self.flight_canvas.pack(side="left", fill="both", expand=True)
        self.flight_rows = tk.Frame(self.flight_canvas, bg=C["panel"])
        self.flight_rows_window = self.flight_canvas.create_window((0, 0), window=self.flight_rows, anchor="nw")
        self.flight_rows.bind("<Configure>", lambda e: self.flight_canvas.configure(
            scrollregion=self.flight_canvas.bbox("all")))
        self.flight_canvas.bind("<Configure>", lambda e: self.flight_canvas.itemconfigure(
            self.flight_rows_window, width=e.width))
        self.flight_row_widgets = {}

        sep = tk.Frame(parent, bg=C["line"], height=1)
        sep.pack(fill="x", padx=12, pady=8)
        inspector_head = tk.Frame(parent, bg=C["panel"])
        inspector_head.pack(fill="x", padx=12)
        make_label(inspector_head, "КАРТОЧКА ПАССАЖИРА", color=C["muted"], size=8,
                   bold=True, mono=True).pack(side="left")
        self.inspector_badge = make_label(inspector_head, "НЕТ ВЫБОРА", color=C["dim"], size=7,
                                          bold=True, mono=True)
        self.inspector_badge.pack(side="right")
        self.inspector_body = tk.Frame(parent, bg=C["panel"])
        self.inspector_body.pack(fill="both", expand=True, padx=12, pady=(8, 8))
        self.inspector_title = make_label(self.inspector_body, "Выберите точку пассажира",
                                          color=C["text"], size=11, bold=True)
        self.inspector_title.pack(anchor="w", pady=(4, 4))
        self.inspector_subtitle = make_label(self.inspector_body, "Пассажирская карточка появится после выбора точки на карте.",
                                             color=C["muted"], size=8, wraplength=275, justify="left")
        self.inspector_subtitle.pack(anchor="w", pady=(0, 8))
        self.inspector_fields = {}
        for key, label in (("flight", "РЕЙС / ВЫХОД"), ("state", "ТЕКУЩИЙ ЭТАП"),
                           ("arrival", "ПРИБЫТИЕ / ВРЕМЯ В СИСТЕМЕ"),
                           ("wait", "ОЖИДАНИЕ В ОЧЕРЕДЯХ"), ("deadline", "ЗАКРЫТИЕ ПОСАДКИ"),
                           ("route", "МАРШРУТ ПАССАЖИРА"), ("checks", "ПАРАМЕТРЫ / ПРОВЕРКИ")):
            item = tk.Frame(self.inspector_body, bg=C["panel"])
            item.pack(fill="x", pady=4)
            make_label(item, label, color=C["dim"], size=7, bold=True, mono=True).pack(anchor="w")
            val = make_label(item, "—", color=C["text"], size=8, wraplength=275, justify="left")
            val.pack(anchor="w", pady=(2, 0))
            self.inspector_fields[key] = val

    # нидняя панелька
    def _build_bottom(self, parent):
        top = tk.Frame(parent, bg=C["panel"])
        top.pack(fill="x", padx=10, pady=(8, 4))
        self.kpi_values = {}
        kpis = [
            ("planned", "ПО РАСПИСАНИЮ", C["cyan"]),
            ("processed", "ОБСЛУЖЕНО", C["text"]),
            ("ontime", "ВОВРЕМЯ", C["mint"]),
            ("missed", "ОПОЗДАНИЯ", C["red"]),
            ("miss_pct", "ДОЛЯ ОПОЗДАНИЙ", C["amber"]),
            ("mean_time", "СР. ВРЕМЯ В СИСТЕМЕ", C["violet"]),
        ]
        for i, (key, title, color) in enumerate(kpis):
            top.grid_columnconfigure(i, weight=1)
            card = tk.Frame(top, bg=C["bg2"], highlightthickness=1, highlightbackground=C["line"])
            card.grid(row=0, column=i, padx=3, sticky="nsew")
            make_label(card, title, color=C["muted"], size=7, bold=True, mono=True,
                       bg=C["bg2"]).pack(anchor="w", padx=10, pady=(6, 0))
            val = make_label(card, "—", color=color, size=17, bold=True, mono=True, bg=C["bg2"])
            val.pack(anchor="w", padx=10, pady=(0, 5))
            self.kpi_values[key] = val

        lower = tk.Frame(parent, bg=C["panel"])
        lower.pack(fill="both", expand=True, padx=12, pady=(3, 6))
        head = tk.Frame(lower, bg=C["panel"])
        head.pack(fill="x")
        make_label(head, "ЗАГРУЗКА РЕСУРСОВ", color=C["muted"], size=7,
                   bold=True, mono=True).pack(side="left")
        self.staff_label = make_label(head, "СОТРУДНИКИ ДОСМОТРА  —", color=C["cyan"], size=7,
                                      bold=True, mono=True)
        self.staff_label.pack(side="right")
        bars = tk.Frame(lower, bg=C["panel"])
        bars.pack(fill="x", pady=(5, 0))
        self.resource_widgets = {}
        resources = [
            ("checkin", "РЕГИСТРАЦИЯ"), ("bag_drop", "СДАЧА БАГАЖА"),
            ("std_xray", "РЕНТГЕН · СТАНДАРТ"), ("fast_xray", "РЕНТГЕН · УСКОРЕННЫЙ"),
            ("std_doc", "ДОКУМЕНТЫ · СТАНДАРТ"), ("fast_doc", "ДОКУМЕНТЫ · УСКОРЕННЫЙ"),
        ]
        for i, (key, label) in enumerate(resources):
            bars.grid_columnconfigure(i, weight=1)
            cell = tk.Frame(bars, bg=C["panel"])
            cell.grid(row=0, column=i, sticky="ew", padx=5)
            title = make_label(cell, label, color=C["muted"], size=7, mono=True)
            title.pack(anchor="w")
            canvas = tk.Canvas(cell, height=7, bg=C["bg2"], highlightthickness=0)
            canvas.pack(fill="x", pady=3)
            value = make_label(cell, "0%  ·  ОЧЕРЕДЬ 0", color=C["text"], size=7, mono=True)
            value.pack(anchor="w")
            self.resource_widgets[key] = (canvas, value)

    # отрисовка карты
    # При изменении размеров окна просит перерисовать карту с новым масштабом.
    def _on_map_resize(self, event=None):
        if event:
            size = (event.width, event.height)
            if abs(size[0] - self._map_size[0]) < 4 and abs(size[1] - self._map_size[1]) < 4:
                return
        self.after_idle(self._draw_map)

    # Переводит координаты логической схемы (1200x650) в реальные координаты Canvas.
    def _xy(self, point):
        x, y = point
        scale = self.map_scale[0]
        ox, oy = self.map_offset
        return ox + x * scale, oy + y * scale

    # Полная отрисовка неподвижной схемы: коридоры, зоны, станции досмотра, выходы и легенда.
    # В конце добавляет маркеры пассажиров, если прогон уже создан.
    def _draw_map(self):
        if not hasattr(self, "map_canvas"):
            return
        c = self.map_canvas
        w = max(780, c.winfo_width())
        h = max(430, c.winfo_height())
        self._map_size = (w, h)
        scale = min(w / MAP_W, h / MAP_H)
        self.map_scale = (scale, scale)
        self.map_offset = ((w - MAP_W * scale) / 2, (h - MAP_H * scale) / 2)
        s = scale
        c.delete("all")
        self.passenger_items.clear()
        self.item_passengers.clear()

        # синий фон + координаты
        for x in range(20, MAP_W, 40):
            xx, _ = self._xy((x, 0))
            c.create_line(xx, 0, xx, h, fill="#102337", width=1)
        for y in range(20, MAP_H, 40):
            _, yy = self._xy((0, y))
            c.create_line(0, yy, w, yy, fill="#102337", width=1)
        ox, oy = self.map_offset
        c.create_rectangle(ox+8*s, oy+8*s, ox+(MAP_W-8)*s, oy+(MAP_H-8)*s, outline="#1b3249", width=1)

        def line(a, b, color="#213b53", width=7, dash=None, arrow=None):
            x1, y1 = self._xy(a); x2, y2 = self._xy(b)
            c.create_line(x1, y1, x2, y2, fill=color, width=max(1, width*s),
                          dash=dash, arrow=arrow, arrowshape=(8*s, 10*s, 4*s), capstyle="round")

        def text(x, y, value, color=C["text"], size=8, anchor="center", bold=False, mono=False):
            xx, yy = self._xy((x, y))
            c.create_text(xx, yy, text=value, fill=color,
                          font=(MONO if mono else FONT, max(6, int(size*s)), "bold" if bold else "normal"),
                          anchor=anchor)

        def area(x1, y1, x2, y2, title, subtitle, edge, fill=None):
            ax, ay = self._xy((x1, y1)); bx, by = self._xy((x2, y2))
            rounded(c, ax, ay, bx, by, fill=fill or C["panel"], outline=edge,
                    width=max(1, int(s*1.3)), radius=12*s)
            text(x1+12, y1+14, title, edge, 9, "nw", True, True)
            if subtitle:
                text(x1+12, y1+30, subtitle, C["muted"], 7, "nw", False, True)

        # пассажирские коридоры
        line((62, 334), (170, 334), "#29445e", 10, arrow="last")
        line((170, 334), (315, 300), "#29445e", 10, arrow="last")
        line((170, 334), (585, 334), "#29445e", 9, arrow="last")
        line((315, 300), (485, 300), "#29445e", 9, arrow="last")
        line((485, 300), (585, 334), "#29445e", 9, arrow="last")
        line((585, 334), (875, 334), "#29445e", 11, arrow="last")
        line((875, 334), (920, 210), "#29445e", 8, arrow="last")
        line((875, 334), (920, 450), "#29445e", 8, arrow="last")
        line((920, 210), (1140, 210), "#29445e", 8, arrow="last")
        line((920, 450), (1140, 450), "#29445e", 8, arrow="last")

        # чекин и зона при самолетах
        area(18, 245, 128, 420, "ЗОНА", "ПАРКОВКА / ВЫСАДКА", C["blue"], "#0b1c2c")
        for row in range(4):
            for col in range(2):
                x = 36 + col*38; y = 290 + row*28
                ax, ay = self._xy((x, y)); bx, by = self._xy((x+23, y+12))
                c.create_rectangle(ax, ay, bx, by, fill="#1c3852", outline="#355b79", width=1)
        text(73, 405, "80% ПАРКОВКА / 20% ВЫСАДКА", C["muted"], 6, "center", False, True)
        area(137, 272, 210, 389, "ВХОД", "ВХОД В ТЕРМИНАЛ", C["cyan"], "#102437")
        area(225, 228, 422, 430, "ЗАЛ РЕГИСТРАЦИИ", "20 СТОЕК  ·  ЗОНА КИОСКОВ", C["cyan"], "#0d2132")
        for i in range(5):
            ax, ay = self._xy((247+i*31, 276)); bx, by = self._xy((269+i*31, 295))
            c.create_rectangle(ax, ay, bx, by, fill="#1c3e54", outline=C["cyan"], width=1)
            text(258+i*31, 285, f"{i+1:02d}", C["cyan"], 6, "center", False, True)
        area(438, 245, 542, 375, "СДАЧА БАГАЖА", "3 СКАНЕРА / 6 СОТРУДНИКОВ", C["amber"], "#2b211c")
        area(240, 375, 360, 419, "КИОСКИ", "ОПЦИЯ МОДЕРНИЗАЦИИ", C["violet"], "#211e35")

        # УСКОРЕННЫЙ ЖОСМОТР И ПАРАЛЛЕЛЬНЫЕ ЛИНИИ
        cfg = self.controller.cfg if self.controller else self.config_model
        area(570, 92, 858, 272, "УСКОРЕННЫЙ ДОСМОТР", "УСКОРЕННАЯ ЛИНИЯ", C["mint"], "#102b2b")
        area(570, 370, 858, 563, "СТАНДАРТНЫЙ ДОСМОТР", "ОБЩАЯ ЛИНИЯ", C["cyan"], "#102539")
        self._draw_station("fast_doc", "ДОК", cfg.fast_doc, C["mint"], 627, 191, s)
        self._draw_station("fast_prep", "ПОДГ", cfg.fast_prep, C["mint"], 688, 191, s)
        self._draw_station("fast_xray", "РЕНТ", cfg.fast_xray, C["mint"], 749, 191, s)
        self._draw_station("fast_metal", "МЕТ", cfg.fast_metal, C["mint"], 749, 237, s)
        self._draw_station("fast_pickup", "ВЫД", cfg.fast_pickup, C["mint"], 817, 191, s)
        self._draw_station("std_doc", "ДОК", cfg.std_doc, C["cyan"], 627, 455, s)
        self._draw_station("std_prep", "ПОДГ", cfg.std_prep, C["cyan"], 688, 455, s)
        self._draw_station("std_xray", "РЕНТ", cfg.std_xray, C["cyan"], 749, 455, s)
        self._draw_station("std_metal", "МЕТ", cfg.std_metal, C["cyan"], 749, 502, s)
        self._draw_station("std_pickup", "ВЫД", cfg.std_pickup, C["cyan"], 817, 455, s)
        text(714, 287, "ПАРАЛЛЕЛЬНО: РУЧНАЯ КЛАДЬ + ДОСМОТР ПАССАЖИРА", C["muted"], 6, "center", False, True)
        text(714, 578, "40 СОТРУДНИКОВ ДОСМОТРА · ОБЩИЙ ПУЛ", C["muted"], 7, "center", False, True)

        # КОРИДОРЫ + ТЕРМИНАЛЫ
        area(865, 270, 922, 398, "КОРИДОР", "ОСНОВНОЙ ПРОХОД", C["blue"], "#102437")
        if cfg.moving_walkway_length:
            text(894, 414, f"ДОРОЖКА {cfg.moving_walkway_length} ФУТ.", C["mint"], 6, "center", True, True)
        area(928, 82, 1178, 277, "ТЕРМИНАЛ А", "ВЫХОДЫ 01 — 05", C["violet"], "#171e36")
        area(928, 385, 1178, 584, "ТЕРМИНАЛ Б", "ВЫХОДЫ 06 — 10", C["violet"], "#171e36")
        for gid in range(1, 11):
            x, y = MAP_POINTS[f"gate_{gid}"]
            ax, ay = self._xy((x-17, y-18)); bx, by = self._xy((x+17, y+18))
            c.create_rectangle(ax, ay, bx, by, fill="#1a2c46", outline=C["violet"], width=1)
            xx, yy = self._xy((x, y))
            c.create_text(xx, yy, text=f"{gid:02d}", fill=C["text"],
                          font=(MONO, max(6, int(8*s)), "bold"))
        text(1045, 245, "ЗОНА ВЫХОДОВ  /  А", C["muted"], 6, "center", False, True)
        text(1045, 550, "ЗОНА ВЫХОДОВ  /  Б", C["muted"], 6, "center", False, True)

        # ЛЕГЕНДА КАРТЫ
        lx, ly = self._xy((24, 28))
        c.create_text(lx, ly, text="ОТСЛЕЖИВАНИЕ", fill=C["text"], anchor="w",
                      font=(MONO, max(7, int(8*s)), "bold"))
        legend_items = [(C["cyan"], "СТАНДАРТНЫЙ ДОСМОТР"), (C["mint"], "УСКОРЕННЫЙ ДОСМОТР"),
                        (C["amber"], "БАГАЖ"), (C["red"], "ОПОЗДАНИЯ"),
                        (C["blue"], "ПЕРЕМЕЩЕНИЕ")]
        for i, (color, label) in enumerate(legend_items):
            x0, y0 = self._xy((25 + i*118, 52))
            c.create_oval(x0, y0-3*s, x0+6*s, y0+3*s, fill=color, outline="")
            c.create_text(x0+10*s, y0, text=label, fill=C["muted"], anchor="w",
                          font=(MONO, max(6, int(6*s))))

        self._draw_passenger_markers()

    # Рисует отдельную станцию и показывает её вместимость/число рабочих мест.
    def _draw_station(self, name, label, capacity, color, x, y, s):
        c = self.map_canvas
        ax, ay = self._xy((x-25, y-18)); bx, by = self._xy((x+25, y+18))
        rounded(c, ax, ay, bx, by, fill="#122a3c", outline=color, width=max(1, int(s)), radius=5*s)
        xx, yy = self._xy((x, y-4))
        c.create_text(xx, yy, text=label, fill=color, font=(MONO, max(6, int(7*s)), "bold"))
        xx, yy = self._xy((x, y+8))
        c.create_text(xx, yy, text=f"МЕСТ: {capacity}", fill=C["muted"], font=(MONO, max(5, int(5*s))))

    # По состоянию пассажира выбирает точку на схеме или участок пути между двумя точками.
    def _map_pos(self, p):
        state = p.state
        fixed = {
            "entered": "entrance", "checkin_q": "checkin", "checkin": "checkin",
            "reticket_q": "checkin", "reticket": "checkin", "kiosk_q": "kiosk", "kiosk": "kiosk",
            "bag_q": "bag_drop", "bag": "bag_drop",
            "std_doc_q": "std_doc", "std_doc": "std_doc", "std_prep_q": "std_prep", "std_prep": "std_prep",
            "std_xray_q": "std_xray", "std_xray": "std_xray", "std_metal_q": "std_metal", "std_metal": "std_metal",
            "std_pickup_q": "std_pickup", "std_pickup": "std_pickup",
            "fast_doc_q": "fast_doc", "fast_doc": "fast_doc", "fast_prep_q": "fast_prep", "fast_prep": "fast_prep",
            "fast_xray_q": "fast_xray", "fast_xray": "fast_xray", "fast_metal_q": "fast_metal", "fast_metal": "fast_metal",
            "fast_pickup_q": "fast_pickup", "fast_pickup": "fast_pickup",
            "manual_bag_q": "std_xray", "manual_bag": "std_xray",
            "personal_q": "std_metal", "personal": "std_metal",
            "at_gate": f"gate_{p.flight.gate.id}", "missed": "missed",
        }
        if p.is_fast_track and state in ("manual_bag_q", "manual_bag"):
            fixed[state] = "fast_xray"
        if p.is_fast_track and state in ("personal_q", "personal"):
            fixed[state] = "fast_metal"
        if state in fixed:
            return MAP_POINTS[fixed[state]]
        if state == "to_entry":
            src = "parking" if p.is_parking_arrival else "curb"
            return self._interpolate(p, src, "entrance")
        if state == "to_checkin":
            return self._interpolate(p, "entrance", "checkin")
        if state == "to_kiosk":
            return self._interpolate(p, "entrance", "kiosk")
        if state == "to_bag":
            return self._interpolate(p, "kiosk" if p.uses_kiosk else "checkin", "bag_drop")
        if state == "to_security":
            src = p.move_from if p.move_from in MAP_POINTS else "entrance"
            return self._interpolate(p, src, "security_entry")
        if state == "to_gate":
            return self._interpolate(p, "security_exit", f"gate_{p.flight.gate.id}")
        return None

    # Рассчитывает положение пассажира внутри коридора по доле прошедшего времени этапа.
    def _interpolate(self, p, source, target):
        a = MAP_POINTS.get(source, MAP_POINTS["entrance"])
        b = MAP_POINTS.get(target, MAP_POINTS["security_entry"])
        duration = max(0.001, p.state_duration)
        t = min(1.0, max(0.0, (self.controller.env.now - p.state_start) / duration))
        return (a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t)

    # Цвет маркера кодирует статус/тип пассажира: опоздание, успех, движение, fast-track, багаж.
    def _passenger_color(self, p):
        if p.state == "missed":
            return C["red"]
        if p.state == "at_gate":
            return C["mint"]
        if p.state.startswith("to_"):
            return C["blue"]
        if p.is_fast_track:
            return C["mint"]
        if p.has_bag:
            return C["amber"]
        return C["cyan"]

    # Первичное создание точек пассажиров на Canvas и привязка клика к карточке пассажира.
    def _draw_passenger_markers(self):
        if not self.controller:
            return
        c = self.map_canvas
        for p in self.controller.env.passengers:
            if p.started_at is None or not self._passenger_visible(p):
                continue
            pos = self._map_pos(p)
            if not pos:
                continue
            x, y = self._xy(pos)
            # Deterministic station jitter avoids a single unreadable pile of points.
            n = zlib.crc32(p.id.encode("utf-8"))
            if not p.state.startswith("to_"):
                x += ((n % 11) - 5) * 1.7 * self.map_scale[0]
                y += (((n // 11) % 11) - 5) * 1.6 * self.map_scale[1]
            r = max(2, 3.1 * min(self.map_scale))
            color = self._passenger_color(p)
            item = c.create_oval(x-r, y-r, x+r, y+r, fill=color,
                                 outline="#f1fbff" if p is self.selected_passenger else "",
                                 width=1, tags=("passenger",))
            self.passenger_items[p.id] = item
            self.item_passengers[item] = p
            c.tag_bind(item, "<Button-1>", lambda e, passenger=p: self.select_passenger(passenger))

    # Обновляет координаты, цвета и видимость уже созданных маркеров без полной перерисовки карты.
    def _sync_passenger_markers(self):
        if not self.controller:
            return
        c = self.map_canvas
        env = self.controller.env
        visible_ids = set()
        for p in env.passengers:
            if p.started_at is None:
                continue
            pos = self._map_pos(p)
            if pos is None:
                continue
            visible_ids.add(p.id)
            item = self.passenger_items.get(p.id)
            if item is None:
                x, y = self._xy(pos)
                r = max(2, 3.1 * min(self.map_scale))
                item = c.create_oval(x-r, y-r, x+r, y+r, tags=("passenger",))
                self.passenger_items[p.id] = item
                self.item_passengers[item] = p
                c.tag_bind(item, "<Button-1>", lambda e, passenger=p: self.select_passenger(passenger))
            x, y = self._xy(pos)
            n = zlib.crc32(p.id.encode("utf-8"))
            if not p.state.startswith("to_"):
                x += ((n % 11) - 5) * 1.7 * self.map_scale[0]
                y += (((n // 11) % 11) - 5) * 1.6 * self.map_scale[1]
            r = max(2, 3.1 * min(self.map_scale))
            c.coords(item, x-r, y-r, x+r, y+r)
            c.itemconfigure(item, fill=self._passenger_color(p),
                            outline=C["white"] if p is self.selected_passenger else "",
                            width=1 if p is self.selected_passenger else 0)
            c.itemconfigure(item, state="normal" if self._passenger_visible(p) else "hidden")
        for pid in list(self.passenger_items):
            if pid not in visible_ids:
                item = self.passenger_items.pop(pid)
                self.item_passengers.pop(item, None)
                c.delete(item)

    # Проверяет фильтр по состоянию/типу досмотра и, при необходимости, выбранному рейсу.
    def _passenger_visible(self, p):
        mode = self.filter_mode.get()
        if self.flight_filter is not None and p.flight.id != self.flight_filter:
            return False
        if mode == "ACTIVE":
            return not p.completed
        if mode == "FAST":
            return p.is_fast_track
        if mode == "STD":
            return not p.is_fast_track
        if mode == "ALERT":
            return p.state == "missed"
        return True

    # После смены переключателя фильтра обновляет видимость точек пассажиров.
    def _apply_filter(self):
        self._sync_passenger_markers()

    # ---------------------------------------------------------------- simulation controls
    # Создаёт вычислительную модель только при первом запуске и проверяет конфигурацию.
    # replace() отделяет параметры текущего прогона от формы редактирования параметров.
    def _ensure_controller(self):
        if self.controller is None:
            try:
                self.config_model.validate()
                self.controller = SimController(replace(self.config_model))
            except Exception as exc:
                messagebox.showerror("Ошибка параметров", str(exc), parent=self)
                return False
            self.selected_passenger = None
            self.last_states = {}
            self.flight_filter = None
            self._draw_map()
            self._render_flight_board()
            self._update_hud()
        return True

    # Останавливает запланированный callback Tkinter, чтобы не осталось лишних циклов обновления.
    def _cancel_tick(self):
        if self.tick_after_id is not None:
            try:
                self.after_cancel(self.tick_after_id)
            except tk.TclError:
                pass
            self.tick_after_id = None

    # Переключает запуск/паузу. В режиме запуска периодически планирует _tick через after().
    def toggle_play(self):
        if self.playing:
            self.playing = False
            self._cancel_tick()
            self.play_btn.configure(text="▶  ПРОДОЛЖИТЬ", bg=C["mint"], fg=C["bg"])
            self._set_status("ПАУЗА", C["amber"])
            return
        if not self._ensure_controller():
            return
        if self.controller.env.now >= self.controller.env.sim_time:
            self.reset_sim()
            if not self._ensure_controller():
                return
        self.playing = True
        self.play_btn.configure(text="Ⅱ  ПАУЗА", bg=C["amber"], fg=C["bg"])
        self._set_status("СИМУЛЯЦИЯ ВЫПОЛНЯЕТСЯ", C["mint"])
        self.tick_after_id = self.after(self.FRAME_MS, self._tick)

    # Пошаговый режим: продвигает модель ровно на одну виртуальную минуту, если нет автозапуска.
    def step_once(self):
        if self.playing:
            return
        if not self._ensure_controller():
            return
        finished = self.controller.step(1.0)
        self._after_simulation_update()
        if finished:
            self._finish_simulation()
        else:
            self._set_status("ПОШАГОВЫЙ РЕЖИМ · ПАУЗА", C["amber"])

    # Полный сброс: уничтожает контроллер старого прогона, очищает маркеры/KPI и возвращает часы.
    def reset_sim(self):
        self.playing = False
        self._cancel_tick()
        self.controller = None
        self.selected_passenger = None
        self.passenger_items.clear()
        self.item_passengers.clear()
        self.last_states.clear()
        self.flight_filter = None
        self.filter_mode.set("ALL")
        self.clock_lbl.configure(text=fmt_clock(0, self.config_model.sim_start_hour))
        self.play_btn.configure(text="▶  СТАРТ", bg=C["mint"], fg=C["bg"])
        self._set_status("ГОТОВ К ЗАПУСКУ", C["muted"])
        self._render_idle_board()
        self._draw_map()
        self._clear_inspector()
        for key, val in self.kpi_values.items():
            val.configure(text="—")
        for key, val in self.snapshot_values.items():
            val.configure(text="—")
        self.staff_label.configure(text="СОТРУДНИКИ ДОСМОТРА  —")
        for canvas, value in self.resource_widgets.values():
            canvas.delete("all"); value.configure(text="—")

    # Один кадр анимации. За 50 мс реального времени модель проходит speed * 0.05 виртуальных минут.
    # Значит, при speed=24 проходит 1.2 модельной минуты за кадр (24 модельные минуты за реальную секунду).
    # Важно: подпись шкалы «1× реальное время» не совпадает с этой размерностью: при speed=1
    # модель продвигается на 1 виртуальную минуту за реальную секунду, то есть примерно в 60 раз быстрее.
    def _tick(self):
        self.tick_after_id = None
        if not self.playing or self.controller is None:
            return
        dt = max(0.01, self.speed.get() * self.FRAME_SECONDS)
        finished = self.controller.step(dt)
        self._after_simulation_update()
        if finished:
            self._finish_simulation()
        else:
            self.tick_after_id = self.after(self.FRAME_MS, self._tick)

    # Завершает автоматический режим и фиксирует обновление итоговых показателей.
    def _finish_simulation(self):
        self.playing = False
        self._cancel_tick()
        self.play_btn.configure(text="↻  ПЕРЕЗАПУСК", bg=C["mint"], fg=C["bg"])
        self._set_status("МОДЕЛИРОВАНИЕ ЗАВЕРШЕНО", C["cyan"])
        self._after_simulation_update()
        self._log_event("Система", "Симуляция завершена. Итоговые показатели обновлены.")

    # Меняет подпись и цвет индикатора состояния приложения.
    def _set_status(self, text, color):
        self.status_lbl.configure(text=text, fg=color)
        self.status_dot.delete("dot")
        self.status_dot.create_oval(1, 1, 9, 9, fill=color, outline="", tags="dot")

    # Единая точка синхронизации GUI после шага модели: часы, журнал, карта, табло, KPI, аналитика.
    def _after_simulation_update(self):
        if not self.controller:
            return
        env = self.controller.env
        self.clock_lbl.configure(text=fmt_clock(env.now, self.controller.cfg.sim_start_hour))
        self._capture_events()
        self._sync_passenger_markers()
        self._update_flight_board()
        self._update_hud()
        self._update_inspector()
        self._update_event_window()
        self._refresh_analytics()

    # Сравнивает прошлое и текущее состояние каждого пассажира и записывает важные переходы.
    def _capture_events(self):
        if not self.controller:
            return
        env = self.controller.env
        for p in env.passengers:
            old = self.last_states.get(p.id)
            if p.state != old:
                if p.state in ("at_gate", "missed", "reticket_q", "manual_bag_q", "personal_q"):
                    self._log_event(p.id, f"{p.flight.label} · {STATE_LABELS.get(p.state, p.state)}")
                self.last_states[p.id] = p.state

    # Добавляет запись с виртуальным временем; хранит не более 400 последних сообщений.
    def _log_event(self, subject, message):
        active_cfg = self.controller.cfg if self.controller else self.config_model
        clock = fmt_clock(self.controller.env.now if self.controller else 0,
                          active_cfg.sim_start_hour)
        self.event_log.append(f"{clock}   {subject:<12}  {message}")
        if len(self.event_log) > 400:
            self.event_log = self.event_log[-400:]

    # ---------------------------------------------------------------- flight board
    # Показывает условные строки расписания до запуска вычислительной модели.
    def _render_idle_board(self):
        for widget in self.flight_rows.winfo_children():
            widget.destroy()
        self.flight_row_widgets = {}
        self.flight_count_label.configure(text=f"{self.config_model.num_flights} РЕЙСОВ")
        for i in range(self.config_model.num_flights):
            row = tk.Frame(self.flight_rows, bg=C["bg2"], highlightthickness=1,
                           highlightbackground=C["line"])
            row.pack(fill="x", pady=2)
            make_label(row, f"РЕЙС {i+1:02d}", color=C["muted"], size=8, mono=True,
                       bg=C["bg2"]).pack(side="left", padx=8, pady=7)
            make_label(row, "ПО РАСПИСАНИЮ", color=C["dim"], size=7, mono=True,
                       bg=C["bg2"]).pack(side="right", padx=8)
        self.flight_canvas.configure(scrollregion=self.flight_canvas.bbox("all"))

    # После создания контроллера заполняет табло фактическими рейсами, выходами и перевозчиками.
    def _render_flight_board(self):
        for widget in self.flight_rows.winfo_children():
            widget.destroy()
        self.flight_row_widgets = {}
        env = self.controller.env
        self.flight_count_label.configure(text=f"{len(env.flights)} АКТИВНО")
        for f in env.flights:
            row = tk.Frame(self.flight_rows, bg=C["bg2"], highlightthickness=1,
                           highlightbackground=C["line"])
            row.pack(fill="x", pady=2)
            top = tk.Frame(row, bg=C["bg2"]); top.pack(fill="x", padx=8, pady=(5, 0))
            flight_name = make_label(top, f.label, color=C["text"], size=9, bold=True,
                                      mono=True, bg=C["bg2"])
            flight_name.pack(side="left")
            gate_name = make_label(top, f"ВЫХОД {f.gate.id:02d} · ТЕРМ. {f.gate.terminal} · "
                                   f"{'БЮДЖЕТ' if f.airline_type == 'budget' else 'КЛАССИКА'}",
                                   color=C["cyan"], size=7, mono=True, bg=C["bg2"])
            gate_name.pack(side="left", padx=7)
            dep_time = make_label(top, fmt_clock(f.departure_time, self.controller.cfg.sim_start_hour),
                                  color=C["amber"], size=8, mono=True, bg=C["bg2"])
            dep_time.pack(side="right")
            bottom = tk.Frame(row, bg=C["bg2"]); bottom.pack(fill="x", padx=8, pady=(1, 5))
            status_lbl = make_label(bottom, "ПО РАСПИСАНИЮ", color=C["amber"], size=7,
                                    bold=True, mono=True, bg=C["bg2"])
            status_lbl.pack(side="left")
            counts_lbl = make_label(bottom, "ВОВРЕМЯ 0 · ОПОЗДАНИЯ 0", color=C["muted"],
                                    size=7, mono=True, bg=C["bg2"])
            counts_lbl.pack(side="right")
            def bind_tree(widget, fid=f.id):
                widget.bind("<Button-1>", lambda e, flight_id=fid: self._select_flight(flight_id))
                for child in widget.winfo_children():
                    bind_tree(child, fid)
            bind_tree(row)
            self.flight_row_widgets[f.id] = (row, status_lbl, counts_lbl)
        self.flight_canvas.configure(scrollregion=self.flight_canvas.bbox("all"))
        self._update_flight_board()

    # Определяет, открыт ли ещё интервал до закрытия посадки или время вылета уже прошло.
    def _flight_status(self, f):
        now = self.controller.env.now
        deadline = f.departure_time - self.controller.cfg.boarding_close_min
        if now < deadline:
            return "ПО РАСПИСАНИЮ", C["amber"]
        if now < f.departure_time:
            return "ПОСАДКА ЗАКРЫВАЕТСЯ", C["mint"]
        return "ВЫЛЕТЕЛ", C["muted"]

    # Включает/снимает фильтр выбранного рейса, чтобы на схеме выделить его пассажиров.
    def _select_flight(self, fid):
        if self.flight_filter == fid:
            self.flight_filter = None
        else:
            self.flight_filter = fid
        self._sync_passenger_markers()
        self._update_flight_board()
        self._log_event("Табло", f"Фильтр рейса {fid if self.flight_filter else 'снят'}")

    # Обновляет статусы рейсов и счётчики пассажиров, успевших/опоздавших к выходу.
    def _update_flight_board(self):
        if not self.controller:
            return
        env = self.controller.env
        for f in env.flights:
            widgets = self.flight_row_widgets.get(f.id)
            if not widgets:
                continue
            row, status_lbl, counts_lbl = widgets
            status, color = self._flight_status(f)
            values = env.stats.per_flight.get(f.id, {})
            ok, late = values.get("ok", 0), values.get("late", 0)
            status_lbl.configure(text=status, fg=color)
            counts_lbl.configure(text=f"ВОВРЕМЯ {ok}  ·  ОПОЗДАНИЯ {late}")
            selected_bg = C["panel3"] if self.flight_filter == f.id else C["bg2"]
            row.configure(bg=selected_bg, highlightbackground=C["cyan"] if self.flight_filter == f.id else C["line"])
            for widget in row.winfo_children():
                widget.configure(bg=selected_bg)
                for child in widget.winfo_children():
                    child.configure(bg=selected_bg)

    # ---------------------------------------------------------------- passenger inspector
    # Обрабатывает клик по маркеру пассажира и открывает его данные в инспекторе справа.
    def select_passenger(self, passenger):
        self.selected_passenger = passenger
        self._update_inspector()
        self._sync_passenger_markers()

    # Возвращает карточку пассажира к начальному состоянию «ничего не выбрано».
    def _clear_inspector(self):
        self.inspector_badge.configure(text="НЕТ ВЫБОРА", fg=C["dim"])
        self.inspector_title.configure(text="Выберите точку пассажира")
        self.inspector_subtitle.configure(text="Пассажирская карточка появится после выбора точки на карте.")
        for val in self.inspector_fields.values():
            val.configure(text="—")

    # Собирает подробности выбранного пассажира из объекта Passenger и выводит этап, маршрут,
    # накопленное ожидание, время до закрытия посадки и число повторных проверок.
    def _update_inspector(self):
        p = self.selected_passenger
        if not p or not self.controller:
            return
        now = self.controller.env.now
        elapsed = max(0.0, now - (p.started_at if p.started_at is not None else p.arrival_time))
        deadline = p.flight.departure_time - self.controller.cfg.boarding_close_min
        time_left = deadline - now
        zone = "УСКОРЕННЫЙ ДОСМОТР" if p.is_fast_track else "СТАНДАРТНЫЙ ДОСМОТР"
        state_color = self._passenger_color(p)
        self.inspector_badge.configure(text="ВЫБРАН", fg=C["cyan"])
        self.inspector_title.configure(text=p.id, fg=C["text"])
        self.inspector_subtitle.configure(text=f"{p.flight.label}  ·  {zone}  ·  {p.detail}")
        data = {
            "flight": f"{p.flight.label}  /  ВЫХОД {p.flight.gate.id:02d} · ТЕРМИНАЛ {p.flight.gate.terminal} · "
                      f"{'БЮДЖЕТНЫЙ' if p.flight.airline_type == 'budget' else 'КЛАССИЧЕСКИЙ'} ПЕРЕВОЗЧИК",
            "state": STATE_LABELS.get(p.state, p.state),
            "arrival": f"{fmt_clock(p.arrival_time, self.controller.cfg.sim_start_hour)}  ·  {'ПАРКОВКА' if p.is_parking_arrival else 'ВЫСАДКА'}  ·  {elapsed:.1f} мин в системе" + (" · ЗАВЕРШЁН" if p.completed else " · В ПРОЦЕССЕ"),
            "wait": f"{p.wait_total:.1f} мин  ·  {len(p.wait_by_resource)} этапов ожидания",
            "deadline": f"{fmt_clock(deadline, self.controller.cfg.sim_start_hour)}  ·  " +
                        (f"+{abs(time_left):.1f} мин после закрытия посадки" if time_left < 0 else f"{time_left:.1f} мин до закрытия посадки") +
                        (f"  ·  ПОСЛЕ ДОСМОТРА {p.flight.departure_time - p.security_end_time:.1f} мин"
                         if p.security_end_time is not None and p.state != "missed" else
                         "  ·  ПОСЛЕ ДОСМОТРА Н/Д" if p.state == "missed" else "  ·  ПОСЛЕ ДОСМОТРА ожидается"),
            "route": f"{'РЕГИСТРАЦИЯ' if p.needs_checkin else 'ОНЛАЙН РЕГИСТРАЦИЯ'}  →  {'СДАЧА БАГАЖА' if p.has_bag else 'БЕЗ БАГАЖА'}  →  {zone}  →  ВЫХОД {p.flight.gate.id:02d}",
            "checks": f"{'КИОСК' if p.uses_kiosk else 'СТОЙКА' if p.needs_checkin else 'ОНЛАЙН'}  ·  ПОВТОРНЫЕ ПРОВЕРКИ ДОКУМЕНТОВ {p.doc_retries}  ·  РЕНТГЕН + МЕТАЛЛОДЕТЕКТОР ПАРАЛЛЕЛЬНО",
        }
        for key, value in data.items():
            self.inspector_fields[key].configure(text=value,
                fg=state_color if key == "state" else C["text"])

    # ---------------------------------------------------------------- HUD updates
    # Получает summary() и обновляет основные KPI, состояние аэропорта, полосы загрузки и персонал.
    def _update_hud(self):
        if not self.controller:
            return
        env = self.controller.env
        d = summary(env)
        values = {
            "planned": str(len(env.passengers)), "processed": str(d["total"]),
            "ontime": str(d["on_time"]), "missed": str(d["missed"]),
            "miss_pct": f"{d['missed_pct']:.1f}%",
            "mean_time": f"{d['mean_time']:.1f} мин",
        }
        for key, value in values.items():
            self.kpi_values[key].configure(text=value)
        started = sum(1 for p in env.passengers if p.started_at is not None)
        active = sum(1 for p in env.passengers if p.started_at is not None and not p.completed)
        ожидается = sum(1 for p in env.passengers if p.started_at is None)
        queues = (env.checkin.queue_length() + env.bag_drop.queue_length() +
                  env.kiosk.queue_length() + env.security.queue_length())
        self.snapshot_values["planned"].configure(text=str(len(env.passengers)))
        self.snapshot_values["started"].configure(text=f"АКТИВНО  {active}")
        self.snapshot_values["complete"].configure(text=str(d["total"]))
        self.snapshot_values["queues"].configure(text=str(queues))

        resource_specs = [
            ("checkin", env.checkin, "checkin"), ("bag_drop", env.bag_drop, "bag_drop"),
            ("std_xray", env.security, "std_xray"), ("fast_xray", env.security, "fast_xray"),
            ("std_doc", env.security, "std_doc"), ("fast_doc", env.security, "fast_doc"),
        ]
        for key, hub, station in resource_specs:
            util = hub.utilization(station)
            active_count = hub.busy.get(station, 0)
            queue_count = hub.queue_length(station)
            canvas, label = self.resource_widgets[key]
            canvas.delete("all")
            width = max(10, canvas.winfo_width())
            canvas.create_rectangle(0, 0, width, 7, fill=C["bg2"], outline="")
            color = C["mint"] if util < .65 else C["amber"] if util < .85 else C["red"]
            canvas.create_rectangle(0, 0, width*min(1.0, util), 7, fill=color, outline="")
            label.configure(text=f"{pct(util)}  ·  {active_count} ЗАНЯТО  ·  ОЧЕРЕДЬ {queue_count}")
        self.staff_label.configure(text=f"СОТРУДНИКИ ДОСМОТРА   {pct(env.security.staff_utilization())}  ·  {env.security.staff_used:.1f}/{env.security.staff_capacity}")

    # ---------------------------------------------------------------- secondary windows
    # Открывает форму редактирования Config с вкладками потоков, ресурсов и времени операций.
    def open_parameters(self):
        if self.parameters_window and self.parameters_window.winfo_exists():
            self.parameters_window.lift(); return
        win = tk.Toplevel(self)
        self.parameters_window = win
        win.title("SRA · Параметры модели")
        win.geometry("850x820")
        win.configure(bg=C["bg"])
        win.transient(self)
        header = tk.Frame(win, bg=C["panel2"], height=54); header.pack(fill="x")
        header.pack_propagate(False)
        make_label(header, "ПАРАМЕТРЫ МОДЕЛИ", color=C["cyan"], size=12,
                   bold=True, mono=True, bg=C["panel2"]).pack(side="left", padx=18, pady=16)
        make_label(header, "ДЕЙСТВУЮТ ПОСЛЕ СБРОСА", color=C["amber"], size=8,
                   bold=True, mono=True, bg=C["panel2"]).pack(side="right", padx=18)
        note = tk.Label(win, text=("Параметры, помеченные †, заданы синтетически: файлы хронометража в исходном комплекте не приложены. "
                                   "Их можно менять в этом окне. Значения из условия (оборудование, персонал, расстояния и скорость дорожки) сохранены."),
                        bg=C["bg"], fg=C["muted"], font=(FONT, 8), justify="left", wraplength=800)
        note.pack(fill="x", padx=18, pady=10)

        tabs = ttk.Notebook(win, style="Dark.TNotebook")
        tabs.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        self.param_vars = {}
        groups = {
            "ПОТОКИ": [
                ("num_flights", "Количество рейсов", "int", "1–10"),
                ("seed", "Зерно генератора случайных чисел", "int", "Повторяемость"),
                ("walk_speed", "Скорость ходьбы †, фут/мин", "float", "Рабочее допущение: 250 фут/мин"),
                ("boarding_close_min", "Закрытие посадки, мин †", "float", "Допущение: посадка закрывается за 15 минут до вылета"),
                ("parking_share", "Прибытие через парковку", "float", "0.80 по условию"),
                ("prob_needs_checkin", "Нужна регистрация", "float", "0.50 по условию"),
                ("prob_has_bag", "Доля багажа · классические перевозчики †", "float", "Синтетическое допущение: 0.35"),
                ("prob_has_bag_budget", "Доля багажа · бюджетные перевозчики †", "float", "Синтетическое допущение: 0.65"),
                ("budget_checkin_factor", "Множитель времени регистрации бюджетных рейсов †", "float", "Синтетическое допущение: 1.15"),
                ("prob_fast_track", "Доля пассажиров ускоренной зоны †", "float", "Синтетическое допущение: 0.25"),
                ("prob_doc_fail", "Вероятность ошибки документов †", "float", "Синтетическое допущение: 0.01"),
                ("prob_manual_xray", "Вероятность ручного досмотра багажа †", "float", "Синтетическое допущение: 0.05"),
                ("prob_personal_check", "Вероятность личного досмотра †", "float", "Синтетическое допущение: 0.03"),
                ("prob_kiosk_adoption", "Доля использования киосков †", "float", "Синтетическое допущение: 0.60"),
                ("prob_kiosk_assist", "Доля пользователей киоска с помощью агента", "float", "1% по заданию"),
                ("kiosk_count", "Количество киосков", "int", "0 в базовой системе"),
                ("moving_walkway_length", "Длина движущейся дорожки, футов", "int", "0, 300, 500 или 900 футов"),
            ],
            "РЕСУРСЫ": [
                ("checkin_capacity", "Стойки регистрации", "int", "20 по курсовой"),
                ("bag_scanner_cap", "Сканеры зарегистрированного багажа", "int", "3 по курсовой"),
                ("bag_drop_staff", "Сотрудники у сканеров багажа", "int", "6 по курсовой"),
                ("security_staff", "Общий персонал досмотра", "int", "40 по курсовой"),
                ("std_doc", "Стандарт · проверка документов", "int", "6 по заданию"),
                ("std_xray", "Стандарт · рентген-сканеры", "int", "6 по заданию"),
                ("std_prep", "Стандарт · места подготовки вещей", "int", "3 на сканер = 18"),
                ("std_metal", "Стандарт · металлодетекторы", "int", "3 по заданию"),
                ("std_pickup", "Стандарт · места получения вещей", "int", "5 на сканер = 30"),
                ("std_manual_bag", "Стандарт · ручной досмотр багажа", "int", "6 по заданию"),
                ("std_personal", "Стандарт · личный досмотр", "int", "3 по заданию"),
                ("fast_doc", "Ускоренная зона · проверка документов", "int", "4 по заданию"),
                ("fast_xray", "Ускоренная зона · рентген-сканеры", "int", "4 по заданию"),
                ("fast_prep", "Ускоренная зона · места подготовки", "int", "3 на сканер = 12"),
                ("fast_metal", "Ускоренная зона · металлодетекторы", "int", "2 по заданию"),
                ("fast_pickup", "Ускоренная зона · места получения", "int", "5 на сканер = 20"),
                ("fast_manual_bag", "Ускоренная зона · ручной досмотр багажа", "int", "4 по заданию"),
                ("fast_personal", "Ускоренная зона · личный досмотр", "int", "2 по заданию"),
            ],
            "ВРЕМЯ ОПЕРАЦИЙ": [
                ("reg_time", "Регистрация, мин †", "pair", "Минимум, максимум; синтетически задано"),
                ("bag_drop_time", "Сдача багажа, мин †", "pair", "Минимум, максимум; синтетически задано"),
                ("doc_check_time", "Проверка документов, мин †", "pair", "Минимум, максимум; синтетически задано"),
                ("prep_time", "Подготовка вещей, мин †", "pair", "Минимум, максимум; синтетически задано"),
                ("xray_time", "Рентген, мин †", "pair", "Минимум, максимум; синтетически задано"),
                ("metal_time", "Металлодетектор, мин †", "pair", "Минимум, максимум; синтетически задано"),
                ("pickup_time", "Получение вещей, мин †", "pair", "Минимум, максимум; синтетически задано"),
                ("manual_check_time", "Дополнительная проверка, мин †", "pair", "Минимум, максимум; синтетически задано"),
                ("reticket_time", "Повторное оформление, мин †", "pair", "Минимум, максимум; синтетически задано"),
                ("kiosk_time", "Киоск, мин", "triple", "Минимум, наиболее вероятное, максимум по заданию"),
                ("advanced_xray_factor", "Коэффициент времени рентгена †", "float", "1.0 — базовая скорость; ниже 1.0 ускоряет все рентген-каналы (сценарное допущение)"),
            ],
        }
        for tab_name, fields in groups.items():
            tab = tk.Frame(tabs, bg=C["panel"])
            tabs.add(tab, text=tab_name)
            canvas = tk.Canvas(tab, bg=C["panel"], highlightthickness=0)
            scrollbar = ttk.Scrollbar(tab, orient="vertical", command=canvas.yview)
            form = tk.Frame(canvas, bg=C["panel"])
            form.bind("<Configure>", lambda e, cnv=canvas: cnv.configure(scrollregion=cnv.bbox("all")))
            canvas.create_window((0, 0), window=form, anchor="nw")
            canvas.configure(yscrollcommand=scrollbar.set)
            scrollbar.pack(side="right", fill="y"); canvas.pack(side="left", fill="both", expand=True)
            for i, (key, label, kind, hint) in enumerate(fields):
                current = getattr(self.config_model, key)
                if kind in ("pair", "triple"):
                    current = ", ".join(str(v) for v in current)
                var = tk.StringVar(value=str(current))
                self.param_vars[key] = (var, kind)
                row = tk.Frame(form, bg=C["panel"])
                row.pack(fill="x", padx=16, pady=5)
                left = tk.Frame(row, bg=C["panel"]); left.pack(side="left", fill="x", expand=True)
                make_label(left, label, color=C["text"], size=8).pack(anchor="w")
                make_label(left, hint, color=C["dim"], size=7).pack(anchor="w", pady=(2, 0))
                entry = tk.Entry(row, textvariable=var, width=18, bg=C["bg2"], fg=C["cyan"],
                                 insertbackground=C["cyan"], relief="flat", bd=0,
                                 font=(MONO, 9), highlightthickness=1,
                                 highlightbackground=C["line"], highlightcolor=C["cyan"])
                entry.pack(side="right", padx=(8, 0), ipady=5)
                tk.Frame(form, bg=C["line"], height=1).pack(fill="x", padx=16)

        footer = tk.Frame(win, bg=C["bg"]); footer.pack(fill="x", padx=16, pady=(0, 14))
        make_button(footer, "ВОССТАНОВИТЬ ПО УМОЛЧАНИЮ", self._restore_parameters,
                    outline=True, accent=C["line2"], compact=True).pack(side="left")
        make_button(footer, "ПРИМЕНИТЬ ПАРАМЕТРЫ", self._save_parameters,
                    accent=C["mint"]).pack(side="right")

    # Загружает текущие значения Config в текстовые поля формы параметров.
    def _restore_parameters(self):
        if not self.parameters_window or not self.parameters_window.winfo_exists():
            return
        fresh = Config()
        for key, (var, kind) in self.param_vars.items():
            val = getattr(fresh, key)
            if kind in ("pair", "triple"):
                val = ", ".join(str(v) for v in val)
            var.set(str(val))

    # Преобразует значения формы в типы Config, проверяет их и сохраняет новую конфигурацию.
    # Уже идущий прогон не меняется: новые значения применяются после сброса/нового запуска.
    def _save_parameters(self):
        updated = replace(self.config_model)
        try:
            for key, (var, kind) in self.param_vars.items():
                raw = var.get().strip().replace(";", ",")
                if kind == "int":
                    value = int(raw)
                elif kind == "float":
                    value = float(raw.replace(",", "."))
                else:
                    parts = [float(x.strip()) for x in raw.split(",") if x.strip()]
                    if len(parts) != (2 if kind == "pair" else 3):
                        raise ValueError(f"{key}: укажите {2 if kind == 'pair' else 3} числа через запятую")
                    value = tuple(parts)
                    if tuple(sorted(value)) != value:
                        raise ValueError(f"{key}: значения должны идти по возрастанию")
                setattr(updated, key, value)
            updated.validate()
            for key in ("reg_time", "bag_drop_time", "doc_check_time", "prep_time", "xray_time",
                        "metal_time", "pickup_time", "manual_check_time", "reticket_time", "kiosk_time"):
                vals = getattr(updated, key)
                if any(v < 0 for v in vals):
                    raise ValueError(f"{key}: время не может быть отрицательным")
        except Exception as exc:
            messagebox.showerror("Некорректные параметры", str(exc), parent=self.parameters_window)
            return
        self.config_model = updated
        self._log_event("Параметры", "Конфигурация обновлена; изменения вступят в силу после сброса.")
        if self.controller:
            messagebox.showinfo("Параметры сохранены",
                                "Новая конфигурация сохранена. Текущий прогон не изменён; нажмите «СБРОС» для нового прогона.",
                                parent=self.parameters_window)
        else:
            self._draw_map()
            self._render_idle_board()
            self.parameters_window.destroy()
            self.parameters_window = None

    # Создаёт отдельное окно с журналом ключевых событий симуляции.
    def open_event_log(self):
        if self.event_window and self.event_window.winfo_exists():
            self.event_window.lift(); self._update_event_window(); return
        win = tk.Toplevel(self); self.event_window = win
        win.title("SRA · Журнал событий"); win.geometry("820x560"); win.configure(bg=C["bg"])
        header = tk.Frame(win, bg=C["panel2"], height=48); header.pack(fill="x"); header.pack_propagate(False)
        make_label(header, "ЖУРНАЛ СОБЫТИЙ СИСТЕМЫ", color=C["cyan"], size=11,
                   bold=True, mono=True, bg=C["panel2"]).pack(side="left", padx=16, pady=14)
        self.event_text = tk.Text(win, bg=C["bg2"], fg=C["text"], insertbackground=C["cyan"],
                                  relief="flat", bd=0, font=(MONO, 9), wrap="none")
        self.event_text.pack(fill="both", expand=True, padx=12, pady=12)
        self._update_event_window()

    # Перерисовывает последние записи журнала, если дополнительное окно открыто.
    def _update_event_window(self):
        if not self.event_window or not self.event_window.winfo_exists() or not hasattr(self, "event_text"):
            return
        self.event_text.configure(state="normal")
        self.event_text.delete("1.0", "end")
        self.event_text.insert("end", "\n".join(self.event_log[-300:]) or "Событий пока нет.")
        self.event_text.see("end")
        self.event_text.configure(state="disabled")

    # Открывает окно операционной аналитики: доля опозданий, ожидания, загрузка и история очередей.
    def open_analytics(self):
        if self.analytics_window and self.analytics_window.winfo_exists():
            self.analytics_window.lift(); self._refresh_analytics(); return
        win = tk.Toplevel(self); self.analytics_window = win
        win.title("Операционная аналитика"); win.geometry("1040x720"); win.configure(bg=C["bg"])
        header = tk.Frame(win, bg=C["panel2"], height=55); header.pack(fill="x"); header.pack_propagate(False)
        make_label(header, "ОПЕРАЦИОННАЯ АНАЛИТИКА", color=C["cyan"], size=12,
                   bold=True, mono=True, bg=C["panel2"]).pack(side="left", padx=18, pady=17)
        self.analytics_summary = make_label(win, "Запустите симуляцию, чтобы увидеть метрики.",
                                            color=C["muted"], size=9, bg=C["bg"])
        self.analytics_summary.pack(anchor="w", padx=18, pady=12)
        charts = tk.Frame(win, bg=C["bg"]); charts.pack(fill="both", expand=True, padx=14, pady=8)
        self.analytics_canvas = tk.Canvas(charts, bg=C["panel"], highlightthickness=1,
                                          highlightbackground=C["line"])
        self.analytics_canvas.pack(fill="both", expand=True)
        self._refresh_analytics()

    # Перестраивает графические индикаторы по актуальному summary() и временным рядам Stats.timeline.
    def _refresh_analytics(self):
        if not self.analytics_window or not self.analytics_window.winfo_exists():
            return
        c = self.analytics_canvas; c.delete("all")
        if not self.controller:
            self.analytics_summary.configure(text="Запустите симуляцию, чтобы увидеть метрики.")
            return
        env = self.controller.env; d = summary(env)
        benchmark = "В ДИАПАЗОНЕ" if 10 <= d["missed_pct"] <= 15 else "ВНЕ ДИАПАЗОНА · НУЖНА КАЛИБРОВКА"
        self.analytics_summary.configure(text=(
            f"Обслужено {d['total']} / {len(env.passengers)}   ·   Опоздания {d['missed_pct']:.1f}%   ·   "
            f"Среднее время в системе {d['mean_time']:.1f} мин   ·   Среднее ожидание {d['mean_wait']:.1f} мин   ·   "
            f"После досмотра {d['mean_air_time']:.1f} мин   ·   Пропускная способность {d['throughput_per_hour']:.1f} пасс./ч   ·   "
            f"Исторический ориентир из задания 10–15%: {benchmark}."))
        w = max(600, c.winfo_width()); h = max(400, c.winfo_height())
        # Missed-rate gauge.
        c.create_text(35, 28, text="ДОЛЯ ОПОЗДАНИЙ НА РЕЙС", fill=C["muted"], anchor="w",
                      font=(MONO, 9, "bold"))
        base_x, base_y, bar_w = 35, 58, min(420, w*0.43)
        c.create_rectangle(base_x, base_y, base_x+bar_w, base_y+18, fill=C["bg2"], outline="")
        c.create_rectangle(base_x+bar_w*.10, base_y, base_x+bar_w*.15, base_y+18,
                           fill="#245545", outline="")
        rate_w = bar_w * min(1, d["missed_pct"]/100)
        c.create_rectangle(base_x, base_y, base_x+rate_w, base_y+18,
                           fill=C["red"] if d["missed_pct"] > 15 else C["mint"], outline="")
        c.create_text(base_x+bar_w+14, base_y+9, text=f"{d['missed_pct']:.1f}%",
                      fill=C["text"], anchor="w", font=(MONO, 12, "bold"))
        c.create_text(35, 110, text="СРЕДНЕЕ ОЖИДАНИЕ ПО РЕСУРСАМ · МИН", fill=C["muted"],
                      anchor="w", font=(MONO, 9, "bold"))
        resource_names = {
            "checkin": "Регистрация", "bag_drop": "Сдача багажа", "kiosk": "Киоски",
            "doc_std": "Документы · стандарт", "doc_fast": "Документы · ускоренный",
            "prep_std": "Подготовка · стандарт", "prep_fast": "Подготовка · ускоренный",
            "xray_std": "Рентген · стандарт", "xray_fast": "Рентген · ускоренный",
            "metal_std": "Металлодетектор · стандарт", "metal_fast": "Металлодетектор · ускоренный",
            "pickup_std": "Получение · стандарт", "pickup_fast": "Получение · ускоренный",
            "manual_bag_std": "Ручной досмотр · стандарт", "manual_bag_fast": "Ручной досмотр · ускоренный",
            "personal_std": "Личный досмотр · стандарт", "personal_fast": "Личный досмотр · ускоренный",
            "reticket": "Повторное оформление", "kiosk_assist": "Помощь у киоска",
            "security_staff": "Персонал досмотра",
        }
        waits = sorted(d["wait_means"].items(), key=lambda x: x[1], reverse=True)[:10]
        max_wait = max([v for _, v in waits] + [1])
        for i, (name, value) in enumerate(waits):
            y = 145 + i*32
            c.create_text(35, y+7, text=resource_names.get(name, name).upper(), fill=C["text"], anchor="w",
                          font=(MONO, 8))
            bx = 190; bw = min(360, w*.34)
            c.create_rectangle(bx, y, bx+bw, y+14, fill=C["bg2"], outline="")
            c.create_rectangle(bx, y, bx+bw*value/max_wait, y+14,
                               fill=C["amber"] if value > 5 else C["cyan"], outline="")
            c.create_text(bx+bw+10, y+7, text=f"{value:.1f} мин", fill=C["muted"],
                          anchor="w", font=(MONO, 8))
        # Utilization block on the right.
        right_x = max(590, int(w*.60))
        c.create_text(right_x, 28, text="ЗАГРУЗКА РЕСУРСОВ", fill=C["muted"], anchor="w",
                      font=(MONO, 9, "bold"))
        util_items = sorted(d["util_means"].items(), key=lambda x: x[1], reverse=True)[:12]
        for i, (name, value) in enumerate(util_items):
            y = 60 + i*29
            c.create_text(right_x, y+6, text=resource_names.get(name, name).upper(), fill=C["text"], anchor="w",
                          font=(MONO, 7))
            bx = right_x+135; bw = max(80, w-bx-65)
            c.create_rectangle(bx, y, bx+bw, y+12, fill=C["bg2"], outline="")
            color = C["red"] if value >= .85 else C["amber"] if value >= .65 else C["mint"]
            c.create_rectangle(bx, y, bx+bw*value, y+12, fill=color, outline="")
            c.create_text(bx+bw+8, y+6, text=f"{value*100:.0f}%", fill=C["muted"],
                          anchor="w", font=(MONO, 7))

        # Queue history sampled by the model every two simulation minutes.
        graph_top = max(462, h - 132)
        graph_bottom = h - 31
        graph_left, graph_right = 35, w - 35
        c.create_text(graph_left, graph_top-16, text="ДЛИНА ОЧЕРЕДЕЙ ВО ВРЕМЕНИ",
                      fill=C["muted"], anchor="w", font=(MONO, 8, "bold"))
        c.create_rectangle(graph_left, graph_top, graph_right, graph_bottom,
                           fill=C["bg2"], outline=C["line"])
        series = [
            ("queue_std_xray", "РЕНТГЕН · СТАНДАРТ", C["amber"]),
            ("queue_fast_xray", "РЕНТГЕН · УСКОРЕННЫЙ", C["mint"]),
            ("queue_checkin", "РЕГИСТРАЦИЯ", C["cyan"]),
            ("queue_bag_drop", "СДАЧА БАГАЖА", C["violet"]),
        ]
        timeline = env.stats.timeline
        selected = [(key, label, color, timeline.get(key, []))
                    for key, label, color in series if timeline.get(key)]
        max_queue = max([v for _, _, _, values in selected for _, v in values] + [1])
        if selected:
            total_minutes = max(1.0, env.sim_time)
            plot_h = graph_bottom - graph_top - 8
            plot_w = graph_right - graph_left - 10
            for key, label, color, values in selected:
                coords = []
                for minute, value in values:
                    px = graph_left + 5 + plot_w * minute / total_minutes
                    py = graph_bottom - 4 - plot_h * value / max_queue
                    coords.extend((px, py))
                if len(coords) >= 4:
                    c.create_line(*coords, fill=color, width=1.5, smooth=True)
            for i, (_, label, color, _) in enumerate(selected):
                lx = graph_left + 6 + i*125
                c.create_line(lx, graph_bottom+12, lx+15, graph_bottom+12, fill=color, width=2)
                c.create_text(lx+20, graph_bottom+12, text=label, fill=C["muted"],
                              anchor="w", font=(MONO, 6))

    # Открывает лабораторию сценариев модернизации и выводит рамки сравнения по бюджету.
    def open_scenarios(self):
        if self.scenario_window and self.scenario_window.winfo_exists():
            self.scenario_window.lift(); return
        win = tk.Toplevel(self); self.scenario_window = win
        win.title("SRA · Сценарии модернизации"); win.geometry("960x680"); win.configure(bg=C["bg"])
        header = tk.Frame(win, bg=C["panel2"], height=55); header.pack(fill="x"); header.pack_propagate(False)
        make_label(header, "ЛАБОРАТОРИЯ СЦЕНАРИЕВ  /  МОДЕРНИЗАЦИЯ", color=C["cyan"],
                   size=12, bold=True, mono=True, bg=C["panel2"]).pack(side="left", padx=18, pady=16)
        make_label(header, "БЮДЖЕТ:  $1,000,000", color=C["amber"], size=8,
                   bold=True, mono=True, bg=C["panel2"]).pack(side="right", padx=18)
        tk.Label(win, text=("Все сценарии рассчитываются с одинаковым начальным значением генератора случайных чисел. Стоимость оборудования взята из условия. "
                           "Изменения персонала/эксплуатационных расходов в капитальный бюджет не включены."),
                 bg=C["bg"], fg=C["muted"], font=(FONT, 8), wraplength=900, justify="left").pack(anchor="w", padx=18, pady=10)
        top = tk.Frame(win, bg=C["bg"]); top.pack(fill="x", padx=18, pady=(0, 10))
        self.scenario_status = make_label(top, "ГОТОВО К РАСЧЁТУ", color=C["muted"], size=8,
                                           mono=True, bg=C["bg"])
        self.scenario_status.pack(side="left")
        make_button(top, "РАССЧИТАТЬ ВСЕ СЦЕНАРИИ", self._run_scenarios,
                    accent=C["mint"]).pack(side="right")
        self.scenario_table = tk.Frame(win, bg=C["panel"])
        self.scenario_table.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        self._scenario_placeholder()
        foot = tk.Frame(win, bg=C["panel2"]); foot.pack(fill="x", padx=18, pady=(0, 14))
        make_label(foot, "ИСТОРИЧЕСКИЙ ОРИЕНТИР ИЗ УСЛОВИЯ: 10–15% ОПОЗДАНИЙ",
                   color=C["amber"], size=8, bold=True, mono=True, bg=C["panel2"]).pack(padx=12, pady=10)

    # Начальное сообщение в таблице сценариев до запуска расчётов.
    def _scenario_placeholder(self):
        for w in self.scenario_table.winfo_children(): w.destroy()
        make_label(self.scenario_table, "Нажмите «РАССЧИТАТЬ ВСЕ СЦЕНАРИИ», чтобы сравнить варианты модернизации.",
                   color=C["muted"], size=9).pack(padx=20, pady=25)

    # Запускает отдельную полную симуляцию для каждого варианта с одинаковым seed.
    # Так сравнивается влияние изменений конфигурации при одинаковой случайной базе.
    def _run_scenarios(self):
        base = replace(self.config_model)
        scenarios = [
            ("БАЗОВЫЙ ВАРИАНТ", base, 0, "Текущая конфигурация"),
            ("+5 СТОЕК РЕГИСТРАЦИИ", replace(base, checkin_capacity=base.checkin_capacity+5),
             5*5000, "Дополнительные стойки регистрации"),
            ("+4 КИОСКА САМОРЕГИСТРАЦИИ", replace(base, kiosk_count=base.kiosk_count+4),
             4*20000, "Киоски · принятие 60% как допущение"),
            ("+1 СКАНЕР СДАВАЕМОГО БАГАЖА", replace(base, bag_scanner_cap=base.bag_scanner_cap+1,
                                             bag_drop_staff=base.bag_drop_staff+2),
             50000, "Сканер багажа + 2 сотрудника"),
            ("+1 УСОВЕРШЕНСТВОВАННЫЙ РЕНТГЕН", replace(base, std_xray=base.std_xray+1,
                                           std_prep=base.std_prep+3, std_pickup=base.std_pickup+5),
             150000, "Дополнительный канал; ускорение ускорение усовершенствованного рентгена не выделено без данных о числе лотков"),
            ("ДОРОЖКА 500 ФУТОВ", replace(base, moving_walkway_length=500),
             50000, "Движущаяся дорожка длиной 500 футов; скорость 5 фут/с по условию"),
            ("КОМБИНИРОВАННЫЙ ПАКЕТ", replace(base, checkin_capacity=base.checkin_capacity+5,
                                          kiosk_count=base.kiosk_count+4,
                                          bag_scanner_cap=base.bag_scanner_cap+1,
                                          bag_drop_staff=base.bag_drop_staff+2,
                                          std_xray=base.std_xray+1,
                                          std_prep=base.std_prep+3,
                                          std_pickup=base.std_pickup+5),
             305000, "Комбинация четырёх улучшений; ускорение сканирования не выделено отдельно без данных о числе лотков"),
        ]
        try:
            results = []
            for name, cfg, cost, note in scenarios:
                sim = SimController(cfg)
                sim.env.run(sim.env.sim_time)
                d = summary(sim.env)
                results.append((name, d, cost, note))
        except Exception as exc:
            messagebox.showerror("Ошибка сценария", str(exc), parent=self.scenario_window)
            return
        for w in self.scenario_table.winfo_children(): w.destroy()
        headings = ["СЦЕНАРИЙ", "ОПОЗДАНИЯ", "СР. ВРЕМЯ", "ОЖИДАНИЕ РЕНТГЕНА", "ЗАТРАТЫ", "БЮДЖЕТ"]
        widths = [30, 11, 14, 16, 13, 11]
        header = tk.Frame(self.scenario_table, bg=C["panel2"]); header.pack(fill="x")
        for i, (txt, width) in enumerate(zip(headings, widths)):
            make_label(header, txt, color=C["muted"], size=7, bold=True, mono=True,
                       bg=C["panel2"], width=width, anchor="w").grid(row=0, column=i, padx=5, pady=10, sticky="w")
        for name, d, cost, note in results:
            row = tk.Frame(self.scenario_table, bg=C["bg2"], highlightthickness=1,
                           highlightbackground=C["line"])
            row.pack(fill="x", pady=3)
            vals = [name, f"{d['missed_pct']:.1f}%", f"{d['mean_time']:.1f} мин",
                    f"{d['wait_means'].get('xray_std', 0):.1f} мин", f"${cost:,.0f}",
                    "В ПРЕДЕЛАХ" if cost <= 1_000_000 else "ПРЕВЫШЕНИЕ"]
            colors = [C["cyan"], C["red"] if d["missed_pct"] > 15 else C["mint"],
                      C["text"], C["amber"], C["text"], C["mint"] if cost <= 1_000_000 else C["red"]]
            for i, (txt, width, color) in enumerate(zip(vals, widths, colors)):
                make_label(row, txt, color=color, size=8, bold=(i in (0,1)), mono=True,
                           bg=C["bg2"], width=width, anchor="w").grid(row=0, column=i, padx=5, pady=10, sticky="w")
            make_label(self.scenario_table, note, color=C["dim"], size=7,
                       bg=C["panel"]).pack(anchor="w", padx=12, pady=(0, 4))
        baseline = results[0][1]
        self.scenario_status.configure(
            text=f"БАЗОВЫЙ ВАРИАНТ ДОЛЯ ОПОЗДАНИЙ {baseline['missed_pct']:.1f}%  ·  " +
                 ("В ДИАПАЗОНЕ 10–15%" if 10 <= baseline["missed_pct"] <= 15 else "ВНЕ ДИАПАЗОНА — ПРОВЕРЬТЕ ДОПУЩЕНИЯ"),
            fg=C["mint"] if 10 <= baseline["missed_pct"] <= 15 else C["amber"])


if __name__ == "__main__":
    app = AirportControlApp()
    app.mainloop()
