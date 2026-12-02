from __future__ import annotations

import heapq
import math
import random
from collections import defaultdict
from dataclasses import dataclass, field
from statistics import mean, median
from typing import Callable, Optional



ARRIVAL_BINS = [
    (120, 110, 1), (110, 100, 7), (100, 90, 12), (90, 80, 16),
    (80, 70, 20), (70, 60, 10), (60, 50, 9), (50, 40, 8),
    (40, 30, 9), (30, 20, 5), (20, 10, 3), (10, 0, 0),
]
ARRIVAL_WEIGHTS = [x[2] for x in ARRIVAL_BINS]


@dataclass
# Центральная конфигурация эксперимента: скорости, вероятности, длительности операций,
# число обслуживающих устройств и сотрудников. SimController получает копию этого объекта.
class Config:
    # Route geometry and time rules (feet, minutes).
    walk_speed: float = 250.0  # assumed; not specified in coursework
    boarding_close_min: float = 15.0  # implementation assumption
    parking_share: float = 0.80  # coursework
    parking_walk_distance: tuple[float, float] = (1000.0, 2500.0)  # coursework

    # Passenger routing probabilities.
    prob_needs_checkin: float = 0.50  # coursework
    prob_has_bag: float = 0.35  # synthetic assumption: conventional airline profile
    prob_has_bag_budget: float = 0.65  # synthetic assumption: budget airline profile
    prob_fast_track: float = 0.25  # synthetic assumption; no measured share supplied
    prob_doc_fail: float = 0.01  # synthetic assumption
    prob_manual_xray: float = 0.05  # synthetic assumption; retained from supplied code
    prob_personal_check: float = 0.03  # synthetic assumption so body-search flow is represented
    budget_checkin_factor: float = 1.15  # synthetic: budget-airline check-in takes slightly longer
    prob_kiosk_assist: float = 0.01  # coursework: 1% of kiosk users need agent assistance

    # Service-time assumptions from the supplied Python model (minutes).
    reg_time: tuple[float, float] = (2.0, 5.0)
    bag_drop_time: tuple[float, float] = (1.0, 3.0)
    doc_check_time: tuple[float, float] = (0.25, 0.75)
    prep_time: tuple[float, float] = (0.50, 1.20)
    xray_time: tuple[float, float] = (0.35, 1.00)
    metal_time: tuple[float, float] = (0.20, 0.60)
    pickup_time: tuple[float, float] = (0.30, 1.00)
    manual_check_time: tuple[float, float] = (2.0, 6.0)
    reticket_time: tuple[float, float] = (3.0, 7.0)

    checkin_capacity: int = 20
    bag_scanner_cap: int = 3
    bag_drop_staff: int = 6  # 2 staff per bag scanner (coursework)
    std_doc: int = 6
    std_xray: int = 6
    std_prep: int = 18
    std_metal: int = 3
    std_pickup: int = 30
    fast_doc: int = 4
    fast_xray: int = 4
    fast_prep: int = 12
    fast_metal: int = 2
    fast_pickup: int = 20
    std_manual_bag: int = 6
    fast_manual_bag: int = 4
    std_personal: int = 3
    fast_personal: int = 2
    security_staff: int = 40  # shared pool from coursework

    kiosk_count: int = 0
    prob_kiosk_adoption: float = 0.60  # synthetic scenario assumption, editable
    kiosk_time: tuple[float, float, float] = (0.5, 1.5, 4.5)  # coursework triangular min/mode/max

    moving_walkway_length: int = 0  # permitted values: 0, 300, 500, 900 ft
    moving_walkway_speed: float = 300.0  # ft/min = 5 ft/sec

    advanced_xray_factor: float = 1.0

    num_flights: int = 6
    seed: int = 42
    sim_start_hour: int = 8
    horizon_after_last_departure: float = 200.0

    # Проверяет исходные данные до запуска: диапазоны вероятностей, положительность
    # скоростей и вместимостей, допустимые варианты длины дорожки и корректность интервалов.
    # Благодаря этому некорректный сценарий останавливается до начала расчёта.
    def validate(self) -> None:
        if int(self.num_flights) != self.num_flights or not 1 <= int(self.num_flights) <= 10:
            raise ValueError("Количество рейсов должно быть целым числом от 1 до 10.")
        finite_scalars = {
            "walk_speed": self.walk_speed,
            "boarding_close_min": self.boarding_close_min,
            "horizon_after_last_departure": self.horizon_after_last_departure,
            "advanced_xray_factor": self.advanced_xray_factor,
            "budget_checkin_factor": self.budget_checkin_factor,
            "moving_walkway_speed": self.moving_walkway_speed,
        }
        for name, value in finite_scalars.items():
            if not math.isfinite(float(value)):
                raise ValueError(f"{name}: требуется конечное числовое значение.")
        if self.walk_speed <= 0:
            raise ValueError("Скорость ходьбы должна быть больше нуля.")
        if self.boarding_close_min < 0:
            raise ValueError("Время закрытия посадки не может быть отрицательным.")
        if self.horizon_after_last_departure <= 0:
            raise ValueError("Горизонт после последнего вылета должен быть больше нуля.")
        if not 0 <= int(self.sim_start_hour) <= 23:
            raise ValueError("Час начала симуляции должен быть в диапазоне 0–23.")
        for name in (
            "parking_share", "prob_needs_checkin", "prob_has_bag",
            "prob_has_bag_budget", "prob_fast_track", "prob_doc_fail", "prob_manual_xray",
            "prob_personal_check", "prob_kiosk_adoption", "prob_kiosk_assist",
        ):
            value = getattr(self, name)
            if not 0 <= value <= 1:
                raise ValueError(f"{name}: значение должно быть в диапазоне 0–1.")
        for name in (
            "checkin_capacity", "bag_scanner_cap", "bag_drop_staff", "std_doc",
            "std_xray", "std_prep", "std_metal", "std_pickup", "fast_doc",
            "fast_xray", "fast_prep", "fast_metal", "fast_pickup",
            "std_manual_bag", "fast_manual_bag", "std_personal",
            "fast_personal", "security_staff",
        ):
            value = getattr(self, name)
            if int(value) != value or int(value) < 1:
                raise ValueError(f"{name}: требуется целое число не меньше 1.")
        if self.bag_drop_staff < 2:
            raise ValueError("Для одного сканера багажа требуется не менее двух сотрудников.")
        if int(self.kiosk_count) != self.kiosk_count or self.kiosk_count < 0:
            raise ValueError("Количество киосков должно быть целым неотрицательным числом.")
        if self.advanced_xray_factor <= 0:
            raise ValueError("Коэффициент времени рентгена должен быть больше нуля.")
        if self.budget_checkin_factor <= 0:
            raise ValueError("Коэффициент времени регистрации бюджетного перевозчика должен быть больше нуля.")
        if self.moving_walkway_speed <= 0:
            raise ValueError("Скорость движущейся дорожки должна быть больше нуля.")
        if self.moving_walkway_length not in (0, 300, 500, 900):
            raise ValueError("Длина движущейся дорожки должна быть 0, 300, 500 или 900 футов.")
        for name, length in (("reg_time", 2), ("bag_drop_time", 2), ("doc_check_time", 2),
                             ("prep_time", 2), ("xray_time", 2), ("metal_time", 2),
                             ("pickup_time", 2), ("manual_check_time", 2),
                             ("reticket_time", 2), ("kiosk_time", 3),
                             ("parking_walk_distance", 2)):
            values = getattr(self, name)
            if len(values) != length or any(not math.isfinite(float(v)) or v < 0 for v in values):
                raise ValueError(f"{name}: ожидается {length} конечных неотрицательных значений.")
            if tuple(sorted(values)) != tuple(values):
                raise ValueError(f"{name}: значения должны идти по возрастанию.")
        if any(not math.isfinite(float(v)) for v in self.parking_walk_distance):
            raise ValueError("Дистанция от парковки должна содержать конечные значения.")
        if self.parking_walk_distance[0] <= 0:
            raise ValueError("Минимальная дистанция от парковки должна быть положительной.")


@dataclass
# Выход на посадку: номер, терминал и расстояние от начала терминала.
class Gate:
    id: int
    terminal: str
    distance_from_terminal_start: float


@dataclass
# Рейс: перевозчик, момент вылета (в минутах от начала моделирования),
# число пассажиров и назначенный выход. Время хранится не как часы, а как число минут.
class Flight:
    id: int
    airline: str
    departure_time: float  # minutes from sim_start_hour
    num_passengers: int
    gate: Optional[Gate] = None
    airline_type: str = "traditional"  # synthetic classification for generated demand

    @property
    def label(self) -> str:
        return f"{self.airline}{self.id:02d}"


@dataclass
# Агент модели. У каждого пассажира собственный маршрут, случайный генератор,
# текущее состояние, накопленное ожидание и отметки времени прохождения этапов.
class Passenger:
    id: str
    flight: Flight
    arrival_time: float
    needs_checkin: bool
    has_bag: bool
    is_fast_track: bool
    is_parking_arrival: bool
    uses_kiosk: bool = False
    state: str = "pending"
    state_start: float = 0.0
    state_duration: float = 0.0
    at_gate_time: Optional[float] = None
    security_end_time: Optional[float] = None
    started_at: Optional[float] = None
    wait_total: float = 0.0
    wait_by_resource: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    doc_retries: int = 0
    detail: str = "Ожидает прибытия"
    move_from: Optional[str] = None
    move_to: Optional[str] = None
    branch_status: dict[str, str] = field(default_factory=dict)
    completed: bool = False
    rng: random.Random = field(default_factory=random.Random, repr=False)


# Накопитель результатов одного прогона: времена, ожидания, количество опозданий,
# статистика по рейсам и временные ряды для графиков очередей/загрузки.
class Stats:
    def __init__(self) -> None:
        self.time_in_system: list[float] = []
        self.total_wait: list[float] = []
        self.air_times: list[float] = []
        self.wait_times: dict[str, list[float]] = defaultdict(list)
        self.on_time = 0
        self.missed = 0
        self.per_flight: dict[int, dict[str, int]] = defaultdict(lambda: {"ok": 0, "late": 0})
        self.timeline: dict[str, list[tuple[float, int]]] = defaultdict(list)

    # Вызывается один раз, когда пассажир дошёл до выхода. Флаг completed защищает
    # статистику от повторной записи одного и того же пассажира.
    def record(self, p: Passenger, success: bool, t_sys: float, air_time: Optional[float]) -> None:
        if p.completed:
            return
        p.completed = True
        self.time_in_system.append(t_sys)
        self.total_wait.append(p.wait_total)
        if air_time is not None:
            self.air_times.append(air_time)
        if success:
            self.on_time += 1
            self.per_flight[p.flight.id]["ok"] += 1
        else:
            self.missed += 1
            self.per_flight[p.flight.id]["late"] += 1


# Движок дискретных событий. В куче heapq хранится календарь (время, номер-порядок, callback).
# Модельное время env.now перескакивает от события к событию, а не идёт по секундам.
class EventEnvironment:
    """Small deterministic discrete-event scheduler used instead of an external package."""

    def __init__(self) -> None:
        self.now = 0.0
        self._events: list[tuple[float, int, Callable[[], None]]] = []
        self._sequence = 0
        self.stats = Stats()

    # Добавляет событие через delay минут от текущего модельного времени.
    # sequence обеспечивает однозначный порядок, если несколько событий назначены на один момент.
    def schedule(self, delay: float, callback: Callable[[], None]) -> None:
        at = max(self.now, self.now + float(delay))
        self._sequence += 1
        heapq.heappush(self._events, (at, self._sequence, callback))

    # Извлекает и выполняет все события с отметкой времени <= until.
    # После обработки календаря переводит часы модели точно на целевое время.
    def run(self, until: float) -> None:
        target = max(self.now, float(until))
        while self._events and self._events[0][0] <= target:
            at, _, callback = heapq.heappop(self._events)
            self.now = at
            callback()
        self.now = target


@dataclass
# Заявка пассажира на ресурс: станция, длительность обслуживания, приоритет,
# требуемые единицы персонала и callback, который продолжит маршрут после обслуживания.
class _Request:
    priority: int
    sequence: int
    station: str
    passenger: Passenger
    queue_state: str
    service_state: str
    duration: float
    callback: Callable[[], None]
    staff_units: float
    request_time: float
    wait_key: str
    display_state: bool = True
    started_at: Optional[float] = None


# Универсальная подсистема обслуживания. Учитывает две независимые границы:
# количество устройств на каждой станции и общий лимит доступных сотрудников.
# Один экземпляр обслуживает регистрацию, другой — багаж, ещё один — весь досмотр.
class ServiceHub:
    """Stations with individual equipment limits and a shared staff pool."""

    def __init__(self, env: EventEnvironment, capacities: dict[str, int], staff_capacity: int,
                 name: str) -> None:
        self.env = env
        self.capacities = dict(capacities)
        self.staff_capacity = int(staff_capacity)
        self.name = name
        self.busy: dict[str, int] = defaultdict(int)
        self.staff_used = 0
        self.pending: list[_Request] = []
        self._seq = 0
        self.busy_time: dict[str, float] = defaultdict(float)
        self.staff_busy_time = 0.0
        self.active_started: dict[str, list[tuple[float, float]]] = defaultdict(list)
        self.staff_active: list[tuple[float, float]] = []

    # Пассажир встаёт в очередь. Заявка сохраняется, состояние пассажира меняется
    # на queue_state (если display_state=True), затем диспетчер пробует запустить обслуживание.
    def request(self, station: str, p: Passenger, queue_state: str, service_state: str,
                duration: float, callback: Callable[[], None], *, priority: int = 10,
                staff_units: float = 1.0, wait_key: Optional[str] = None,
                display_state: bool = True) -> None:
        self._seq += 1
        req = _Request(
            priority=priority, sequence=self._seq, station=station, passenger=p,
            queue_state=queue_state, service_state=service_state,
            duration=max(0.0, float(duration)), callback=callback,
            staff_units=max(0.0, float(staff_units)), request_time=self.env.now,
            wait_key=wait_key or station, display_state=display_state,
        )
        self.pending.append(req)
        if display_state:
            p.state = queue_state
            p.state_start = self.env.now
            p.state_duration = 0.0
            p.detail = self._queue_detail(station)
        self._dispatch()

    # Обслуживание может начаться только при свободном оборудовании на станции
    # И одновременно при наличии требуемого количества сотрудников в общем пуле.
    def _can_start(self, req: _Request) -> bool:
        return (self.busy[req.station] < self.capacities.get(req.station, 0)
                and self.staff_used + req.staff_units <= self.staff_capacity)

    def _queue_detail(self, station: str) -> str:
        labels = {
            "checkin": "Очередь регистрации", "bag_drop": "Очередь сдачи багажа",
            "kiosk": "Очередь киосков саморегистрации",
        }
        if station in labels:
            return labels[station]
        if station.endswith("_doc"):
            return "Очередь проверки документов"
        if station.endswith("_prep"):
            return "Очередь подготовки вещей"
        if station.endswith("_xray"):
            return "Очередь рентген-сканирования"
        if station.endswith("_metal"):
            return "Очередь металлодетектора"
        if station.endswith("_pickup"):
            return "Очередь получения вещей"
        if "manual_bag" in station:
            return "Очередь ручного досмотра багажа"
        if "personal" in station:
            return "Очередь личного досмотра"
        return f"Очередь: {station}"

    # Начало обслуживания: фиксируем ожидание, занимаем устройство/персонал,
    # меняем состояние пассажира и планируем событие завершения через duration минут.
    def _start(self, req: _Request) -> None:
        p = req.passenger
        waited = max(0.0, self.env.now - req.request_time)
        p.wait_total += waited
        p.wait_by_resource[req.wait_key] += waited
        self.env.stats.wait_times[req.wait_key].append(waited)
        self.busy[req.station] += 1
        self.staff_used += req.staff_units
        req.started_at = self.env.now
        self.active_started[req.station].append((self.env.now, req.staff_units))
        self.staff_active.append((self.env.now, req.staff_units))
        if req.display_state:
            p.state = req.service_state
            p.state_start = self.env.now
            p.state_duration = req.duration
            p.detail = self._service_detail(req.station)
        self.env.schedule(req.duration, lambda r=req: self._finish(r))

    def _service_detail(self, station: str) -> str:
        labels = {
            "checkin": "Оформление посадочного талона", "bag_drop": "Приём зарегистрированного багажа",
            "kiosk": "Самостоятельная регистрация",
        }
        if station.endswith("_doc"):
            return "Проверка документов"
        if station.endswith("_prep"):
            return "Подготовка вещей и лотков"
        if station.endswith("_xray"):
            return "Рентген-сканирование ручной клади"
        if station.endswith("_metal"):
            return "Проход металлодетектора"
        if station.endswith("_pickup"):
            return "Получение вещей после досмотра"
        if "manual_bag" in station:
            return "Дополнительный досмотр ручной клади"
        if "personal" in station:
            return "Дополнительный личный досмотр"
        return labels.get(station, station)

    # Завершение операции: освобождаем ресурсы, добавляем занятое время,
    # выполняем callback следующего этапа и снова запускаем диспетчер очереди.
    def _finish(self, req: _Request) -> None:
        self.busy[req.station] -= 1
        self.staff_used -= req.staff_units
        self.busy_time[req.station] += req.duration
        self.staff_busy_time += req.duration * req.staff_units
        # Remove the matching active records. (Same-time jobs remain distinct.)
        self._remove_active(self.active_started[req.station], req.started_at, req.staff_units)
        self._remove_active(self.staff_active, req.started_at, req.staff_units)
        req.callback()
        self._dispatch()

    @staticmethod
    def _remove_active(records: list[tuple[float, float]], started_at: Optional[float], staff_units: float) -> None:
        for i in range(len(records) - 1, -1, -1):
            start, units = records[i]
            if units == staff_units and start == started_at:
                records.pop(i)
                return

    # Диспетчер упорядочивает заявки по приоритету, затем по времени поступления (FIFO).
    # Запускает все заявки, для которых сейчас хватает оборудования и персонала.
    def _dispatch(self) -> None:
        # Priority first (reticket requests use priority 0), then FIFO.
        self.pending.sort(key=lambda r: (r.priority, r.sequence))
        made_progress = True
        while made_progress:
            made_progress = False
            for i, req in enumerate(self.pending):
                if self._can_start(req):
                    self.pending.pop(i)
                    self._start(req)
                    made_progress = True
                    break

    # Возвращает число ожидающих заявок: по всей подсистеме или только на выбранной станции.
    def queue_length(self, station: Optional[str] = None) -> int:
        if station is None:
            return len(self.pending)
        return sum(1 for r in self.pending if r.station == station)

    # Доля времени, когда оборудование станции было занято: занятое время / (мощность * время).
    def utilization(self, station: str, elapsed: Optional[float] = None) -> float:
        t = max(1e-9, self.env.now if elapsed is None else elapsed)
        current = self.busy_time.get(station, 0.0)
        current += sum(max(0.0, self.env.now - start) for start, _ in self.active_started.get(station, []))
        cap = self.capacities.get(station, 0)
        return min(1.0, current / (max(1, cap) * t)) if cap else 0.0

    # Аналогичная метрика для общего пула сотрудников; учитывает, сколько единиц персонала
    # занимала каждая операция. Результат ограничен диапазоном 0..1.
    def staff_utilization(self, elapsed: Optional[float] = None) -> float:
        t = max(1e-9, self.env.now if elapsed is None else elapsed)
        current = self.staff_busy_time
        current += sum(max(0.0, self.env.now - start) * units for start, units in self.staff_active)
        return min(1.0, current / (max(1, self.staff_capacity) * t))

    def all_utilization(self) -> dict[str, float]:
        return {k: self.utilization(k) for k in self.capacities}


# Ten scheduled flights from the supplied model; times are minutes after 08:00.
_SCHEDULE_TEMPLATE = [
    # Carrier profile is an explicit synthetic grouping because the original
    # airline-level time study is not supplied with this project.
    ("SU", 200, 150, 1, "traditional"), ("SU", 220, 180, 6, "traditional"),
    ("S7", 260, 120, 2, "traditional"), ("S7", 300, 200, 7, "traditional"),
    ("U6", 340, 160, 3, "budget"), ("U6", 380, 170, 8, "budget"),
    ("N4", 420, 140, 4, "budget"), ("N4", 460, 190, 9, "budget"),
    ("DP", 500, 155, 5, "budget"), ("DP", 540, 165, 10, "budget"),
]


# Создаёт 10 выходов в двух терминалах и задаёт расстояния до них.
def build_gates() -> dict[int, Gate]:
    gates: dict[int, Gate] = {}
    for terminal, base in (("A", 1), ("B", 6)):
        # Gate 1/5 (and 6/10) are 400 ft from the terminal start per coursework.
        # The remaining three gates are positioned on the 750-ft terminal axis.
        distances = (400.0, 600.0, 750.0, 600.0, 400.0)
        for offset, distance in enumerate(distances):
            gate_id = base + offset
            gates[gate_id] = Gate(gate_id, terminal, distance)
    return gates


# Формирует расписание из шаблона: оставляет первые num_flights рейсов (от 1 до 10).
def build_schedule(gates: dict[int, Gate], num_flights: int) -> list[Flight]:
    n = max(1, min(int(num_flights), len(_SCHEDULE_TEMPLATE)))
    return [Flight(i + 1, row[0], float(row[1]), int(row[2]), gates[row[3]], row[4])
            for i, row in enumerate(_SCHEDULE_TEMPLATE[:n])]


# Вспомогательный расчёт пешего времени до выхода; основная логика маршрута
# дополнительно учитывает движущуюся дорожку в методе SimController._travel.
def walk_time_to_gate(gate: Gate, cfg: Config) -> float:
    return (1000.0 + gate.distance_from_terminal_start) / cfg.walk_speed


# Координатор бизнес-логики: создаёт пассажиров и ресурсы, задаёт события
# прибытия и проводит каждого пассажира по последовательности этапов аэропорта.
class SimController:
    """Controls a reproducible airport simulation in discrete time."""

    # Проверяем параметры, сохраняем их и создаём новое независимое окружение модели.
    def __init__(self, cfg: Config) -> None:
        cfg.validate()
        self.cfg = cfg
        self.env = EventEnvironment()
        self._setup()

    # Инициализация одного эксперимента: выходы, рейсы, пассажиры и обслуживающие ресурсы.
    # Главный seed порождает отдельный seed каждого пассажира — повторный прогон
    # с той же конфигурацией воспроизводит те же случайные решения.
    def _setup(self) -> None:
        cfg, env = self.cfg, self.env
        env.cfg = cfg
        env.gates = build_gates()
        env.flights = build_schedule(env.gates, cfg.num_flights)
        env.passengers: list[Passenger] = []

        env.checkin = ServiceHub(env, {"checkin": cfg.checkin_capacity}, cfg.checkin_capacity, "checkin")
        env.bag_drop = ServiceHub(env, {"bag_drop": cfg.bag_scanner_cap}, cfg.bag_drop_staff, "bag_drop")
        # Two agents can supervise up to three kiosks (coursework). Kiosk
        # transactions are self-service; occasional assistance uses check-in staff.
        kiosk_agents = max(1, math.ceil(2 * cfg.kiosk_count / 3))
        env.kiosk = ServiceHub(env, {"kiosk": max(1, cfg.kiosk_count)}, kiosk_agents, "kiosk")

        security_caps: dict[str, int] = {}
        for zone in ("std", "fast"):
            for name in ("doc", "xray", "prep", "metal", "pickup", "manual_bag", "personal"):
                attr = f"{zone}_{name}"
                security_caps[attr] = int(getattr(cfg, attr))
        env.security = ServiceHub(env, security_caps, cfg.security_staff, "security")
        env.resource_hubs = {
            "checkin": env.checkin, "bag_drop": env.bag_drop,
            "kiosk": env.kiosk, "security": env.security,
        }

        seed_rng = random.Random(cfg.seed)
        for flight in env.flights:
            for i in range(flight.num_passengers):
                passenger_seed = seed_rng.randrange(1, 2**31 - 1)
                prng = random.Random(passenger_seed)
                bin_index = prng.choices(range(len(ARRIVAL_BINS)), weights=ARRIVAL_WEIGHTS, k=1)[0]
                lo, hi, _ = ARRIVAL_BINS[bin_index]
                delta = prng.uniform(lo, hi)
                arrival = max(0.0, flight.departure_time - delta)
                needs_checkin = prng.random() < cfg.prob_needs_checkin
                bag_probability = (cfg.prob_has_bag_budget if flight.airline_type == "budget"
                                   else cfg.prob_has_bag)
                has_bag = needs_checkin and (prng.random() < bag_probability)
                is_fast = prng.random() < cfg.prob_fast_track
                parking = prng.random() < cfg.parking_share
                kiosk = needs_checkin and cfg.kiosk_count > 0 and prng.random() < cfg.prob_kiosk_adoption
                p = Passenger(
                    id=f"F{flight.id}-{i + 1:03d}", flight=flight,
                    arrival_time=arrival, needs_checkin=needs_checkin,
                    has_bag=has_bag, is_fast_track=is_fast,
                    is_parking_arrival=parking, uses_kiosk=kiosk, rng=prng,
                )
                env.passengers.append(p)
                env.schedule(arrival, lambda passenger=p: self._arrive(passenger))

        env.sim_time = max(f.departure_time for f in env.flights) + cfg.horizon_after_last_departure

        # Two-minute snapshots support the queue/utilization time-series views.
        def monitor() -> None:
            queue_values = {
                "checkin": env.checkin.queue_length("checkin"),
                "bag_drop": env.bag_drop.queue_length("bag_drop"),
                "kiosk": env.kiosk.queue_length("kiosk"),
            }
            for zone in ("std", "fast"):
                for stage in ("doc", "prep", "xray", "metal", "pickup", "manual_bag", "personal"):
                    station = f"{zone}_{stage}"
                    queue_values[station] = env.security.queue_length(station)
            for name, value in queue_values.items():
                env.stats.timeline[f"queue_{name}"].append((env.now, value))
            utilization_values = {
                "checkin": env.checkin.utilization("checkin"),
                "bag_drop": env.bag_drop.utilization("bag_drop"),
                "security_staff": env.security.staff_utilization(),
            }
            utilization_values.update(env.security.all_utilization())
            for name, value in utilization_values.items():
                env.stats.timeline[f"util_{name}"].append((env.now, value))
            if env.now + 2.0 <= env.sim_time:
                env.schedule(2.0, monitor)

        env.schedule(2.0, monitor)

    @staticmethod
    # Единая точка смены состояния пассажира. GUI использует state, state_start
    # и state_duration, чтобы показать этап и анимировать перемещение на карте.
    def _set_state(env: EventEnvironment, p: Passenger, state: str,
                   duration: float = 0.0, detail: Optional[str] = None,
                   move_from: Optional[str] = None, move_to: Optional[str] = None) -> None:
        p.state = state
        p.state_start = env.now
        p.state_duration = max(0.0, duration)
        p.move_from = move_from
        p.move_to = move_to
        if detail:
            p.detail = detail

    # Моделирует перемещение как событие с задержкой distance / speed.
    # На движущейся дорожке часть пути проходится с суммой скоростей пешехода и ленты.
    def _travel(self, p: Passenger, state: str, src: str, dst: str,
                distance: float, callback: Callable[[], None], *, moving_walkway: bool = False) -> None:
        distance = max(0.0, distance)
        duration = distance / self.cfg.walk_speed
        if moving_walkway and self.cfg.moving_walkway_length > 0:
            belt_distance = min(distance, float(self.cfg.moving_walkway_length))
            # Passengers walk while the belt moves at 5 ft/sec (coursework).
            duration = (belt_distance / (self.cfg.walk_speed + self.cfg.moving_walkway_speed)
                        + (distance - belt_distance) / self.cfg.walk_speed)
        self._set_state(self.env, p, state, duration,
                        detail="Перемещение по терминалу", move_from=src, move_to=dst)
        if duration <= 0:
            callback()
        else:
            self.env.schedule(duration, callback)

    # Событие появления пассажира в системе. Прибывшие с парковки сначала проходят
    # отдельный пеший участок; остальные начинают у входа терминала.
    def _arrive(self, p: Passenger) -> None:
        p.started_at = self.env.now
        if p.is_parking_arrival:
            distance = p.rng.uniform(*self.cfg.parking_walk_distance)
            self._travel(p, "to_entry", "parking", "entrance", distance,
                         lambda: self._after_entry(p))
        else:
            self._set_state(self.env, p, "entered", detail="Высадка у входа терминала")
            self._after_entry(p)

    # Разветвление маршрута после входа: пассажир либо идёт на регистрацию/киоск,
    # либо сразу направляется к досмотру, если зарегистрировался заранее.
    def _after_entry(self, p: Passenger) -> None:
        self._set_state(self.env, p, "entered", detail="Вход в зал вылета")
        if p.needs_checkin:
            if p.uses_kiosk:
                self._travel(p, "to_kiosk", "entrance", "kiosk", 75.0,
                             lambda: self._use_kiosk(p))
            else:
                self._travel(p, "to_checkin", "entrance", "checkin", 75.0,
                             lambda: self._use_checkin(p))
        else:
            self._travel(p, "to_security", "entrance", "security_entry", 150.0,
                         lambda: self._enter_security(p))

    # Саморегистрация: длительность задаётся треугольным распределением (min, mode, max).
    def _use_kiosk(self, p: Passenger) -> None:
        lo, mode, hi = self.cfg.kiosk_time
        duration = p.rng.triangular(lo, hi, mode)
        self.env.kiosk.request(
            "kiosk", p, "kiosk_q", "kiosk", duration,
            lambda: self._after_kiosk(p), wait_key="kiosk", staff_units=0,
        )

    # После киоска с заданной вероятностью требуется короткая помощь сотрудника.
    def _after_kiosk(self, p: Passenger) -> None:
        if p.rng.random() < self.cfg.prob_kiosk_assist:
            assist_time = p.rng.uniform(0.5, 1.0)
            self.env.checkin.request(
                "checkin", p, "checkin_q", "kiosk_assist", assist_time,
                lambda: self._after_checkin(p), wait_key="kiosk_assist",
            )
        else:
            self._after_checkin(p)

    # Обычная регистрация: равномерное время обслуживания; для бюджетного перевозчика
    # длительность умножается на отдельный коэффициент.
    def _use_checkin(self, p: Passenger, priority: int = 1) -> None:
        duration = p.rng.uniform(*self.cfg.reg_time)
        if p.flight.airline_type == "budget":
            duration *= self.cfg.budget_checkin_factor
        self.env.checkin.request(
            "checkin", p, "checkin_q", "checkin", duration,
            lambda: self._after_checkin(p), priority=priority,
            wait_key="checkin",
        )

    # После регистрации пассажир с багажом идёт на сдачу багажа, без багажа — к досмотру.
    def _after_checkin(self, p: Passenger) -> None:
        # The kiosk is placed in the check-in hall. Distances use the same
        # hall-to-bag-drop / hall-to-security legs as the counter route.
        source = "kiosk" if p.uses_kiosk else "checkin"
        if p.has_bag:
            self._travel(p, "to_bag", source, "bag_drop", 50.0,
                         lambda: self._use_bag_drop(p))
        else:
            self._travel(p, "to_security", source, "security_entry", 125.0,
                         lambda: self._enter_security(p))

    # Сдача багажа занимает один сканер и двух сотрудников одновременно.
    def _use_bag_drop(self, p: Passenger) -> None:
        duration = p.rng.uniform(*self.cfg.bag_drop_time)
        self.env.bag_drop.request(
            "bag_drop", p, "bag_q", "bag", duration,
            lambda: self._after_bag_drop(p), staff_units=2, wait_key="bag_drop",
        )

    def _after_bag_drop(self, p: Passenger) -> None:
        self._travel(p, "to_security", "bag_drop", "security_entry", 75.0,
                     lambda: self._enter_security(p))

    # Выбирает линию досмотра по признаку fast-track: ускоренную или стандартную.
    def _enter_security(self, p: Passenger) -> None:
        zone = "fast" if p.is_fast_track else "std"
        self._security_document_check(p, zone)

    # Первый этап досмотра — проверка документов в выбранной зоне.
    def _security_document_check(self, p: Passenger, zone: str) -> None:
        duration = p.rng.uniform(*self.cfg.doc_check_time)
        self.env.security.request(
            f"{zone}_doc", p, f"{zone}_doc_q", f"{zone}_doc", duration,
            lambda: self._after_document_check(p, zone), wait_key=f"doc_{zone}",
        )

    # При ошибке документов пассажир возвращается на переоформление (приоритет 0),
    # затем повторяет проверку. Ограничение повторов предотвращает бесконечный цикл.
    def _after_document_check(self, p: Passenger, zone: str) -> None:
        if p.rng.random() < self.cfg.prob_doc_fail and p.doc_retries < 5:
            p.doc_retries += 1
            self._set_state(self.env, p, "reticket_q", detail="Возврат за новым посадочным талоном")
            duration = p.rng.uniform(*self.cfg.reticket_time)
            self.env.checkin.request(
                "checkin", p, "reticket_q", "reticket", duration,
                lambda: self._security_document_check(p, zone),
                priority=0, wait_key="reticket",
            )
            return
        self._prepare_items(p, zone)

    # Подготовка ручной клади и лотков перед двумя параллельными проверками.
    # Требуется треть единицы персонала на пассажира согласно принятой схеме.
    def _prepare_items(self, p: Passenger, zone: str) -> None:
        duration = p.rng.uniform(*self.cfg.prep_time)
        self.env.security.request(
            f"{zone}_prep", p, f"{zone}_prep_q", f"{zone}_prep", duration,
            lambda: self._parallel_screening(p, zone), wait_key=f"prep_{zone}",
            staff_units=1.0 / 3.0,
        )

    # Рентген ручной клади и металлодетектор запускаются одновременно.
    # Счётчик remaining служит барьером: следующий этап начнётся только после обеих ветвей.
    def _parallel_screening(self, p: Passenger, zone: str) -> None:
        p.branch_status = {"xray": "queued", "metal": "queued"}
        p.detail = "Рентген ручной клади и металлодетектор выполняются параллельно"
        remaining = {"count": 2}

        def branch_finished(which: str) -> None:
            p.branch_status[which] = "done"
            remaining["count"] -= 1
            if remaining["count"] == 0:
                self._after_parallel_screening(p, zone)

        xray_duration = p.rng.uniform(*self.cfg.xray_time) * self.cfg.advanced_xray_factor
        metal_duration = p.rng.uniform(*self.cfg.metal_time)
        self.env.security.request(
            f"{zone}_xray", p, f"{zone}_xray_q", f"{zone}_xray", xray_duration,
            lambda: branch_finished("xray"), wait_key=f"xray_{zone}", display_state=True,
            staff_units=1.0,
        )
        self.env.security.request(
            f"{zone}_metal", p, f"{zone}_metal_q", f"{zone}_metal", metal_duration,
            lambda: branch_finished("metal"), wait_key=f"metal_{zone}", display_state=False,
            staff_units=1.0,
        )

    # После завершения обеих параллельных ветвей моделируется вероятность ручного досмотра багажа.
    def _after_parallel_screening(self, p: Passenger, zone: str) -> None:
        if p.rng.random() < self.cfg.prob_manual_xray:
            duration = p.rng.uniform(*self.cfg.manual_check_time)
            self.env.security.request(
                f"{zone}_manual_bag", p, "manual_bag_q", "manual_bag", duration,
                lambda: self._maybe_personal_check(p, zone), wait_key=f"manual_bag_{zone}",
            )
        else:
            self._maybe_personal_check(p, zone)

    # Дополнительная вероятностная ветка личного досмотра; если она не нужна,
    # пассажир сразу переходит к получению вещей.
    def _maybe_personal_check(self, p: Passenger, zone: str) -> None:
        if p.rng.random() < self.cfg.prob_personal_check:
            duration = p.rng.uniform(*self.cfg.manual_check_time)
            self.env.security.request(
                f"{zone}_personal", p, "personal_q", "personal", duration,
                lambda: self._pickup_items(p, zone), wait_key=f"personal_{zone}",
            )
        else:
            self._pickup_items(p, zone)

    # Получение вещей после завершения всех проверок. В данной модели этот этап
    # не расходует единицы общего персонала (staff_units=0).
    def _pickup_items(self, p: Passenger, zone: str) -> None:
        duration = p.rng.uniform(*self.cfg.pickup_time)
        self.env.security.request(
            f"{zone}_pickup", p, f"{zone}_pickup_q", f"{zone}_pickup", duration,
            lambda: self._leave_security(p), wait_key=f"pickup_{zone}", staff_units=0,
        )

    # Фиксирует время окончания досмотра и запускает путь от зоны досмотра к выходу.
    def _leave_security(self, p: Passenger) -> None:
        p.security_end_time = self.env.now
        gate = p.flight.gate
        distance = 1000.0 + gate.distance_from_terminal_start
        self._travel(p, "to_gate", "security_exit", f"gate_{gate.id}", distance,
                     lambda: self._at_gate(p), moving_walkway=True)

    # Финальное событие маршрута. Успех определяется прибытием не позже закрытия посадки,
    # то есть за boarding_close_min минут до вылета; результат записывается в Stats.
    def _at_gate(self, p: Passenger) -> None:
        p.at_gate_time = self.env.now
        deadline = p.flight.departure_time - self.cfg.boarding_close_min
        success = self.env.now <= deadline
        self._set_state(self.env, p, "at_gate" if success else "missed",
                        detail="Прибыл к выходу вовремя" if success else "Не успел к закрытию посадки")
        elapsed = self.env.now - (p.started_at if p.started_at is not None else p.arrival_time)
        air_time = max(0.0, p.flight.departure_time - p.security_end_time) if success and p.security_end_time is not None else None
        self.env.stats.record(p, success, elapsed, air_time)

    # Продвигает модель на dt минут (или до конца горизонта) и сообщает, завершён ли прогон.
    def step(self, dt: float) -> bool:
        target = min(self.env.now + max(0.0, float(dt)), self.env.sim_time)
        self.env.run(target)
        return self.env.now >= self.env.sim_time


# Безопасное среднее: для пустой выборки возвращает 0, а не вызывает ошибку.
def _mean_or_zero(values) -> float:
    return float(mean(values)) if values else 0.0


# Собирает KPI для интерфейса и отчёта: доли опозданий/успевших, времена,
# пропускную способность, ожидания по ресурсам, загрузку оборудования и статус пассажиров.
def summary(env: EventEnvironment) -> dict:
    s = env.stats
    total = s.on_time + s.missed
    scheduled = len(env.passengers)
    elapsed = max(1e-9, env.now)
    util: dict[str, float] = {}
    util.update({f"checkin": env.checkin.utilization("checkin")})
    util.update({f"bag_drop": env.bag_drop.utilization("bag_drop")})
    if env.cfg.kiosk_count > 0:
        util["kiosk"] = env.kiosk.utilization("kiosk")
    util.update(env.security.all_utilization())
    util["security_staff"] = env.security.staff_utilization()
    return {
        "total": total,
        "arrived": sum(1 for p in env.passengers if p.started_at is not None),
        "on_time": s.on_time,
        "missed": s.missed,
        # Coursework KPI: missed passengers / all passengers in the scheduled cohort.
        "missed_pct": 100.0 * s.missed / scheduled if scheduled else 0.0,
        "on_time_pct": 100.0 * s.on_time / scheduled if scheduled else 0.0,
        "scheduled": scheduled,
        "unresolved": max(0, scheduled - total),
        "mean_time": _mean_or_zero(s.time_in_system),
        "median_time": float(median(s.time_in_system)) if s.time_in_system else 0.0,
        "mean_wait": _mean_or_zero(s.total_wait),
        "mean_air_time": _mean_or_zero(s.air_times),
        "throughput_per_hour": total / (elapsed / 60.0) if elapsed else 0.0,
        "wait_means": {k: _mean_or_zero(v) for k, v in s.wait_times.items() if v},
        "util_means": util,
        "per_flight": {k: dict(v) for k, v in s.per_flight.items()},
        "completed": total,
        "in_progress": sum(1 for p in env.passengers if p.started_at is not None and not p.completed),
        "pending": sum(1 for p in env.passengers if p.started_at is None),
    }


if __name__ == "__main__":
    cfg = Config()
    controller = SimController(cfg)
    controller.env.run(controller.env.sim_time)
    result = summary(controller.env)
    print("Проверочный прогон модели аэропорта SRA")
    print(f"Обслужено пассажиров: {result['total']} / {len(controller.env.passengers)}")
    print(f"Успели к вылету: {result['on_time']} | Опоздали: {result['missed']} ({result['missed_pct']:.2f}%)")
    print(f"Среднее время в системе: {result['mean_time']:.2f} мин | Среднее ожидание: {result['mean_wait']:.2f} мин")
