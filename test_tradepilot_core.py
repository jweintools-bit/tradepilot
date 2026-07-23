# -*- coding: utf-8 -*-
"""
test_tradepilot_core.py — юнит-тесты чистой логики TradePilot.
Запуск: python test_tradepilot_core.py   (или pytest test_tradepilot_core.py)
"""
from __future__ import annotations

import sys
from decimal import Decimal as D

from tradepilot_core import (
    PanelPlan, PanelReject, SymbolSnap, build_panel_plan,
    infer_pending_kind, pick_filling_mode,
    ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN,
)


def _c(t, c): return f"\033[{c}m{t}\033[0m"


def _ok(label, cond):
    print(f"  {_c('✅ PASS', '32') if cond else _c('❌ FAIL', '31')}  {label}")
    return 0 if cond else 1


GOLD = SymbolSnap(
    tick_size=D("0.01"), tick_value=D("1.0"),
    volume_min=D("0.01"), volume_max=D("100"), volume_step=D("0.01"),
    stops_level_points=0, digits=2,
)


def _plan(**over):
    base = dict(direction="BUY", snap=GOLD, bid=D("4695.00"),
                ask=D("4695.30"), risk_usd=D("30"))
    base.update(over)
    return build_panel_plan(**base)


def test_lot_formula():
    print("\n— формула лота (как в боте) —")
    f = 0
    # BUY market: entry=ask 4695.30, SL 4692.30 → dist 3.00 → 300 тиков
    # → loss/lot 300 USD → 30/300 = 0.10
    r = _plan(sl=D("4692.30"), tps=[D("4700")])
    f += _ok("план построен", isinstance(r, PanelPlan))
    if isinstance(r, PanelPlan):
        f += _ok(f"лот 0.10 (получ {r.total_volume})",
                 r.total_volume == D("0.10"))
        f += _ok("entry = ask (BUY market)", r.entry_price == D("4695.30"))
        f += _ok("риск эфф = $30.00", r.risk_effective == D("30.00"))
        f += _ok("не отложка", r.is_pending is False)
    # SELL market: entry=bid
    r = _plan(direction="SELL", sl=D("4698.00"), tps=[D("4690")])
    if isinstance(r, PanelPlan):
        f += _ok("SELL entry = bid", r.entry_price == D("4695.00"))
        f += _ok(f"SELL лот 0.10 (получ {r.total_volume})",
                 r.total_volume == D("0.10"))
    return f


def test_rounding_clamp():
    print("\n— округление к шагу и клампы —")
    f = 0
    # dist 3.33 → loss/lot 333 → 30/333 = 0.0900… → 0.09
    r = _plan(sl=D("4691.97"))
    if isinstance(r, PanelPlan):
        f += _ok(f"round-down к 0.01 → 0.09 (получ {r.total_volume})",
                 r.total_volume == D("0.09"))
    # риск мал: 30/(300*1)=0.1, но vol_min=0.5 → reject
    snap_bigmin = SymbolSnap(
        tick_size=D("0.01"), tick_value=D("1.0"),
        volume_min=D("0.5"), volume_max=D("100"), volume_step=D("0.01"))
    r = _plan(snap=snap_bigmin, sl=D("4692.30"))
    f += _ok("объём < vol_min → reject volume_too_small",
             isinstance(r, PanelReject) and r.reason == "volume_too_small")
    # vol_max: огромный риск → срез
    r = _plan(risk_usd=D("1000000"), sl=D("4695.20"))  # dist 0.1 → vol 100000
    if isinstance(r, PanelPlan):
        f += _ok(f"срез к vol_max=100 (получ {r.total_volume})",
                 r.total_volume == D("100"))
        f += _ok("warning о срезе", any(w[0] == "vol_cut_max" for w in r.warnings))
    return f


def test_tp_split():
    print("\n— разбивка объёма по TP —")
    f = 0
    r = _plan(sl=D("4692.30"), tps=[D("4700"), D("4705"), D("4710")])
    if isinstance(r, PanelPlan):
        f += _ok(f"3 sub (получ {len(r.subs)})", len(r.subs) == 3)
        f += _ok("сумма sub == total",
                 sum(s.volume for s in r.subs) == r.total_volume)
        f += _ok("остаток в первом sub: 0.04+0.03+0.03",
                 [s.volume for s in r.subs] ==
                 [D("0.04"), D("0.03"), D("0.03")])
        f += _ok("TP по порядку",
                 [s.tp for s in r.subs] == [D("4700"), D("4705"), D("4710")])
    # объёма не хватает на все TP: total 0.02, 5 TP → 2 sub
    r = _plan(risk_usd=D("6"), sl=D("4692.30"),
              tps=[D("4700"), D("4705"), D("4710"), D("4715"), D("4720")])
    if isinstance(r, PanelPlan):
        f += _ok(f"5 TP при 0.02 лота → 2 sub (получ {len(r.subs)})",
                 len(r.subs) == 2)
        f += _ok("warning об урезании TP",
                 any(w[0] == "vol_not_enough_tps" for w in r.warnings))
    # без TP: один sub без тейка
    r = _plan(sl=D("4692.30"))
    if isinstance(r, PanelPlan):
        f += _ok("без TP → 1 sub, tp=None",
                 len(r.subs) == 1 and r.subs[0].tp is None)
        f += _ok("warning «без тейка»",
                 any(w[0] == "no_tp" for w in r.warnings))
    return f


def test_no_sl_manual_volume():
    print("\n— без SL: ручной лот обязателен —")
    f = 0
    r = _plan()  # ни SL, ни manual_volume
    f += _ok("reject need_manual_volume",
             isinstance(r, PanelReject) and r.reason == "need_manual_volume")
    r = _plan(manual_volume=D("0.05"), tps=[D("4700")])
    if isinstance(r, PanelPlan):
        f += _ok("ручной лот принят", r.total_volume == D("0.05"))
        f += _ok("риск эфф = None (не ограничен)", r.risk_effective is None)
        f += _ok("warning «БЕЗ SL»",
                 any(w[0] == "no_sl" for w in r.warnings))
    return f


def test_side_validation():
    print("\n— валидация сторон SL/TP —")
    f = 0
    r = _plan(sl=D("4700"))  # BUY, SL выше входа
    f += _ok("BUY SL выше → sl_wrong_side",
             isinstance(r, PanelReject) and r.reason == "sl_wrong_side")
    r = _plan(direction="SELL", sl=D("4690"))
    f += _ok("SELL SL ниже → sl_wrong_side",
             isinstance(r, PanelReject) and r.reason == "sl_wrong_side")
    r = _plan(sl=D("4692"), tps=[D("4694")])  # BUY TP ниже ask
    f += _ok("BUY TP ниже входа → tp_wrong_side",
             isinstance(r, PanelReject) and r.reason == "tp_wrong_side")
    r = _plan(sl=D("4692"), tps=[D("4700")] * 6)
    f += _ok("6 TP → too_many_tps",
             isinstance(r, PanelReject) and r.reason == "too_many_tps")
    return f


def test_pending_inference():
    print("\n— отложка: limit vs stop —")
    f = 0
    bid, ask = D("4695.00"), D("4695.30")
    f += _ok("BUY ниже ask → limit",
             infer_pending_kind("BUY", D("4690"), bid, ask) == "limit")
    f += _ok("BUY выше ask → stop",
             infer_pending_kind("BUY", D("4700"), bid, ask) == "stop")
    f += _ok("SELL выше bid → limit",
             infer_pending_kind("SELL", D("4700"), bid, ask) == "limit")
    f += _ok("SELL ниже bid → stop",
             infer_pending_kind("SELL", D("4690"), bid, ask) == "stop")
    # entry задан → is_pending в плане
    r = _plan(entry=D("4690"), sl=D("4687"), tps=[D("4700")])
    if isinstance(r, PanelPlan):
        f += _ok("entry задан → отложка limit",
                 r.is_pending and r.pending_kind == "limit")
        f += _ok("расчёт лота от entry (дист 3.00 → 0.10)",
                 r.total_volume == D("0.10"))
    return f


def test_stops_level_warning():
    print("\n— брокерский stops_level: warning, не блок —")
    f = 0
    snap = SymbolSnap(
        tick_size=D("0.01"), tick_value=D("1.0"),
        volume_min=D("0.01"), volume_max=D("100"), volume_step=D("0.01"),
        stops_level_points=100)  # мин. дистанция 1.00
    r = _plan(snap=snap, sl=D("4694.80"), tps=[D("4700")])  # дист 0.50 < 1.00
    f += _ok("план построен (не reject)", isinstance(r, PanelPlan))
    if isinstance(r, PanelPlan):
        f += _ok("warning stops_level",
                 any(w[0] == "sl_below_stops_level" for w in r.warnings))
    return f


def test_filling_mode():
    print("\n— filling mode (как в боте) —")
    f = 0
    f += _ok("FOK в маске → FOK",
             pick_filling_mode(3, for_market=True) == ORDER_FILLING_FOK)
    f += _ok("только IOC → IOC",
             pick_filling_mode(2, for_market=True) == ORDER_FILLING_IOC)
    f += _ok("пусто → RETURN",
             pick_filling_mode(0, for_market=True) == ORDER_FILLING_RETURN)
    f += _ok("pending → всегда RETURN",
             pick_filling_mode(3, for_market=False) == ORDER_FILLING_RETURN)
    return f


def test_entry_far_warning():
    print("\n— warning: вход далеко от рынка (защита от опечаток) —")
    f = 0
    # рынок ~4695, вход 129.80 (потеряна цифра) → отклонение ~97% > 2%
    r = _plan(direction="SELL", entry=D("129.80"), sl=D("132.80"),
              tps=[D("100")], entry_warn_pct=D("2"))
    f += _ok("план построен (warning, не блок)", isinstance(r, PanelPlan))
    if isinstance(r, PanelPlan):
        f += _ok("warning entry_far_from_market",
                 any(w[0] == "entry_far_from_market" for w in r.warnings))
    # вход близко (в пределах 2%) → warning'а нет
    r = _plan(entry=D("4690"), sl=D("4687"), tps=[D("4700")],
              entry_warn_pct=D("2"))
    if isinstance(r, PanelPlan):
        f += _ok("близкий вход — без warning",
                 not any(w[0] == "entry_far_from_market" for w in r.warnings))
    # порог не задан → проверка выключена
    r = _plan(direction="SELL", entry=D("129.80"), sl=D("132.80"),
              tps=[D("100")])
    if isinstance(r, PanelPlan):
        f += _ok("без entry_warn_pct — проверка выключена",
                 not any(w[0] == "entry_far_from_market" for w in r.warnings))
    return f


def test_resolve_default_sl():
    print("\n— [default_sl]: точное имя > маска > ATR(None) —")
    from tradepilot_core import resolve_default_sl as R
    f = 0
    e = {"*XAU*": "3.0", "GOLD": "2.5", "EURUSD*": "0.0015", "bad": "oops"}
    f += _ok("точное имя бьёт маску (GOLD → 2.5)",
             R("GOLD", e) == D("2.5"))
    f += _ok("маска ловит XAUUSD → 3.0", R("XAUUSD", e) == D("3.0"))
    f += _ok("маска ловит суффикс XAUUSD.a → 3.0",
             R("XAUUSD.a", e) == D("3.0"))
    f += _ok("регистр не важен (xauusd) → 3.0", R("xauusd", e) == D("3.0"))
    f += _ok("EURUSD* ловит EURUSDm → 0.0015",
             R("EURUSDm", e) == D("0.0015"))
    f += _ok("нет попадания → None (дальше ATR)", R("USDJPY", e) is None)
    f += _ok("кривое значение → None, не падение", R("bad", e) is None)
    f += _ok("ini-нижний-регистр ключей (configparser): *xau* ловит XAUUSD",
             R("XAUUSD", {"*xau*": "3.0"}) == D("3.0"))
    f += _ok("маска *XAU* НЕ ловит имя GOLD (нет подстроки XAU)",
             R("GOLD", {"*XAU*": "3.0"}) is None)
    return f


def test_atr_distance():
    print("\n— ATR авто-дистанция SL —")
    from tradepilot_core import atr_distance
    f = 0
    # 15 одинаковых свечей: high-low=2.0, close==prev_close → TR=2.0 → ATR=2.0
    rates = [{"high": 102, "low": 100, "close": 101} for _ in range(15)]
    d = atr_distance(rates, 14, D("1.5"), D("0.01"))
    f += _ok(f"ATR 2.0 × 1.5 = 3.00 (получ {d})", d == D("3.00"))
    # округление вверх к tick_size: ATR=2.0 × 0.17 = 0.34 → уже кратно; 
    # возьмём mult=0.333 → 0.666 → вверх к 0.01 → 0.67
    d = atr_distance(rates, 14, D("0.333"), D("0.01"))
    f += _ok(f"округление вверх к шагу (0.67, получ {d})", d == D("0.67"))
    # гэп: high-low мал, но |high-prev_close| велик → TR ловит гэп
    rates2 = [{"high": 100.5, "low": 100.0, "close": 100.2}] * 8 + \
             [{"high": 105.0, "low": 104.5, "close": 104.8}] * 7
    d = atr_distance(rates2, 14, D("1"), D("0.01"))
    f += _ok(f"гэп учтён в TR (дист > 0.5, получ {d})", d is not None and d > D("0.5"))
    # мало данных → None
    f += _ok("мало свечей → None",
             atr_distance(rates[:10], 14, D("1.5"), D("0.01")) is None)
    # нулевая волатильность → None
    flat = [{"high": 100, "low": 100, "close": 100} for _ in range(15)]
    f += _ok("плоский рынок (ATR=0) → None",
             atr_distance(flat, 14, D("1.5"), D("0.01")) is None)
    return f


def test_commission():
    print("\n— комиссия в убытке на лот —")
    f = 0
    # dist 3.00 → 300/lot; +комиссия 7 → 307; 30/307 = 0.0977… → 0.09
    r = _plan(sl=D("4692.30"), tps=[D("4700")],
              commission_per_lot=D("7"))
    if isinstance(r, PanelPlan):
        f += _ok(f"лот с комиссией 0.09 (получ {r.total_volume})",
                 r.total_volume == D("0.09"))
        f += _ok(f"риск эфф = 307×0.09 = 27.63 (получ {r.risk_effective})",
                 r.risk_effective == D("27.63"))
    # комиссия 0/None → как раньше
    r0 = _plan(sl=D("4692.30"), tps=[D("4700")],
               commission_per_lot=D("0"))
    rn = _plan(sl=D("4692.30"), tps=[D("4700")])
    if isinstance(r0, PanelPlan) and isinstance(rn, PanelPlan):
        f += _ok("комиссия 0 == None (лот 0.10)",
                 r0.total_volume == rn.total_volume == D("0.10"))
    return f


def main() -> int:
    print("=" * 70)
    print("  TEST: tradepilot_core (TradePilot)")
    print("=" * 70)
    failed = 0
    for t in (test_lot_formula, test_rounding_clamp, test_tp_split,
              test_no_sl_manual_volume, test_side_validation,
              test_pending_inference, test_stops_level_warning,
              test_entry_far_warning, test_resolve_default_sl,
              test_atr_distance, test_commission,
              test_filling_mode):
        failed += t()
    print("\n" + "=" * 70)
    print(_c("  ВСЕ ТЕСТЫ ПРОШЛИ ✅", "32") if failed == 0
          else _c(f"  ОШИБОК: {failed} ❌", "31"))
    print("=" * 70)
    return failed


if __name__ == "__main__":
    sys.exit(main())
