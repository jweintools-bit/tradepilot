# -*- coding: utf-8 -*-
"""
tradepilot_core.py — чистая логика TradePilot (без MT5 и без Qt).

Формула лота идентична боту (mt5_trade_planner):
    sl_distance_price = |entry − sl|
    sl_distance_ticks = sl_distance_price / tick_size
    loss_per_lot_usd  = sl_distance_ticks × tick_value
    raw_volume        = risk_usd / loss_per_lot_usd
    volume            = round_down_to(volume_step), clamp [vol_min, vol_max]

i18n: warnings и reject'ы — КОДЫ + параметры, без готового текста.
Текст собирает UI-слой по словарю переводов (см. tradepilot.py: TR).
Warn = (code: str, params: dict). PanelReject.reason — код, .params — данные.

ЧЕК-ЛИСТ ПРИ ДОБАВЛЕНИИ ФУНКЦИОНАЛА (соблюдать!):
  1. новый warning/reject → только код+params здесь, текст ru+en в TR (UI);
  2. новое поле UI → подписи ru+en, тултип ru+en, раздел в справке help_text;
  3. прогнать test_tradepilot_core.py и test_tradepilot_i18n.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_UP
from typing import Dict, List, Optional, Tuple

CORE_REVISION = "1.3.1"  # сверяется UI-слоем при старте (рассинхрон файлов)

Warn = Tuple[str, Dict]  # (код, параметры) — текст собирает UI


# ─── Символьный снапшот (пер-брокерные параметры из symbol_info) ─────────────

@dataclass(frozen=True)
class SymbolSnap:
    tick_size: Decimal
    tick_value: Decimal          # валюта счёта на тик на 1 лот
    volume_min: Decimal
    volume_max: Decimal
    volume_step: Decimal
    stops_level_points: int = 0  # trade_stops_level (в пунктах = tick_size)
    digits: int = 2


# ─── Результаты ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class SubOrder:
    volume: Decimal
    tp: Optional[Decimal]        # None — sub без TP


@dataclass(frozen=True)
class PanelPlan:
    direction: str               # "BUY" | "SELL"
    entry_price: Decimal         # цена расчёта (market bid/ask или заданная)
    is_pending: bool             # True — entry задан руками → отложка
    pending_kind: Optional[str]  # "limit" | "stop" | None
    sl_price: Optional[Decimal]
    sl_distance: Optional[Decimal]
    total_volume: Decimal
    subs: List[SubOrder]
    loss_per_lot: Optional[Decimal]
    risk_effective: Optional[Decimal]  # None если SL нет (риск не ограничен)
    profit_effective: Optional[Decimal] = None  # чистый профит всех TP (− комиссия)
    rr: Optional[Decimal] = None       # средневзвеш. RR (профит/риск), None без SL/TP
    rr_max: Optional[Decimal] = None   # RR по САМОМУ ДАЛЬНЕМУ TP (только если TP > 1)
    warnings: List[Warn] = field(default_factory=list)


@dataclass(frozen=True)
class PanelReject:
    reason: str                  # код (ключ перевода)
    params: Dict = field(default_factory=dict)


def _round_step(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).quantize(Decimal("1"), rounding=ROUND_DOWN) * step


def trim_num(d: Decimal) -> Decimal:
    """Число без хвостовых нулей: 3.00 → 3, 0.320 → 0.32.
    Через format(...,'f'), чтобы normalize не дал экспоненту (300 → 3E+2)."""
    return Decimal(format(d.normalize(), "f"))


def trim_money(d: Decimal) -> Decimal:
    """Квантование денег к 0.01; ровные значения без хвоста: 47.00 → 47."""
    q = d.quantize(Decimal("0.01"))
    return q.quantize(Decimal("1")) if q == q.to_integral_value() else q


def step_risk(text: str, direction: int, big: bool = False) -> "str | None":
    """Шаг поля «Риск» стрелками/колесом. Формат сохраняется:
    '2%' → '2.5%'/'1.5%' (шаг 0.5, big → 1); '30' → '31'/'29'
    (шаг 1, big → 10). Результат не опускается ниже одного шага
    (риск ≤ 0 бессмыслен). Пусто или мусор → None (не менять)."""
    t = text.strip()
    if not t:
        return None
    pct = t.endswith("%")
    num = t[:-1].strip() if pct else t
    try:
        val = Decimal(num.replace(",", "."))
    except InvalidOperation:
        return None
    step = (Decimal("1") if big else Decimal("0.5")) if pct \
        else (Decimal("10") if big else Decimal("1"))
    floor = Decimal("0.5") if pct else Decimal("1")
    new = val + step * direction
    if new < floor:
        new = floor
    out = str(trim_num(new))
    return out + "%" if pct else out


def pct_of(part: Optional[Decimal],
           whole: Optional[Decimal]) -> Optional[Decimal]:
    """part как процент от whole, шаг 0.1 (2.6 = 2.6%). Некорректные
    входы (None, whole<=0) → None. Используется UI: фактический риск
    плана в % от баланса (после округления лота вниз он МЕНЬШЕ
    заданного в поле «Риск» процента)."""
    if part is None or whole is None or whole <= 0:
        return None
    return (part / whole * Decimal("100")).quantize(Decimal("0.1"))


def profit_and_rr(*, entry_price: Decimal, subs: List[SubOrder],
                  snap: SymbolSnap, risk_effective: Optional[Decimal],
                  commission_per_lot: Optional[Decimal] = None):
    """(profit, rr, rr_max) плана. Профит — сумма по всем TP-sub'ам от их
    объёмов и дистанций (средневзвешенно), минус комиссия за весь объём
    (комиссия — фикс-расход круга; в риск она уже вложена в build_panel_plan,
    поэтому каждый исход несёт полный круг). rr_max — как если бы весь
    объём вышел по самому ДАЛЬНЕМУ от входа TP, независимо от порядка
    ввода (есть смысл только при TP > 1).
    Нет TP или нет риска (нет SL) → (None, None, None)."""
    tp_subs = [s for s in subs if s.tp is not None]
    if not tp_subs or risk_effective is None or risk_effective <= 0:
        return (None, None, None)
    per_price = snap.tick_value / snap.tick_size  # валюта на 1.0 цены на 1 лот
    total = sum((s.volume for s in subs), Decimal("0"))
    comm = (commission_per_lot * total) \
        if (commission_per_lot is not None and commission_per_lot > 0) \
        else Decimal("0")
    gross = sum((s.volume * abs(s.tp - entry_price) * per_price
                 for s in tp_subs), Decimal("0"))
    def _rr_q(x: Decimal) -> Decimal:
        """Квантование RR к 0.1; ровные значения без хвоста: 4.0 → 4."""
        q = x.quantize(Decimal("0.1"))
        return q.quantize(Decimal("1")) if q == q.to_integral_value() else q

    profit = trim_money(gross - comm)
    rr = _rr_q(profit / risk_effective)
    rr_max = None
    if len(tp_subs) > 1:
        far = max(abs(s.tp - entry_price) for s in tp_subs)
        rr_max = _rr_q((total * far * per_price - comm) / risk_effective)
    return (profit, rr, rr_max)


def infer_pending_kind(direction: str, entry: Decimal,
                       bid: Decimal, ask: Decimal) -> str:
    """BUY ниже рынка → limit, выше → stop; SELL зеркально."""
    if direction == "BUY":
        return "limit" if entry < ask else "stop"
    return "limit" if entry > bid else "stop"


def build_panel_plan(
    *,
    direction: str,
    snap: SymbolSnap,
    bid: Decimal,
    ask: Decimal,
    risk_usd: Decimal,
    entry: Optional[Decimal] = None,       # None → market
    sl: Optional[Decimal] = None,          # None → без SL (лот вручную)
    tps: Optional[List[Decimal]] = None,   # 0..5 тейков
    manual_volume: Optional[Decimal] = None,  # обязателен, если sl=None
    entry_warn_pct: Optional[Decimal] = None,  # warning, если entry дальше N% от рынка
    levels_warn_pct: Optional[Decimal] = None,  # warning, если SL/TP дальше N% от входа
    min_rr: Optional[Decimal] = None,  # warning, если RR плана ниже порога
    commission_per_lot: Optional[Decimal] = None,  # валюта счёта на 1.0 лот
                                                   # в обе стороны; None/0 = нет
) -> PanelPlan | PanelReject:
    """Построить план: объём от риска (или вручную) + разбивка по TP.

    Правила:
      • entry пуст → market: расчётная цена = ask (BUY) / bid (SELL).
      • entry задан → отложка (limit/stop автоматически по стороне рынка).
      • sl задан → объём из риска; sl пуст → нужен manual_volume, риск
        не считается (None), warning no_sl.
      • sl/tp на неверной стороне → reject.
      • Разбивка: total поровну на N TP (N=0 → один sub без TP). Sub'ы
        меньше vol_min → число sub'ов урезается; совсем не влезло → reject.
    """
    warnings: List[Warn] = []
    tps = list(tps or [])

    if direction not in ("BUY", "SELL"):
        return PanelReject("bad_direction", {"direction": direction})
    if risk_usd <= 0 and sl is not None:
        return PanelReject("bad_risk", {"risk": risk_usd})
    if len(tps) > 5:
        return PanelReject("too_many_tps", {"n": len(tps)})
    if bid <= 0 or ask <= 0:
        return PanelReject("no_price", {"bid": bid, "ask": ask})

    # entry / режим
    if entry is None:
        entry_used = ask if direction == "BUY" else bid
        is_pending, pkind = False, None
    else:
        if entry <= 0:
            return PanelReject("bad_entry", {"entry": entry})
        entry_used = entry
        is_pending = True
        pkind = infer_pending_kind(direction, entry, bid, ask)
        # Защита от опечаток (потерянная цифра и т.п.): вход слишком далеко
        # от текущей цены → warning (не блок: далёкая отложка может быть
        # намеренной; warning дополнительно включает окно подтверждения).
        if entry_warn_pct is not None and entry_warn_pct > 0:
            mid = (bid + ask) / 2
            dev_pct = abs(entry - mid) / mid * Decimal("100")
            if dev_pct > entry_warn_pct:
                warnings.append(("entry_far_from_market", {
                    "pct": dev_pct.quantize(Decimal("0.1")),
                    "limit": entry_warn_pct, "market": mid}))

    # SL: сторона
    if sl is not None:
        if (direction == "BUY" and sl >= entry_used) or \
           (direction == "SELL" and sl <= entry_used):
            return PanelReject("sl_wrong_side", {
                "direction": direction, "sl": sl, "entry": entry_used})

    # TP: сторона
    for tp in tps:
        if (direction == "BUY" and tp <= entry_used) or \
           (direction == "SELL" and tp >= entry_used):
            return PanelReject("tp_wrong_side", {
                "direction": direction, "tp": tp, "entry": entry_used})

    # Защита от опечаток в SL/TP (потерянная точка: 4049550 вместо
    # 4049.550): отклонение от ВХОДА больше порога → warning, не блок
    # (warning включает окно подтверждения). Порог свой (levels_warn_pct):
    # тейк может быть далеко намеренно, поэтому он мягче entry_warn_pct.
    if levels_warn_pct is not None and levels_warn_pct > 0:
        def _dev_pct(p: Decimal) -> Decimal:
            return (abs(p - entry_used) / entry_used * Decimal("100")
                    ).quantize(Decimal("0.1"))
        if sl is not None and _dev_pct(sl) > levels_warn_pct:
            warnings.append(("sl_far_from_entry", {
                "sl": sl, "pct": _dev_pct(sl), "limit": levels_warn_pct}))
        for tp in tps:
            if _dev_pct(tp) > levels_warn_pct:
                warnings.append(("tp_far_from_entry", {
                    "tp": tp, "pct": _dev_pct(tp),
                    "limit": levels_warn_pct}))

    # min-stop брокера (информируем, не блокируем)
    if sl is not None and snap.stops_level_points > 0:
        min_dist = snap.tick_size * snap.stops_level_points
        if abs(entry_used - sl) < min_dist:
            warnings.append(("sl_below_stops_level", {"min": min_dist}))

    # объём
    loss_per_lot: Optional[Decimal] = None
    sl_distance: Optional[Decimal] = None
    if sl is not None:
        sl_distance = abs(entry_used - sl)
        if sl_distance == 0:
            return PanelReject("sl_zero_distance", {})
        ticks = sl_distance / snap.tick_size
        loss_per_lot = ticks * snap.tick_value
        if commission_per_lot is not None and commission_per_lot > 0:
            loss_per_lot += commission_per_lot  # комиссия — часть убытка
        if loss_per_lot <= 0:
            return PanelReject("bad_symbol_data", {
                "loss_per_lot": loss_per_lot, "tick_value": snap.tick_value})
        total = _round_step(risk_usd / loss_per_lot, snap.volume_step)
    else:
        if manual_volume is None or manual_volume <= 0:
            return PanelReject("need_manual_volume", {})
        total = _round_step(manual_volume, snap.volume_step)
        warnings.append(("no_sl", {}))

    if total > snap.volume_max:
        warnings.append(("vol_cut_max", {"frm": total, "to": snap.volume_max}))
        total = snap.volume_max
    if total < snap.volume_min:
        return PanelReject("volume_too_small", {
            "vol": total, "min": snap.volume_min})

    # разбивка по TP
    n = max(len(tps), 1)
    per_sub = _round_step(total / n, snap.volume_step)
    subs: List[SubOrder] = []
    if per_sub < snap.volume_min:
        fit = int((total / snap.volume_min).quantize(
            Decimal("1"), rounding=ROUND_DOWN))
        fit = max(min(fit, n), 1)
        if fit < n:
            warnings.append(("vol_not_enough_tps", {
                "total": total, "n": n, "fit": fit}))
        n = fit
        per_sub = _round_step(total / n, snap.volume_step)
        if per_sub < snap.volume_min:
            return PanelReject("volume_too_small", {
                "vol": per_sub, "min": snap.volume_min})
    # Остаток от округления — round-robin: по одному шагу лота первым
    # sub'ам (максимально ровное деление; ближние цели чуть в приоритете,
    # но без свала всего остатка в TP1).
    remainder_steps = int(((total - per_sub * n) / snap.volume_step)
                          .quantize(Decimal("1"), rounding=ROUND_DOWN))
    for i in range(n):
        vol = per_sub + (snap.volume_step if i < remainder_steps
                         else Decimal("0"))
        tp = tps[i] if i < len(tps) else None
        subs.append(SubOrder(volume=vol, tp=tp))
    if not tps:
        warnings.append(("no_tp", {}))

    total_actual = sum((s.volume for s in subs), Decimal("0"))
    risk_eff = trim_money(loss_per_lot * total_actual) \
        if loss_per_lot is not None else None

    profit_eff, rr, rr_max = profit_and_rr(
        entry_price=entry_used, subs=subs, snap=snap,
        risk_effective=risk_eff, commission_per_lot=commission_per_lot)
    if rr is not None and min_rr is not None and min_rr > 0 and rr < min_rr:
        warnings.append(("low_rr", {"rr": rr, "min": min_rr}))

    return PanelPlan(
        direction=direction,
        entry_price=entry_used,
        is_pending=is_pending,
        pending_kind=pkind,
        sl_price=sl,
        sl_distance=sl_distance,
        total_volume=total_actual,
        subs=subs,
        loss_per_lot=loss_per_lot,
        risk_effective=risk_eff,
        profit_effective=profit_eff,
        rr=rr,
        rr_max=rr_max,
        warnings=warnings,
    )


# ─── default_sl: точное имя > маска (fnmatch) ────────────────────────────────

def resolve_default_sl(symbol: str, entries: Dict[str, str]) -> Optional[Decimal]:
    """Найти SL-дистанцию для символа в секции [default_sl].

    entries — ключи секции как есть (могут быть масками: *XAU*, EURUSD*).
    Порядок: 1) точное совпадение имени (без учёта регистра);
    2) первая подошедшая маска в порядке файла. Нет попадания или значение
    не число/не >0 → None (дальше решает ATR)."""
    from fnmatch import fnmatch
    sym = symbol.upper()
    exact = {k.upper(): v for k, v in entries.items()}
    candidates = []
    if sym in exact:
        candidates.append(exact[sym])
    for pat, val in entries.items():
        p = pat.upper()
        if p != sym and any(ch in p for ch in "*?[") and fnmatch(sym, p):
            candidates.append(val)
    for raw in candidates:
        try:
            d = Decimal(str(raw).strip())
        except Exception:
            continue
        if d > 0:
            return d
    return None


# ─── ATR: авто-дистанция SL ──────────────────────────────────────────────────

def atr_distance(
    rates: list,                # свечи: dict/obj с high, low, close (старые→новые)
    period: int,
    mult: Decimal,
    tick_size: Decimal,
) -> Optional[Decimal]:
    """SL-дистанция = ATR(period) × mult, округление вверх к tick_size.

    rates — не меньше period+1 свечей. True Range классический:
    max(high−low, |high−prev_close|, |low−prev_close|). Возвращает None,
    если данных мало или ATR вырожден (нулевой)."""
    if len(rates) < period + 1:
        return None

    def _f(r, k):
        v = r[k] if isinstance(r, dict) else getattr(r, k)
        return Decimal(str(v))

    trs = []
    for i in range(1, len(rates)):
        h, l = _f(rates[i], "high"), _f(rates[i], "low")
        pc = _f(rates[i - 1], "close")
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    atr = sum(trs[-period:]) / period
    dist = atr * mult
    if dist <= 0:
        return None
    # вверх к шагу цены: SL не ближе задуманного
    steps = (dist / tick_size).quantize(Decimal("1"), rounding=ROUND_UP)
    return steps * tick_size


# ─── Filling mode (как в mt5_executor._pick_filling_mode) ────────────────────

SYMBOL_FILLING_FOK = 1
SYMBOL_FILLING_IOC = 2
ORDER_FILLING_FOK = 0
ORDER_FILLING_IOC = 1
ORDER_FILLING_RETURN = 2


def pick_filling_mode(filling_bitmask: int, *, for_market: bool) -> int:
    """Market: FOK > IOC > RETURN. Pending: всегда RETURN."""
    if not for_market:
        return ORDER_FILLING_RETURN
    if filling_bitmask & SYMBOL_FILLING_FOK:
        return ORDER_FILLING_FOK
    if filling_bitmask & SYMBOL_FILLING_IOC:
        return ORDER_FILLING_IOC
    return ORDER_FILLING_RETURN


# ─── Риск: доллары или проценты ──────────────────────────────────────────────

def parse_risk(text: str):
    """Разбор поля «Риск»: '30' → ("usd", 30); '1%'/'1,5 %' → ("pct", 1.5).

    Пустая строка или мусор → None (решает вызывающий). Запятая = точка."""
    t = text.strip().replace(",", ".")
    if not t:
        return None
    kind = "usd"
    if t.endswith("%"):
        kind = "pct"
        t = t[:-1].strip()
    try:
        v = Decimal(t)
    except InvalidOperation:
        return None
    return (kind, v)


# ─── Шаг цены с клавиатуры (↑/↓, +/−) ────────────────────────────────────────

def step_price(text: str, direction: int,
               tick: "Decimal | None" = None) -> "str | None":
    """Изменить цену на «последнюю введённую цифру».

    '4040' ±1 → '4041'; '4040.01' → шаг 0.01; '4040,5' → шаг 0.1 (запятая
    в результате сохраняется). Шаг не мельче tick (если задан). Пустое
    поле, мусор или уход в ≤0 → None (ничего не менять)."""
    t = text.strip()
    if not t:
        return None
    comma = "," in t
    norm = t.replace(",", ".")
    try:
        val = Decimal(norm)
    except InvalidOperation:
        return None
    if "." in norm:
        places = len(norm.split(".", 1)[1])
        step = Decimal(1).scaleb(-places)
    else:
        step = Decimal(1)
    if tick is not None and tick > 0 and step < tick:
        step = tick
    new = val + (step if direction > 0 else -step)
    if new <= 0:
        return None
    s = format(new, "f")
    return s.replace(".", ",") if comma else s
