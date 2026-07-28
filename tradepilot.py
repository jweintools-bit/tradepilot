# -*- coding: utf-8 -*-
"""
tradepilot.py — TradePilot Pro: мульти-колоночная торговая панель поверх MT5.

Автономна от бота. Требует: Windows, терминал MT5, pip install MetaTrader5 PySide6.
Запуск:  python tradepilot.py          (рядом должен лежать tradepilot.ini)
Сборка exe:  python build_release.py

Pro-режим: несколько НЕЗАВИСИМЫХ колонок (символ+риск+SL/TP+SELL/BUY) в одном
окне — параллельная готовность по нескольким монетам или по одной в обе
стороны. «+» в шапке добавляет колонку, «×» у символа закрывает.

ЧЕК-ЛИСТ ПРИ ДОБАВЛЕНИИ ФУНКЦИОНАЛА (соблюдать!):
  1. все новые строки — ТОЛЬКО через tr(): ключ в TR["ru"] и TR["en"];
  2. новое поле → тултип (ключ tip_*) + раздел в справке (help_text);
  3. новые warnings/rejects ядра → коды в core, тексты warn_*/rej_* в TR;
  4. прогнать test_tradepilot_core.py и test_tradepilot_i18n.py.
"""
from __future__ import annotations

import configparser
import html as _html
import sys
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QDesktopServices, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QTextBrowser,
    QTextEdit, QVBoxLayout, QWidget,
)

import tradepilot_core as core

APP_VERSION = "1.3.2"
REQUIRED_CORE = "1.3.2"  # ревизия tradepilot_core, с которой собран этот UI  # ЕДИНСТВЕННОЕ место версии; build_release.py читает отсюда
MAX_COLUMNS = 4
DONATE_CLOUDTIPS = "https://pay.cloudtips.ru/p/0020c36e"
DONATE_PAYPAL = "https://paypal.me/jowi76"
DONATE_USDT = "TSJhfVgvcMnsiWyK8BbsqCuV3dpARmBaR7"  # TRC-20
PROJECT_ISSUES = "https://github.com/jweintools-bit/tradepilot/issues"
CONTACT_TG = "https://t.me/IvanWie"
CHANNEL_TG = "https://t.me/TradePilot_Pro"
COL_WIDTH = 296
TP_VISIBLE = 1  # видимых TP-полей при старте; остальные — кнопкой «TP +»

try:
    import MetaTrader5 as mt5
except ImportError:  # позволяет открыть UI без MT5 (для вёрстки/демо)
    mt5 = None

_base = Path(sys.executable).parent if getattr(sys, "frozen", False) \
    else Path(__file__).parent
INI_PATH = _base / "tradepilot.ini"

TR = {
"ru": {
    "lbl_risk": "Риск", "lbl_entry": "Вход", "lbl_sl": "SL",
    "lbl_lot": "Лот", "lbl_tp": "TP",
    "ph_market": "рынок", "ph_none": "нет", "ph_auto": "авто", "ph_dash": "—",
    "btn_calc": "Расчёт", "btn_info": "Инфо",
    "sp": "Спред", "acc_line": "Акк.: {login}   Баланс: {bal} {cur}",
    "tip_spread_lbl": "Текущий спред (ask − bid). Цвет после «Расчёта»: "
                      "серый — норма; жёлтый — спред ≥{w}% SL-дистанции "
                      "плана, посмотреть и подумать; красный — ≥{b}%, "
                      "торговать не стоит. Пороги — в tradepilot.ini.",
    "demo_mode": "MetaTrader5 не установлен — демо-режим UI",
    "mt5_init_fail": "MT5 initialize failed: {err}",
    "sym_info_none": "symbol_info({name}) → None",
    "err_title": "Ошибка", "confirm_title": "Подтверждение сделки",
    "confirm_open": "Открыть?",
    "market": "Рынок", "pending": "Отложка {kind}",
    "res_lot": "Лот: {vol} ({n} поз.)",
    "res_sub": "  #{i}: {vol} → TP {tp}",
    "res_sl": "SL {sl}  дист {dist}  риск ≈ ${risk}",
    "res_sl_line": "SL: {sl}", "res_no_sl": "НЕТ — БЕЗ СТОПА!",
    "res_risk": "Риск ≈ ${risk}",
    "demo_send": "MT5 не подключён",
    "tip_symbol": "Поиск по всем символам брокера (печатай для фильтра). "
                  "Market Watch не обязателен.",
    "tip_risk": "Риск на сделку (рекомендация 0.3–2% депозита): число = валюта "
                "счёта ($30), число с % = "
                "процент от баланса (1% — баланс берётся живой при каждом "
                "Расчёте). Лот = риск / убыток на лот при данной "
                "SL-дистанции. ↑/↓, +/− или колесо мыши: шаг 0.5% "
                "(Shift — 1%), в валюте 1 (Shift — 10).",
    "tip_entry": "↑/↓ или колесо на пустом поле подставит текущую цену "
                 "(bid), дальше шаги правят последнюю цифру. "
                 "Пусто = вход по рынку по текущей цене. Цена = отложка "
                 "(limit/stop автоматически). Вход дальше entry_warn_pct% "
                 "от рынка — предупреждение (защита от опечаток).",
    "tip_sl": "Пусто: дистанция из ini ([default_sl]) → иначе авто по ATR "
              "(волатильность символа) → иначе сделка без стопа через "
              "подтверждение. Автоподстановка обновляется при каждом "
              "Расчёте, пока не отредактируешь вручную.",
    "tip_lot": "Пусто = авто от риска. Заполнен = приоритет: объём твой, "
               "риск пересчитывается от лота и SL.",
    "tip_tp": "До 5 целей. Объём делится поровну, остаток — по шагу "
              "лота первым TP; "
              "порядок полей = ваш приоритет (по близости не "
              "сортируется). Не хватает объёма на все — лишние "
              "отбрасываются (с предупреждением).",
    "chk_spread_adj": "Поправка на спред",
    "tip_spread_adj": "Синхронизация срабатываний с графиком (bid) при "
                      "широком спреде: всё, что MT5 триггерит по ask, "
                      "сдвигается вверх на текущий спред. SELL: введённые "
                      "вручную SL и TP. BUY-отложка (limit/stop): цена "
                      "входа. Не корректируются: авто-SL, рыночный вход, "
                      "SL/TP BUY и отложки SELL (они и так по bid).",
    "res_spread_adj": "поправка на спред ({dir}): {what} +{adj}",
    "spadj_entry": "вход",
    "res_commission": "комиссия {c}/лот — учтена в лоте и риске",
    "res_risk_pct": "риск {pf}% от депо",
    "pv_lot": "Лот {lots}", "pv_risk": " → риск ${risk}",
    "pv_risk_pct": " ({pf}% от депо)",
    "pv_comm": ", вкл. комиссию {c}/лот",
    "pv_sl": "SL {sl} (−{dist}{src})",
    "pv_src_auto": ", авто", "pv_src_atr": ", ATR",
    "pv_tp": "TP {tps}",
    "pv_rr": "RR 1:{rr} → профит ≈ ${profit}",
    "pv_rr_max": "RR 1:{rr} (макс. 1:{m}) → профит ≈ ${profit}",
    "ph_lot_auto": "авто {v}",
    "warn_low_rr": "RR 1:{rr} ниже минимума 1:{min} — профит мал против риска",
    "warn_spread_vs_tp": "спред = {pct}% дистанции до ближайшего TP — "
                         "вход дорогой, профит съедается",
    "warn_high_risk":
        "риск ${risk} = {pct}% от баланса — выше порога {limit}% "
        "(рекомендация 0.3–2%)",
    "rej_risk_pct_no_balance":
        "риск в % требует баланса счёта — MT5 не подключён или "
        "account_info недоступен",
    "tip_calc": "Пересчитать план по текущим ценам. Ничего не отправляет.",
    "tip_sell": "Продать по bid. Подтверждение — только если нет SL/TP или есть предупреждения.",
    "tip_buy": "Купить по ask. Подтверждение — только если нет SL/TP или есть предупреждения.",
    "tip_lang": "Язык интерфейса (сохраняется в ini).",
    "tip_info": "О TradePilot",
    "warn_sl_below_stops_level":
        "SL ближе брокерского минимума ({min}) — ордер может быть отклонён",
    "warn_no_sl": "СДЕЛКА БЕЗ SL — риск не ограничен",
    "warn_vol_cut_max": "объём срезан {frm} → {to} (vol_max)",
    "warn_vol_not_enough_tps":
        "объёма {total} не хватает на {n} TP — использую первые {fit}",
    "warn_no_tp": "TP не заданы — позиция будет открыта без тейка",
    "warn_manual_lot": "лот задан вручную — риск от лота, не от поля «Риск $»",
    "warn_sl_far_from_entry":
        "SL {sl} отклонён от входа на {pct}% (порог {limit}%) — опечатка?",
    "warn_tp_far_from_entry":
        "TP {tp} отклонён от входа на {pct}% (порог {limit}%) — опечатка?",
    "warn_entry_far_from_market":
        "вход отклонён от рынка на {pct}% (порог {limit}%, рынок ≈ {market}) "
        "— опечатка?",
    "rej_no_symbol": "символ не выбран/не загружен",
    "rej_no_price": "нет цены (bid={bid} ask={ask}) — подожди тик",
    "rej_bad_input": "не число: {text}",
    "rej_bad_direction": "направление {direction}",
    "rej_bad_risk": "риск {risk} — должен быть > 0",
    "rej_too_many_tps": "{n} TP — максимум 5",
    "rej_bad_entry": "вход {entry}",
    "rej_sl_wrong_side": "SL {sl} не на той стороне от входа {entry}",
    "rej_tp_wrong_side": "TP {tp} не на той стороне от входа {entry}",
    "rej_sl_zero_distance": "SL совпал с входом",
    "rej_bad_symbol_data": "битые данные символа (tick_value={tick_value})",
    "rej_need_manual_volume": "SL не задан — объём укажи вручную (поле Лот)",
    "rej_volume_too_small":
        "объём {vol} < минимума {min} — риск слишком мал для этой SL-дистанции",
    "send_head": "{direction} {name}:",
    "send_opened": "✅ Открыто: {dir_word} {vol} {name}",
    "send_placed": "⏳ Выставлено: {kind} {price} ({vol})",
    "send_max_loss": "Макс. убыток: ${v}",
    "send_max_profit": "Макс. профит: ${v}",
    "send_ok": "✔ лот {vol}  TP {tp}",
    "send_fail": "✖ лот {vol}  TP {tp} — {why}",
    "btn_add_tp": "TP +",
    "tip_add_tp": "Добавить поле TP (до 5). Цена предыдущего TP "
                  "копируется — поправь только последние цифры.",
    "tip_del_tp": "Убрать этот TP (нижние поднимутся на его место).",
    "sl_src_atr": "SL авто: ATR({period}, {tf})×{mult} = {dist}",
    "sl_src_ini": "SL авто: дистанция {dist} из ini [default_sl]",
    "hint_10027": "→ включи кнопку «Алго-трейдинг» в MT5",
    "hint_10026": "→ авто-торговля запрещена сервером/брокером",
    "hint_10019": "→ не хватает средств (маржа)",
    "hint_10016": "→ неверные стопы (SL/TP слишком близко?)",
    "hint_10030": "→ неподдерживаемый filling mode",
    "hint_10018": "→ рынок закрыт",
    "ph_sl_auto_dist": "авто ±{dist}",
    "res_sl_both": "SL авто: BUY {buy} / SELL {sell}",
    "btn_add_col": "Добавить актив +",
    "tip_add_col": "Добавить колонку (ещё один символ параллельно).",
    "tip_close_col": "Закрыть эту колонку.",
    "btn_copy": "Копировать", "btn_copied": "Скопировано ✔",
    "help_title": "TradePilot",
    "help_text": """<h3>TradePilot Pro v{ver}</h3>
<p>Торговая панель поверх MetaTrader 5: задаёте риск в валюте счёта
или в % от баланса — лот, стоп и разбивка по тейкам считаются сами.
Вход в один клик, до 4 символов параллельно, авто-SL по волатильности.</p>
<p><b>Как пользоваться:</b> наведите курсор на любое поле или кнопку —
всплывёт подсказка. Подробное описание — в README.md рядом с программой.</p>
<p><b>⚠</b> Одновременные BUY и SELL по одному символу работают только на
hedging-счетах (уточните тип счёта у брокера).</p>
<p>Разработчик: <b>Иван В.</b><br>
Нашли баг или есть идея — напишите:
<a href="{issues}" style="color:#5b8cff">GitHub Issues</a>
&nbsp;·&nbsp;
<a href="{tg}" style="color:#5b8cff">Telegram @IvanWie</a><br>
Новости и обновления:
<a href="{channel}" style="color:#5b8cff">Telegram-канал @TradePilot_Pro</a></p>
<p><span style="color:#e05252;font-size:13pt">❤</span> Панель экономит вам время? Можно угостить разработчика кофе:</p>
<p style="margin-left:12px">
<span style="font-size:13pt">☕</span>&nbsp; <a href="{cloudtips}" style="color:#5b8cff">CloudTips (карта РФ)</a><br>
<span style="font-size:13pt">💳</span>&nbsp; <a href="{paypal}" style="text-decoration:none"><b><span style="color:#00457c;font-size:12pt">Pay</span><span style="color:#0099de;font-size:12pt">Pal</span></b></a><br>
<span style="font-size:13pt">₮</span>&nbsp; USDT TRC-20:&nbsp; <span style="color:#e8eaf0">{usdt}</span>
&nbsp;<a href="copy:usdt" style="color:#5b8cff">[{copylbl}]</a></p>
<p style="color:#8b8e98">Все сделки совершаются на ваш счёт и под вашу
ответственность. Проверяйте параметры перед отправкой.</p>""",
},
"en": {
    "lbl_risk": "Risk", "lbl_entry": "Entry", "lbl_sl": "SL",
    "lbl_lot": "Lot", "lbl_tp": "TP",
    "ph_market": "market", "ph_none": "none", "ph_auto": "auto", "ph_dash": "—",
    "btn_calc": "Calculate", "btn_info": "Info",
    "sp": "Spread", "acc_line": "Acc.: {login}   Balance: {bal} {cur}",
    "tip_spread_lbl": "Current spread (ask − bid). Color after Calculate: "
                      "grey — normal; yellow — spread ≥{w}% of the plan's "
                      "SL distance, take a closer look; red — ≥{b}%, "
                      "better not to trade. Thresholds in tradepilot.ini.",
    "demo_mode": "MetaTrader5 not installed — UI demo mode",
    "mt5_init_fail": "MT5 initialize failed: {err}",
    "sym_info_none": "symbol_info({name}) → None",
    "err_title": "Error", "confirm_title": "Confirm trade",
    "confirm_open": "Open?",
    "market": "Market", "pending": "Pending {kind}",
    "res_lot": "Lot: {vol} ({n} pos.)",
    "res_sub": "  #{i}: {vol} → TP {tp}",
    "res_sl": "SL {sl}  dist {dist}  risk ≈ ${risk}",
    "res_sl_line": "SL: {sl}", "res_no_sl": "NONE — NO STOP!",
    "res_risk": "Risk ≈ ${risk}",
    "demo_send": "MT5 not connected",
    "tip_symbol": "Search across ALL broker symbols (type to filter). "
                  "Market Watch not required.",
    "tip_risk": "Risk per trade (recommended 0.3–2% of deposit): a number "
                "= account currency ($30), a "
                "number with % = percent of balance (1% — live balance is "
                "fetched on every Calculate). Lot = risk / loss per lot at "
                "the given SL distance. ↑/↓, +/− or mouse wheel: step 0.5% "
                "(Shift — 1%), in currency 1 (Shift — 10).",
    "tip_entry": "↑/↓ or mouse wheel on an empty field inserts the current "
                 "price (bid); further steps edit the last digit. "
                 "Empty = market entry at current price. A price = pending "
                 "order (limit/stop automatic). Entry further than "
                 "entry_warn_pct% from market — warning (typo guard).",
    "tip_sl": "Empty: distance from ini ([default_sl]) → else auto via ATR "
              "(symbol volatility) → else a no-stop trade via confirmation. "
              "Auto-filled SL refreshes on every Calculate until you edit "
              "it manually.",
    "tip_lot": "Empty = auto from risk. Filled = takes priority: your "
               "volume, risk recomputed from lot and SL.",
    "tip_tp": "Up to 5 targets. Volume split evenly, remainder spread "
              "one lot-step to the first TPs; field order = your priority (no sorting by "
              "proximity). Not enough volume for all — extra ones "
              "are dropped (with a warning).",
    "chk_spread_adj": "Spread adjust",
    "tip_spread_adj": "Sync triggers with the chart (bid) under a wide "
                      "spread: everything MT5 triggers at ask is shifted "
                      "up by the current spread. SELL: manually entered "
                      "SL and TP. BUY pending (limit/stop): entry price. "
                      "Not adjusted: auto-SL, market entry, BUY SL/TP and "
                      "SELL pendings (they trigger at bid anyway).",
    "res_spread_adj": "spread adjust ({dir}): {what} +{adj}",
    "spadj_entry": "entry",
    "res_commission": "commission {c}/lot — included in lot and risk",
    "res_risk_pct": "risk {pf}% of balance",
    "pv_lot": "Lot {lots}", "pv_risk": " → risk ${risk}",
    "pv_risk_pct": " ({pf}% of balance)",
    "pv_comm": ", incl. commission {c}/lot",
    "pv_sl": "SL {sl} (−{dist}{src})",
    "pv_src_auto": ", auto", "pv_src_atr": ", ATR",
    "pv_tp": "TP {tps}",
    "pv_rr": "RR 1:{rr} → profit ≈ ${profit}",
    "pv_rr_max": "RR 1:{rr} (max 1:{m}) → profit ≈ ${profit}",
    "ph_lot_auto": "auto {v}",
    "warn_low_rr": "RR 1:{rr} below minimum 1:{min} — profit small vs risk",
    "warn_spread_vs_tp": "spread = {pct}% of the distance to the nearest TP "
                         "— expensive entry, profit gets eaten",
    "warn_high_risk":
        "risk ${risk} = {pct}% of balance — above the {limit}% threshold "
        "(recommended 0.3–2%)",
    "rej_risk_pct_no_balance":
        "% risk needs the account balance — MT5 not connected or "
        "account_info unavailable",
    "tip_calc": "Recalculate the plan at current prices. Sends nothing.",
    "tip_sell": "Sell at bid. Confirmation only when SL/TP missing or warnings present.",
    "tip_buy": "Buy at ask. Confirmation only when SL/TP missing or warnings present.",
    "tip_lang": "Interface language (saved to ini).",
    "tip_info": "About TradePilot",
    "warn_sl_below_stops_level":
        "SL closer than broker minimum ({min}) — order may be rejected",
    "warn_no_sl": "TRADE WITHOUT SL — risk is unlimited",
    "warn_vol_cut_max": "volume cut {frm} → {to} (vol_max)",
    "warn_vol_not_enough_tps":
        "volume {total} not enough for {n} TPs — using first {fit}",
    "warn_no_tp": "no TPs — the position will be opened without a take profit",
    "warn_manual_lot": "lot set manually — risk from lot, not from Risk $",
    "warn_sl_far_from_entry":
        "SL {sl} deviates {pct}% from entry (threshold {limit}%) — a typo?",
    "warn_tp_far_from_entry":
        "TP {tp} deviates {pct}% from entry (threshold {limit}%) — a typo?",
    "warn_entry_far_from_market":
        "entry deviates {pct}% from market (threshold {limit}%, market ≈ "
        "{market}) — a typo?",
    "rej_no_symbol": "symbol not selected/loaded",
    "rej_no_price": "no price (bid={bid} ask={ask}) — wait for a tick",
    "rej_bad_input": "not a number: {text}",
    "rej_bad_direction": "direction {direction}",
    "rej_bad_risk": "risk {risk} — must be > 0",
    "rej_too_many_tps": "{n} TPs — maximum 5",
    "rej_bad_entry": "entry {entry}",
    "rej_sl_wrong_side": "SL {sl} on wrong side of entry {entry}",
    "rej_tp_wrong_side": "TP {tp} on wrong side of entry {entry}",
    "rej_sl_zero_distance": "SL equals entry",
    "rej_bad_symbol_data": "broken symbol data (tick_value={tick_value})",
    "rej_need_manual_volume": "no SL — set the volume manually (Lot field)",
    "rej_volume_too_small":
        "volume {vol} < minimum {min} — risk too small for this SL distance",
    "send_head": "{direction} {name}:",
    "send_opened": "✅ Opened: {dir_word} {vol} {name}",
    "send_placed": "⏳ Placed: {kind} {price} ({vol})",
    "send_max_loss": "Max loss: ${v}",
    "send_max_profit": "Max profit: ${v}",
    "send_ok": "✔ lot {vol}  TP {tp}",
    "send_fail": "✖ lot {vol}  TP {tp} — {why}",
    "btn_add_tp": "TP +",
    "tip_add_tp": "Add a TP field (up to 5). The previous TP price is "
                  "copied — just fix the last digits.",
    "tip_del_tp": "Remove this TP (the ones below shift up).",
    "sl_src_atr": "SL auto: ATR({period}, {tf})×{mult} = {dist}",
    "sl_src_ini": "SL auto: distance {dist} from ini [default_sl]",
    "hint_10027": "→ enable the \"Algo Trading\" button in MT5",
    "hint_10026": "→ auto-trading disabled by server/broker",
    "hint_10019": "→ not enough money (margin)",
    "hint_10016": "→ invalid stops (SL/TP too close?)",
    "hint_10030": "→ unsupported filling mode",
    "hint_10018": "→ market closed",
    "ph_sl_auto_dist": "auto ±{dist}",
    "res_sl_both": "SL auto: BUY {buy} / SELL {sell}",
    "btn_add_col": "Add symbol +",
    "tip_add_col": "Add a column (one more symbol in parallel).",
    "tip_close_col": "Close this column.",
    "btn_copy": "Copy", "btn_copied": "Copied ✔",
    "help_title": "TradePilot",
    "help_text": """<h3>TradePilot Pro v{ver}</h3>
<p>A trading panel on top of MetaTrader 5: set your risk in account
currency or as % of balance — the lot, stop and take-profit split are
computed for you. One-click entry, up to 4 symbols in parallel,
volatility-based auto-SL.</p>
<p><b>How to use:</b> hover over any field or button — a tooltip pops up.
Full documentation is in README.md next to the program.</p>
<p><b>⚠</b> Simultaneous BUY and SELL on the same symbol works only on
hedging accounts (check your account type with the broker).</p>
<p>Developer: <b>Ivan V.</b><br>
Found a bug or have an idea — write:
<a href="{issues}" style="color:#5b8cff">GitHub Issues</a>
&nbsp;·&nbsp;
<a href="{tg}" style="color:#5b8cff">Telegram @IvanWie</a><br>
News and updates:
<a href="{channel}" style="color:#5b8cff">Telegram channel @TradePilot_Pro</a></p>
<p><span style="color:#e05252;font-size:13pt">❤</span> Does the panel save you time? You can buy the developer a coffee:</p>
<p style="margin-left:12px">
<span style="font-size:13pt">☕</span>&nbsp; <a href="{cloudtips}" style="color:#5b8cff">CloudTips (RU card)</a><br>
<span style="font-size:13pt">💳</span>&nbsp; <a href="{paypal}" style="text-decoration:none"><b><span style="color:#00457c;font-size:12pt">Pay</span><span style="color:#0099de;font-size:12pt">Pal</span></b></a><br>
<span style="font-size:13pt">₮</span>&nbsp; USDT TRC-20:&nbsp; <span style="color:#e8eaf0">{usdt}</span>
&nbsp;<a href="copy:usdt" style="color:#5b8cff">[{copylbl}]</a></p>
<p style="color:#8b8e98">All trades are made on your account and at your
own responsibility. Verify the parameters before sending.</p>""",
},
}

DARK_QSS = """
QWidget { background:#1e222d; color:#d1d4dc; font-size:12px; }
QToolTip { background:#2a2e39; color:#e8eaf0; border:1px solid #2962ff;
    padding:6px 8px; font-size:12px; }
QLineEdit, QComboBox, QTextEdit {
    background:#2a2e39; border:1px solid #363a45; border-radius:4px;
    padding:4px 6px; color:#d1d4dc; }
QLineEdit:focus, QComboBox:focus { border-color:#2962ff; }
QLineEdit[tpdropped="true"] { border-color:#ef5350; color:#ef5350; }
QPushButton { background:#2a2e39; border:1px solid #363a45;
    border-radius:4px; padding:6px 10px; }
QPushButton:hover { border-color:#2962ff; }
QPushButton#sell { background:#ef5350; color:white; font-weight:bold;
    font-size:14px; padding:10px; border:2px solid transparent; }
QPushButton#buy  { background:#2962ff; color:white; font-weight:bold;
    font-size:14px; padding:10px; border:2px solid transparent; }
QPushButton#sell[calcvalid="true"], QPushButton#buy[calcvalid="true"] {
    border:2px solid #ffd54f; }
QPushButton#calc { border-color:#2962ff; color:#5b8cff; font-weight:bold; }
QPushButton#info, QPushButton#addcol { padding:2px 8px; font-weight:bold; }
QPushButton#addtp { padding:1px 8px; color:#8b8e98; font-size:11px; }
QPushButton#addtp:hover { color:#d1d4dc; }
QPushButton#closecol { padding:2px 6px; color:#8b8e98; }
QPushButton#closecol:hover { color:#ef5350; border-color:#ef5350; }
QPushButton:disabled { color:#5d606b; }
QLabel#hdr { font-weight:bold; font-size:13px; }
QLabel#spread { color:#8b8e98; font-size:11px; }
QLabel#warn { color:#ffb74d; font-size:11px; }
QTextEdit { font-family:Consolas,monospace; font-size:11px; }
QFrame#vline { background:#363a45; max-width:1px; border:none; }
"""


def _play_sound(kind: str) -> None:
    """Системный звук Windows: 'ok' — успех, 'warn' — предупреждение/ошибка.
    Асинхронно (UI не блокируется); вне Windows и при любой ошибке — тихий
    no-op. Использует системную звуковую схему пользователя."""
    if sys.platform != "win32":
        return
    try:
        import winsound
        alias = "SystemAsterisk" if kind == "ok" else "SystemExclamation"
        winsound.PlaySound(alias, winsound.SND_ALIAS | winsound.SND_ASYNC)
    except Exception:
        pass


class PriceEdit(QLineEdit):
    """Поле цены: ↑/↓ или +/− меняют последнюю введённую цифру
    ('4040'→±1, '4040.01'→±0.01; не мельче тика символа). На ПУСТОМ поле
    первая стрелка подставляет текущую цену (bid — линия графика), дальше
    правишь её шагами. Колесо мыши над полем = те же шаги. Очистка поля
    возвращает смысл пустоты («рынок»/«авто»)."""

    def __init__(self, tick_provider=None, start_provider=None) -> None:
        super().__init__()
        self._tick_provider = tick_provider
        self._start_provider = start_provider

    def _step(self, d: int) -> None:
        if not self.text().strip():
            start = self._start_provider() if self._start_provider else None
            if start is not None:
                s = str(core.trim_num(start))
                self.setText(s)
                self.setCursorPosition(len(s))
            return
        tick = self._tick_provider() if self._tick_provider else None
        new = core.step_price(self.text(), d, tick)
        if new is not None:
            self.setText(new)
            self.setCursorPosition(len(new))

    def keyPressEvent(self, ev) -> None:
        k = ev.key()
        if k in (Qt.Key_Up, Qt.Key_Plus, Qt.Key_Down, Qt.Key_Minus):
            self._step(1 if k in (Qt.Key_Up, Qt.Key_Plus) else -1)
            ev.accept()
            return
        super().keyPressEvent(ev)

    def wheelEvent(self, ev) -> None:
        self._step(1 if ev.angleDelta().y() > 0 else -1)
        ev.accept()


class RiskEdit(QLineEdit):
    """Поле риска: ↑/↓, +/− или колесо. Шаг в %-режиме 0.5 (Shift — 1),
    в валюте 1 (Shift — 10); ниже одного шага не опускается."""

    def _step(self, d: int, big: bool) -> None:
        new = core.step_risk(self.text(), d, big)
        if new is not None:
            self.setText(new)
            self.setCursorPosition(len(new))

    def keyPressEvent(self, ev) -> None:
        k = ev.key()
        if k in (Qt.Key_Up, Qt.Key_Plus, Qt.Key_Down, Qt.Key_Minus):
            self._step(1 if k in (Qt.Key_Up, Qt.Key_Plus) else -1,
                       bool(ev.modifiers() & Qt.ShiftModifier))
            ev.accept()
            return
        super().keyPressEvent(ev)

    def wheelEvent(self, ev) -> None:
        self._step(1 if ev.angleDelta().y() > 0 else -1,
                   bool(ev.modifiers() & Qt.ShiftModifier))
        ev.accept()


def _dec(text: str) -> Optional[Decimal]:
    t = text.strip().replace(",", ".")
    if not t:
        return None
    try:
        return Decimal(t)
    except InvalidOperation:
        raise ValueError(t)


class TradeColumn(QWidget):
    """Одна независимая торговая колонка: символ, риск, SL/TP, SELL/BUY."""

    def __init__(self, app: "Panel", symbol: str = "") -> None:
        super().__init__()
        self.app = app
        self.snap: Optional[core.SymbolSnap] = None
        self._filling_bm = 0
        self._default_sl_dist: Optional[Decimal] = None
        self._commission: Optional[Decimal] = None
        self._sl_src = None
        self._sl_autofill_value: Optional[Decimal] = None
        self._last_send_ts = 0.0
        self._bid: Optional[Decimal] = None
        self._ask: Optional[Decimal] = None
        self._build(symbol)

    # ── UI колонки ────────────────────────────────────────────────────────
    def _build(self, symbol: str) -> None:
        self.setFixedWidth(COL_WIDTH)
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 0, 4, 0)
        root.setSpacing(6)

        top = QHBoxLayout()
        self.symbol_box = QComboBox()
        self.symbol_box.setEditable(True)
        self.symbol_box.setInsertPolicy(QComboBox.NoInsert)
        self.close_btn = QPushButton("×")
        self.close_btn.setObjectName("closecol")
        self.close_btn.setFixedWidth(24)
        self.close_btn.clicked.connect(lambda: self.app.remove_column(self))
        top.addWidget(self.symbol_box, 1)
        top.addWidget(self.close_btn)
        root.addLayout(top)

        # верхняя строка: аккаунт (заполняется только в первой колонке,
        # в остальных пустая — для выравнивания колонок по высоте)
        self.acc_lbl = QLabel("")
        self.acc_lbl.setObjectName("spread")
        root.addWidget(self.acc_lbl)

        grid = QGridLayout()
        grid.setVerticalSpacing(5)
        self.lbl_risk = QLabel(); grid.addWidget(self.lbl_risk, 0, 0)
        self.risk_edit = RiskEdit(
            self.app.cfg.get("ui", "risk_usd", fallback="30"))
        grid.addWidget(self.risk_edit, 0, 1)
        self.lbl_entry = QLabel(); grid.addWidget(self.lbl_entry, 0, 2)
        self.entry_edit = PriceEdit(self._tick_size, self._bid_start)
        grid.addWidget(self.entry_edit, 0, 3)
        self.lbl_sl = QLabel(); grid.addWidget(self.lbl_sl, 1, 0)
        self.sl_edit = PriceEdit(self._tick_size, self._bid_start)
        grid.addWidget(self.sl_edit, 1, 1)
        self.lbl_lot = QLabel(); grid.addWidget(self.lbl_lot, 1, 2)
        self.vol_edit = QLineEdit(); grid.addWidget(self.vol_edit, 1, 3)
        root.addLayout(grid)

        tp_grid = QGridLayout()
        tp_grid.setVerticalSpacing(4)
        self.tp_edits: List[QLineEdit] = []
        self.tp_labels: List[QLabel] = []
        self.tp_del_btns: List[Optional[QPushButton]] = []
        for i in range(5):
            lbl = QLabel()
            tp_grid.addWidget(lbl, i, 0)
            self.tp_labels.append(lbl)
            e = PriceEdit(self._tick_size, self._bid_start)
            tp_grid.addWidget(e, i, 1)
            self.tp_edits.append(e)
            if i == 0:
                self.tp_del_btns.append(None)  # TP1 не убирается
            else:
                x = QPushButton("×")
                x.setObjectName("closecol")
                x.setFixedWidth(22)
                x.clicked.connect(lambda _=False, idx=i: self._remove_tp(idx))
                tp_grid.addWidget(x, i, 2)
                self.tp_del_btns.append(x)
                x.hide()
            if i >= TP_VISIBLE:  # TP2-TP5 скрыты, открываются кнопкой «TP +»
                lbl.hide()
                e.hide()
        self._tp_shown = TP_VISIBLE
        self.add_tp_btn = QPushButton()
        self.add_tp_btn.setObjectName("addtp")
        self.add_tp_btn.clicked.connect(self._show_next_tp)
        tp_grid.addWidget(self.add_tp_btn, 5, 1)
        root.addLayout(tp_grid)

        self.spread_adj_chk = QCheckBox()
        # состояние помнится в ini (пишет программа, как lang):
        # сперва ставим из конфига, ПОТОМ подключаем сохранение
        self.spread_adj_chk.setChecked(
            self.app.cfg.get("ui", "spread_adjust",
                             fallback="false").lower() == "true")
        self.spread_adj_chk.toggled.connect(
            lambda v: self.app._save_ini(
                "ui", "spread_adjust", "true" if v else "false"))
        root.addWidget(self.spread_adj_chk)

        self.calc_btn = QPushButton()
        self.calc_btn.setObjectName("calc")
        self.calc_btn.clicked.connect(self.on_calc)
        root.addWidget(self.calc_btn)

        self.result = QTextEdit()
        self.result.setReadOnly(True)
        self.result.setFixedHeight(110)
        root.addWidget(self.result)

        btns = QHBoxLayout()
        self.sell_btn = QPushButton("SELL\n—")
        self.sell_btn.setObjectName("sell")
        self.sell_btn.clicked.connect(lambda: self.on_trade("SELL"))
        self.buy_btn = QPushButton("BUY\n—")
        self.buy_btn.setObjectName("buy")
        self.buy_btn.clicked.connect(lambda: self.on_trade("BUY"))
        btns.addWidget(self.sell_btn)
        btns.addWidget(self.buy_btn)
        root.addLayout(btns)
        self.spread_lbl = QLabel("")
        self.spread_lbl.setObjectName("spread")
        root.addWidget(self.spread_lbl)
        root.addStretch(1)

        # список символов из общего кэша приложения
        self.symbol_box.blockSignals(True)
        self.symbol_box.addItems(self.app.symbol_items)
        self.symbol_box.blockSignals(False)
        self.symbol_box.currentTextChanged.connect(self.on_symbol_changed)
        if symbol and symbol in self.app.symbol_items:
            self.symbol_box.setCurrentText(symbol)
        elif self.app.symbol_items:
            self.symbol_box.setCurrentText(self.app.symbol_items[0])
        self.on_symbol_changed(self.symbol_box.currentText())

    def _show_next_tp(self) -> None:
        if self._tp_shown < 5:
            i = self._tp_shown
            self.tp_labels[i].show()
            e = self.tp_edits[i]
            e.show()
            if self.tp_del_btns[i] is not None:
                self.tp_del_btns[i].show()
            # цена предыдущего TP копируется в новое поле — правишь только
            # последние цифры вместо набора числа целиком
            prev = self.tp_edits[i - 1].text().strip() if i else ""
            if prev and not e.text().strip():
                e.setText(prev)
            e.setFocus()
            e.setCursorPosition(len(e.text()))
            self._tp_shown += 1
        if self._tp_shown >= 5:
            self.add_tp_btn.hide()

    def _remove_tp(self, i: int) -> None:
        """Убрать TP-поле i: значения нижних сдвигаются вверх,
        последнее видимое поле очищается и прячется."""
        if i >= self._tp_shown:
            return
        for j in range(i, self._tp_shown - 1):
            self.tp_edits[j].setText(self.tp_edits[j + 1].text())
        last = self._tp_shown - 1
        self.tp_edits[last].clear()
        self.tp_edits[last].hide()
        self.tp_labels[last].hide()
        if self.tp_del_btns[last] is not None:
            self.tp_del_btns[last].hide()
        self._tp_shown -= 1
        self.add_tp_btn.show()

    def retranslate(self) -> None:
        t = self.app.tr
        self.lbl_risk.setText(t("lbl_risk"))
        self.lbl_entry.setText(t("lbl_entry"))
        self.lbl_sl.setText(t("lbl_sl"))
        self.lbl_lot.setText(t("lbl_lot"))
        for i, lbl in enumerate(self.tp_labels, 1):
            lbl.setText(f"{t('lbl_tp')}{i}")
        self.entry_edit.setPlaceholderText(t("ph_market"))
        self._refresh_sl_placeholder()
        self.vol_edit.setPlaceholderText(t("ph_auto"))
        for e in self.tp_edits:
            e.setPlaceholderText(t("ph_dash"))
        self.add_tp_btn.setText(t("btn_add_tp"))
        self.add_tp_btn.setToolTip(t("tip_add_tp"))
        for x in self.tp_del_btns:
            if x is not None:
                x.setToolTip(t("tip_del_tp"))
        self.spread_adj_chk.setText(t("chk_spread_adj"))
        self.spread_adj_chk.setToolTip(t("tip_spread_adj"))
        self.spread_lbl.setToolTip(t(
            "tip_spread_lbl",
            w=self.app.spread_warn_pct() or "—",
            b=self.app.spread_bad_pct() or "—"))
        self.calc_btn.setText(t("btn_calc"))
        self.symbol_box.setToolTip(t("tip_symbol"))
        self.risk_edit.setToolTip(t("tip_risk"))
        self.entry_edit.setToolTip(t("tip_entry"))
        self.sl_edit.setToolTip(t("tip_sl"))
        self.vol_edit.setToolTip(t("tip_lot"))
        for e in self.tp_edits:
            e.setToolTip(t("tip_tp"))
        self.calc_btn.setToolTip(t("tip_calc"))
        self.sell_btn.setToolTip(t("tip_sell"))
        self.buy_btn.setToolTip(t("tip_buy"))
        self.close_btn.setToolTip(t("tip_close_col"))

    def _tick_size(self) -> Optional[Decimal]:
        return self.snap.tick_size if self.snap else None

    def _bid_start(self) -> Optional[Decimal]:
        """Стартовая цена для пустого поля по первой стрелке: bid — линия
        графика (направление в этот момент ещё неизвестно)."""
        return getattr(self, "_bid", None)

    # ── символ ────────────────────────────────────────────────────────────
    def on_symbol_changed(self, name: str) -> None:
        self.snap = None
        self._spread_ref_sl = None
        if mt5 is None or not name:
            return
        if name not in self.app.symbols_all:
            return  # пользователь ещё печатает
        mt5.symbol_select(name, True)
        si = mt5.symbol_info(name)
        if si is None:
            self.result.setPlainText(self.app.tr("sym_info_none", name=name))
            return
        tick_value = getattr(si, "trade_tick_value", 0) or getattr(
            si, "tick_value", 0)
        self.snap = core.SymbolSnap(
            tick_size=Decimal(str(si.trade_tick_size or si.point)),
            tick_value=Decimal(str(tick_value)),
            volume_min=Decimal(str(si.volume_min)),
            volume_max=Decimal(str(si.volume_max)),
            volume_step=Decimal(str(si.volume_step)),
            stops_level_points=int(getattr(si, "trade_stops_level", 0) or 0),
            digits=int(si.digits),
        )
        self._filling_bm = int(getattr(si, "filling_mode", 0) or 0)
        # [default_sl]: точное имя > маска (*XAU* и т.п.) > ATR
        entries = dict(self.app.cfg.items("default_sl")) \
            if self.app.cfg.has_section("default_sl") else {}
        self._default_sl_dist = core.resolve_default_sl(name, entries)
        comm_entries = dict(self.app.cfg.items("commission")) \
            if self.app.cfg.has_section("commission") else {}
        self._commission = core.resolve_default_sl(name, comm_entries)
        self._sl_src = ("ini", {"dist": self._default_sl_dist}) \
            if self._default_sl_dist is not None else None
        if self._default_sl_dist is None:
            self._try_atr_default(name)
        self._sl_autofill_value = None
        self.sl_edit.clear()
        self._refresh_sl_placeholder()
        self.vol_edit.setPlaceholderText(self.app.tr("ph_auto"))
        self._mark_valid(False, False)
        self._mark_dropped_tps(None)
        self.app.save_columns()

    def _refresh_sl_placeholder(self) -> None:
        """Плейсхолдер SL: «авто ±dist», если дефолт (ini/ATR) есть;
        иначе обычный «нет» — автоподстановки не будет."""
        if self._default_sl_dist:
            self.sl_edit.setPlaceholderText(
                self.app.tr("ph_sl_auto_dist",
                            dist=core.trim_num(self._default_sl_dist)))
        else:
            self.sl_edit.setPlaceholderText(self.app.tr("ph_none"))

    def _try_atr_default(self, name: str) -> None:
        cfg = self.app.cfg
        if cfg.get("ui", "auto_sl_atr", fallback="true").lower() != "true":
            return
        tf_name = cfg.get("ui", "atr_timeframe", fallback="M15").upper()
        period = int(cfg.get("ui", "atr_period", fallback="14"))
        mult = Decimal(cfg.get("ui", "atr_mult", fallback="1.5"))
        tf = getattr(mt5, f"TIMEFRAME_{tf_name}", mt5.TIMEFRAME_M15)
        try:
            rates = mt5.copy_rates_from_pos(name, tf, 0, period + 1)
        except Exception:
            return
        if rates is None or len(rates) < period + 1:
            return
        dist = core.atr_distance(
            [{"high": r["high"], "low": r["low"], "close": r["close"]}
             for r in rates],
            period, mult, self.snap.tick_size)
        if dist is None:
            return
        self._default_sl_dist = dist
        self._sl_src = ("atr", {"period": period, "tf": tf_name,
                                "mult": mult, "dist": dist})

    # ── цены ──────────────────────────────────────────────────────────────
    def tick(self) -> None:
        if mt5 is None:
            return
        name = self.symbol_box.currentText()
        if not name or name not in self.app.symbols_all:
            return
        t = mt5.symbol_info_tick(name)
        if t is None or not t.bid:
            return
        digits = self.snap.digits if self.snap else 2
        self._bid = Decimal(str(t.bid))
        self._ask = Decimal(str(t.ask))
        self.sell_btn.setText(f"SELL\n{t.bid:.{digits}f}")
        self.buy_btn.setText(f"BUY\n{t.ask:.{digits}f}")
        spread = self._ask - self._bid
        txt = f"{self.app.tr('sp')}: {spread}"
        color, weight = "#8b8e98", "normal"
        # Окраска после Расчёта: спред в % от SL-дистанции последнего
        # показанного плана (живёт с тиками до следующего Расчёта/символа).
        sl_d = getattr(self, "_spread_ref_sl", None)
        if sl_d:
            pct = core.pct_of(spread, sl_d)
            if pct is not None:
                bad = self.app.spread_bad_pct()
                warn = self.app.spread_warn_pct()
                if bad is not None and pct >= bad:
                    color, weight = "#e05252", "bold"
                elif warn is not None and pct >= warn:
                    color, weight = "#e0b252", "bold"
        self.spread_lbl.setText(txt)
        self.spread_lbl.setStyleSheet(
            f"color:{color}; font-size:11px; font-weight:{weight};")
        # аккаунт-строка — только в первой колонке
        if self.app.columns and self.app.columns[0] is self:
            self.acc_lbl.setText(self.app.acc_text())

    # ── расчёт ────────────────────────────────────────────────────────────
    def _gather(self, direction: str):
        app = self.app
        if self.snap is None:
            return core.PanelReject("no_symbol", {})
        if self._bid is None:
            return core.PanelReject("no_price", {"bid": "—", "ask": "—"})
        self._gather_risk_pct = None  # (pct, balance, risk) | None
        try:
            rt = self.risk_edit.text()
            pr = core.parse_risk(rt)
            if pr is None:
                if rt.strip():
                    return core.PanelReject("bad_input", {"text": rt})
                risk = Decimal("0")
            elif pr[0] == "pct":
                bal = app.live_balance()
                if bal is None:
                    return core.PanelReject("risk_pct_no_balance", {})
                risk = core.trim_money(bal * pr[1] / Decimal("100"))
                self._gather_risk_pct = (pr[1], bal, risk)
            else:
                risk = pr[1]
            entry = _dec(self.entry_edit.text())
            sl = _dec(self.sl_edit.text())
            manual_vol = _dec(self.vol_edit.text())
            tps = [d for d in (_dec(e.text()) for e in self.tp_edits)
                   if d is not None]
        except ValueError as exc:
            return core.PanelReject("bad_input", {"text": str(exc)})
        autofill = self._sl_autofill_value
        sl_is_auto = sl is None or (autofill is not None and sl == autofill)
        self._gather_sl_auto = False  # был ли SL этого плана автоподстановкой
        if sl_is_auto and self._default_sl_dist:
            ref = entry if entry is not None else (
                self._ask if direction == "BUY" else self._bid)
            sl = ref - self._default_sl_dist if direction == "BUY" \
                else ref + self._default_sl_dist
            self._gather_sl_auto = True
        # Поправка на спред (чекбокс): всё, что MT5 триггерит по ask,
        # вверх на спред — срабатывание совпадает с графиком (bid).
        # SELL: ручные SL/TP (срабатывают по ask). BUY-отложка: цена
        # входа (buy limit/stop срабатывают по ask). Авто-SL, рыночный
        # вход, SL/TP BUY и отложки SELL — по bid, не трогаются.
        # what-код: "SL" | "TP" | "SL/TP" | "ENTRY" (текст — в UI).
        self._gather_spread_adj = None  # (adj, what) | None
        if self.spread_adj_chk.isChecked():
            adj = self._ask - self._bid
            if adj > 0:
                sl_shifted = tp_shifted = entry_shifted = False
                if direction == "SELL":
                    if sl is not None and not self._gather_sl_auto:
                        sl = sl + adj
                        sl_shifted = True
                    if tps:
                        tps = [tp + adj for tp in tps]
                        tp_shifted = True
                elif direction == "BUY" and entry is not None:
                    entry = entry + adj
                    entry_shifted = True
                if entry_shifted:
                    what = "ENTRY"
                elif sl_shifted and tp_shifted:
                    what = "SL/TP"
                elif sl_shifted or tp_shifted:
                    what = "SL" if sl_shifted else "TP"
                else:
                    what = None
                if what:
                    self._gather_spread_adj = (core.trim_num(adj), what)
        if manual_vol is not None and sl is not None:
            plan = core.build_panel_plan(
                direction=direction, snap=self.snap,
                bid=self._bid, ask=self._ask,
                risk_usd=risk, entry=entry, sl=None, tps=tps,
                manual_volume=manual_vol,
                entry_warn_pct=app.entry_warn_pct(),
                levels_warn_pct=app.levels_warn_pct(),
                min_rr=app.min_rr(),
                commission_per_lot=self._commission,
            )
            if isinstance(plan, core.PanelReject):
                return plan
            dist = abs(plan.entry_price - sl)
            loss_lot = (dist / self.snap.tick_size) * self.snap.tick_value
            if self._commission is not None and self._commission > 0:
                loss_lot += self._commission
            risk_eff = core.trim_money(loss_lot * plan.total_volume)
            profit_eff, rr, rr_max = core.profit_and_rr(
                entry_price=plan.entry_price, subs=plan.subs,
                snap=self.snap, risk_effective=risk_eff,
                commission_per_lot=self._commission)
            warns = [("manual_lot", {})] + \
                    [w for w in plan.warnings if w[0] != "no_sl"]
            mr = app.min_rr()
            if rr is not None and mr is not None and rr < mr:
                warns.append(("low_rr", {"rr": rr, "min": mr}))
            return self._post_plan(core.PanelPlan(
                direction=plan.direction, entry_price=plan.entry_price,
                is_pending=plan.is_pending, pending_kind=plan.pending_kind,
                sl_price=sl, sl_distance=dist,
                total_volume=plan.total_volume, subs=plan.subs,
                loss_per_lot=loss_lot,
                risk_effective=risk_eff,
                profit_effective=profit_eff, rr=rr, rr_max=rr_max,
                warnings=warns,
            ))
        return self._post_plan(core.build_panel_plan(
            direction=direction, snap=self.snap,
            bid=self._bid, ask=self._ask,
            risk_usd=risk, entry=entry, sl=sl, tps=tps,
            manual_volume=manual_vol,
            entry_warn_pct=app.entry_warn_pct(),
            levels_warn_pct=app.levels_warn_pct(),
            min_rr=app.min_rr(),
            commission_per_lot=self._commission,
        ))

    def _post_plan(self, plan):
        """UI-достройка плана: warning «спред дорог против ближайшего TP»
        (spread_tp_warn_pct из ini). Метрика от СЫРОГО текущего спреда —
        это стоимость входа, независимо от галки поправки. Warning в
        warnings ⇒ окно подтверждения перед отправкой обязательно."""
        if isinstance(plan, core.PanelReject):
            return plan
        thr = self.app.spread_tp_warn_pct()
        if thr is None or self._bid is None:
            return plan
        spread = self._ask - self._bid
        tp_dists = [abs(plan.entry_price - s.tp)
                    for s in plan.subs if s.tp is not None]
        if spread > 0 and tp_dists and min(tp_dists) > 0:
            pct = core.pct_of(spread, min(tp_dists))
            if pct is not None and pct >= thr:
                plan.warnings.append(
                    ("spread_vs_tp", {"pct": core.trim_num(pct)}))
        return plan

    def _high_risk_warn(self, res: core.PanelPlan) -> Optional[dict]:
        """Params для warn_high_risk, если риск плана превышает
        risk_warn_pct от живого баланса; иначе None. UI-слой: ядро
        баланса не знает. Работает для $, % и ручного лота одинаково —
        считает от фактического risk_effective."""
        limit = self.app.risk_warn_pct()
        if limit is None or res.risk_effective is None:
            return None
        if self._gather_risk_pct:
            bal = self._gather_risk_pct[1]  # баланс уже запрошен
        else:
            bal = self.app.live_balance()
        pct = core.pct_of(res.risk_effective, bal)
        if pct is None or pct <= limit:
            return None
        return {"risk": res.risk_effective, "pct": core.trim_num(pct),
                "limit": core.trim_num(limit)}

    def _spadj_what(self, code: str) -> str:
        """Отображаемое имя сдвинутого поправкой на спред: коды SL/TP —
        как есть (языконезависимы), ENTRY — переводится (spadj_entry)."""
        return self.app.tr("spadj_entry") if code == "ENTRY" else code

    def _plan_head(self, res: core.PanelPlan) -> str:
        if res.is_pending:
            return self.app.tr("pending", kind=res.pending_kind or "")
        return self.app.tr("market")

    def _mark_dropped_tps(self, plan) -> None:
        """Красная рамка на TP-полях, не вошедших в план (объёма не хватило).

        Сопоставление по значениям: первые len(plan.subs) ЗАПОЛНЕННЫХ
        TP-полей вошли, остальные заполненные — отброшены."""
        used = sum(1 for s in plan.subs if s.tp is not None) \
            if plan is not None else None
        seen = 0
        for e in self.tp_edits:
            filled = bool(e.text().strip())
            dropped = False
            if plan is not None and filled:
                seen += 1
                dropped = seen > used
            e.setProperty("tpdropped", "true" if dropped else "false")
            e.style().unpolish(e)
            e.style().polish(e)

    def _mark_valid(self, buy_ok: bool, sell_ok: bool) -> None:
        """Жёлтая рамка на кнопках направлений, прошедших валидацию расчёта."""
        for btn, ok in ((self.buy_btn, buy_ok), (self.sell_btn, sell_ok)):
            btn.setProperty("calcvalid", "true" if ok else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def on_calc(self) -> None:
        tr = self.app.tr
        res_buy = self._gather("BUY")
        buy_auto = getattr(self, "_gather_sl_auto", False)
        buy_spadj = self._gather_spread_adj
        res_sell = self._gather("SELL")
        sell_auto = getattr(self, "_gather_sl_auto", False)
        sell_spadj = self._gather_spread_adj
        buy_ok = isinstance(res_buy, core.PanelPlan)
        sell_ok = isinstance(res_sell, core.PanelPlan)
        self._mark_valid(buy_ok, sell_ok)
        # Поле SL при автоподстановке: обе стороны валидны → поле пустое,
        # оба значения в плейсхолдере (не путаем превью с полем); валидна
        # одна → её SL в поле. Ручной SL не трогаем.
        both_auto = buy_ok and buy_auto and sell_ok and sell_auto
        if both_auto:
            self.sl_edit.clear()
            self._sl_autofill_value = None
        elif buy_ok and buy_auto and not sell_ok:
            self._sl_autofill_value = core.trim_num(res_buy.sl_price)
            self.sl_edit.setText(str(self._sl_autofill_value))
        elif sell_ok and sell_auto and not buy_ok:
            self._sl_autofill_value = core.trim_num(res_sell.sl_price)
            self.sl_edit.setText(str(self._sl_autofill_value))
        res = res_buy if buy_ok else res_sell
        # Референс для окраски строки «Спред»: SL-дистанция показанного
        # плана; оба направления невалидны → окраска гаснет.
        self._spread_ref_sl = None if isinstance(res, core.PanelReject) \
            else res.sl_distance
        if isinstance(res, core.PanelReject):
            self._mark_dropped_tps(None)
            self.result.setPlainText(
                f"✖ BUY: {self.app.rej_text(res_buy)}\n"
                f"✖ SELL: {self.app.rej_text(res_sell)}")
            return
        self._mark_dropped_tps(res)
        # Лот: серии равных сжимаются: «0.04» | «3×0.03» | «2×0.04+3×0.03»
        # (порядок слагаемых соответствует порядку целей в строке TP ниже)
        vols = [s.volume for s in res.subs]
        groups: List[list] = []
        for v in vols:
            if groups and groups[-1][0] == v:
                groups[-1][1] += 1
            else:
                groups.append([v, 1])
        if len(vols) == 1:
            lots = f"{res.total_volume}"
        else:
            parts = [f"{c}×{v}" if c > 1 else f"{v}" for v, c in groups]
            lots = f"{res.total_volume} = " + "+".join(parts)
        lot_line = tr("pv_lot", lots=lots)
        if res.risk_effective is not None:
            lot_line += tr("pv_risk", risk=res.risk_effective)
            if self._gather_risk_pct:
                _pct, bal, _r = self._gather_risk_pct
                pf = core.pct_of(res.risk_effective, bal)
                if pf is not None:
                    lot_line += tr("pv_risk_pct", pf=core.trim_num(pf))
            if self._commission:
                lot_line += tr("pv_comm", c=self._commission)
        # Шапка в превью — только для отложки и только ТИП (limit/stop):
        # его панель определяет сама и больше он нигде не виден; цена
        # дублирует поле «Вход», рыночная — кнопки SELL/BUY.
        lines = [lot_line]
        if res.is_pending:
            lines.insert(0, self._plan_head(res))
        if res.sl_price is not None:
            src = ""
            if both_auto or res.sl_price == self._sl_autofill_value:
                kind = self._sl_src[0] if self._sl_src else "ini"
                src = tr("pv_src_atr" if kind == "atr" else "pv_src_auto")
            lines.append(tr("pv_sl", sl=core.trim_num(res.sl_price),
                            dist=core.trim_num(res.sl_distance), src=src))
            if both_auto:
                lines.append(tr("res_sl_both",
                                buy=core.trim_num(res_buy.sl_price),
                                sell=core.trim_num(res_sell.sl_price)))
        tps_shown = [s.tp for s in res.subs if s.tp is not None]
        if tps_shown:
            lines.append(tr("pv_tp",
                            tps=" / ".join(str(t) for t in tps_shown)))
        if res.rr is not None:
            if res.rr_max is not None:
                lines.append(tr("pv_rr_max", rr=res.rr, m=res.rr_max,
                                profit=res.profit_effective))
            else:
                lines.append(tr("pv_rr", rr=res.rr,
                                profit=res.profit_effective))
        # расчётный лот — в плейсхолдер поля (виден, пока поле пустое)
        self.vol_edit.setPlaceholderText(
            tr("ph_lot_auto", v=res.total_volume))
        for d, ok, sp in (("BUY", buy_ok, buy_spadj),
                          ("SELL", sell_ok, sell_spadj)):
            if ok and sp:
                adj, what = sp
                lines.append(tr("res_spread_adj", dir=d, adj=adj,
                                what=self._spadj_what(what)))
        hr = self._high_risk_warn(res)
        if hr is not None:
            lines.append(f"⚠ {tr('warn_high_risk', **hr)}")
        for w in res.warnings:
            lines.append(f"⚠ {self.app.warn_text(w)}")
        self.result.setPlainText("\n".join(lines))

    # ── исполнение ────────────────────────────────────────────────────────
    def on_trade(self, direction: str) -> None:
        app = self.app
        now = time.monotonic()
        if now - self._last_send_ts < 1.5:
            return  # анти-дабл-клик
        res = self._gather(direction)
        if isinstance(res, core.PanelReject):
            _play_sound("warn")
            QMessageBox.warning(self, app.tr("err_title"), app.rej_text(res))
            return
        if getattr(self, "_gather_sl_auto", False) and res.sl_price is not None:
            self._sl_autofill_value = core.trim_num(res.sl_price)
            self.sl_edit.setText(str(self._sl_autofill_value))
        high_risk = self._high_risk_warn(res)
        need_confirm = True
        if app.cfg.get("ui", "confirm_full_plan",
                       fallback="false").lower() != "true":
            has_tp = any(s.tp is not None for s in res.subs)
            if res.sl_price is not None and has_tp and not res.warnings \
                    and high_risk is None:
                need_confirm = False
        lines = [
            f"{direction} {self.symbol_box.currentText()}",
            f"{self._plan_head(res)} @ {res.entry_price}",
            app.tr("res_lot", vol=res.total_volume, n=len(res.subs)),
        ]
        for i, s in enumerate(res.subs, 1):
            lines.append(app.tr("res_sub", i=i, vol=s.volume,
                                tp=s.tp or "—"))
        lines.append(app.tr("res_sl_line",
                            sl=res.sl_price or app.tr("res_no_sl")))
        if res.risk_effective is not None:
            lines.append(app.tr("res_risk", risk=res.risk_effective))
        if res.risk_effective is not None and self._gather_risk_pct:
            _pct, bal, _r = self._gather_risk_pct
            pf = core.pct_of(res.risk_effective, bal)
            if pf is not None:
                lines.append(app.tr("res_risk_pct", pf=core.trim_num(pf)))
        if res.risk_effective is not None and self._commission:
            lines.append(app.tr("res_commission", c=self._commission))
        if self._gather_spread_adj:
            adj, what = self._gather_spread_adj
            lines.append(app.tr("res_spread_adj", dir=direction, adj=adj,
                                what=self._spadj_what(what)))
        if high_risk is not None:
            lines.append(f"⚠ {app.tr('warn_high_risk', **high_risk)}")
        for w in res.warnings:
            lines.append(f"⚠ {app.warn_text(w)}")
        if need_confirm:
            _play_sound("warn")
            # Критичные строки (⚠) — красным и НАВЕРХ: чтобы плохой RR или
            # дорогой спред не тонули в середине плана (реальный кейс).
            crit = [ln for ln in lines if ln.startswith("⚠")]
            rest = [ln for ln in lines if not ln.startswith("⚠")]
            body = "".join(
                f'<div style="color:#e05252;font-weight:bold">'
                f"{_html.escape(ln)}</div>" for ln in crit)
            if crit:
                body += "<div style=\'margin-top:6px\'></div>"
            body += "<br>".join(_html.escape(ln) for ln in rest)
            body += "<br><br>" + _html.escape(app.tr("confirm_open"))
            box = QMessageBox(self)
            box.setWindowTitle(app.tr("confirm_title"))
            box.setIcon(QMessageBox.Question)
            box.setTextFormat(Qt.RichText)
            box.setText(body)
            box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            box.setDefaultButton(QMessageBox.No)
            if box.exec() != QMessageBox.Yes:
                return
            # Пересбор ПОСЛЕ подтверждения: пока диалог был открыт, цены и
            # спред ушли (тик-таймер работает и под модальным окном) —
            # отправляем план от актуального тика, не от момента клика.
            # Стал невалиден (цена пересекла уровень) — отмена с ошибкой.
            res2 = self._gather(direction)
            if isinstance(res2, core.PanelReject):
                _play_sound("warn")
                QMessageBox.warning(self, app.tr("err_title"),
                                    app.rej_text(res2))
                return
            res = res2
            if getattr(self, "_gather_sl_auto", False) \
                    and res.sl_price is not None:
                self._sl_autofill_value = core.trim_num(res.sl_price)
                self.sl_edit.setText(str(self._sl_autofill_value))
        if mt5 is None:
            QMessageBox.information(self, "TradePilot", app.tr("demo_send"))
            return
        self._last_send_ts = now
        self.sell_btn.setEnabled(False)
        self.buy_btn.setEnabled(False)
        try:
            self._send(direction, res)
        finally:
            QTimer.singleShot(1500, lambda: (
                self.sell_btn.setEnabled(True),
                self.buy_btn.setEnabled(True)))

    def _send(self, direction: str, plan: core.PanelPlan) -> None:
        app = self.app
        name = self.symbol_box.currentText()
        results = []
        all_ok = True
        for sub in plan.subs:
            if plan.is_pending:
                otype = {
                    ("BUY", "limit"): mt5.ORDER_TYPE_BUY_LIMIT,
                    ("BUY", "stop"): mt5.ORDER_TYPE_BUY_STOP,
                    ("SELL", "limit"): mt5.ORDER_TYPE_SELL_LIMIT,
                    ("SELL", "stop"): mt5.ORDER_TYPE_SELL_STOP,
                }[(direction, plan.pending_kind)]
                req = {
                    "action": mt5.TRADE_ACTION_PENDING,
                    "symbol": name,
                    "volume": float(sub.volume),
                    "type": otype,
                    "price": float(plan.entry_price),
                    "type_time": mt5.ORDER_TIME_GTC,
                    "type_filling": core.pick_filling_mode(
                        self._filling_bm, for_market=False),
                }
            else:
                tick = mt5.symbol_info_tick(name)
                price = tick.ask if direction == "BUY" else tick.bid
                req = {
                    "action": mt5.TRADE_ACTION_DEAL,
                    "symbol": name,
                    "volume": float(sub.volume),
                    "type": (mt5.ORDER_TYPE_BUY if direction == "BUY"
                             else mt5.ORDER_TYPE_SELL),
                    "price": float(price),
                    "deviation": 20,
                    "type_filling": core.pick_filling_mode(
                        self._filling_bm, for_market=True),
                }
            if plan.sl_price is not None:
                req["sl"] = float(plan.sl_price)
            if sub.tp is not None:
                req["tp"] = float(sub.tp)
            r = mt5.order_send(req)
            retcode = getattr(r, "retcode", None)
            ok = r is not None and retcode == mt5.TRADE_RETCODE_DONE
            tp_txt = sub.tp if sub.tp is not None else app.tr("ph_dash")
            if ok:
                line = app.tr("send_ok", vol=sub.volume, tp=tp_txt)
            else:
                all_ok = False
                # причина: комментарий брокера; нет его — хотя бы retcode
                why = (getattr(r, "comment", "") or "").strip() \
                    or f"retcode {retcode or '?'}"
                line = app.tr("send_fail", vol=sub.volume, tp=tp_txt, why=why)
                hint_key = f"hint_{retcode}"
                if hint_key in TR[app.lang]:
                    line += "\n  " + app.tr(hint_key)
            results.append(line)
        # Заголовок: успех → «Открыто: Long …» / «Выставлено: Buy Limit …»
        # (тип отложки — фактически отправленный); есть отказы → старый
        # нейтральный заголовок, по строкам видно, что прошло (✔/✖).
        if all_ok:
            if plan.is_pending:
                kind = ("Buy" if direction == "BUY" else "Sell") + " " + \
                    ("Limit" if plan.pending_kind == "limit" else "Stop")
                head = app.tr("send_placed", kind=kind,
                              price=core.trim_num(plan.entry_price),
                              vol=core.trim_num(plan.total_volume))
            else:
                head = app.tr(
                    "send_opened",
                    dir_word="Long" if direction == "BUY" else "Short",
                    vol=core.trim_num(plan.total_volume), name=name)
        else:
            head = app.tr("send_head", direction=direction, name=name)
        txt = head + "\n" + "\n".join(results)
        # Итог при полном успехе: макс. убыток (сработал SL до всех TP) и
        # макс. профит (все TP взяты) — с учётом комиссии, из плана.
        if all_ok:
            tail = []
            if plan.risk_effective is not None:
                tail.append(app.tr("send_max_loss",
                                   v=core.trim_money(plan.risk_effective)))
            if plan.profit_effective is not None:
                tail.append(app.tr("send_max_profit",
                                   v=core.trim_money(plan.profit_effective)))
            if tail:
                txt += "\n\n" + "\n".join(tail)
        self.result.setPlainText(txt)
        _play_sound("ok" if all_ok else "warn")
        app.save_columns()


class Panel(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.cfg = self._load_ini()
        self.lang = self.cfg.get("ui", "lang", fallback="ru")
        if self.lang not in TR:
            self.lang = "ru"
        self.symbols_all: List[str] = []
        self.symbol_items: List[str] = []
        self.columns: List[TradeColumn] = []
        self._acc_line = ""
        self._acc = None  # (login, balance, currency)

        self._init_mt5()
        self._load_symbol_cache()
        self._build_ui()
        self._restore_columns()
        self._retranslate()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(int(self.cfg.get("ui", "poll_ms", fallback="300")))

    # ── i18n ──────────────────────────────────────────────────────────────
    def tr(self, key: str, **params) -> str:
        s = TR[self.lang].get(key) or TR["ru"].get(key) or key
        return s.format(**params) if params else s

    def warn_text(self, w: core.Warn) -> str:
        code, params = w
        return self.tr(f"warn_{code}", **params)

    def rej_text(self, r: core.PanelReject) -> str:
        return self.tr(f"rej_{r.reason}", **r.params)

    def risk_warn_pct(self) -> Optional[Decimal]:
        raw = self.cfg.get("ui", "risk_warn_pct", fallback="5").strip()
        try:
            v = Decimal(raw)
        except Exception:
            return None
        return v if v > 0 else None

    def spread_warn_pct(self) -> Optional[Decimal]:
        """Порог «жёлтого» спреда, % от SL-дистанции плана. Дефолт 20:
        штатный спред при ATR-стопе (~10% на золоте) краситься не должен."""
        return self._cfg_dec("spread_warn_pct", "20")

    def spread_bad_pct(self) -> Optional[Decimal]:
        """Порог «красного» спреда, % от SL-дистанции плана."""
        return self._cfg_dec("spread_bad_pct", "40")

    def spread_tp_warn_pct(self) -> Optional[Decimal]:
        """Порог warning «спред дорог против ближайшего TP», %."""
        return self._cfg_dec("spread_tp_warn_pct", "50")

    def _cfg_dec(self, key: str, fallback: str) -> Optional[Decimal]:
        raw = self.cfg.get("ui", key, fallback=fallback).strip()
        try:
            v = Decimal(raw)
        except Exception:
            return None
        return v if v > 0 else None

    def min_rr(self) -> Optional[Decimal]:
        raw = self.cfg.get("ui", "min_rr", fallback="1").strip()
        try:
            v = Decimal(raw)
        except Exception:
            return None
        return v if v > 0 else None

    def levels_warn_pct(self) -> Optional[Decimal]:
        raw = self.cfg.get("ui", "levels_warn_pct", fallback="25").strip()
        try:
            v = Decimal(raw)
        except Exception:
            return None
        return v if v > 0 else None

    def entry_warn_pct(self) -> Optional[Decimal]:
        raw = self.cfg.get("ui", "entry_warn_pct", fallback="2").strip()
        try:
            v = Decimal(raw)
        except Exception:
            return None
        return v if v > 0 else None

    def _retranslate(self) -> None:
        t = self.tr
        self.setWindowTitle(f"TradePilot Pro v{APP_VERSION}")
        self.lang_box.setToolTip(t("tip_lang"))
        self.addcol_btn.setText(t("btn_add_col"))
        self.info_btn.setText(t("btn_info"))
        self.info_btn.setToolTip(t("tip_info"))
        self.addcol_btn.setToolTip(t("tip_add_col"))
        for col in self.columns:
            col.retranslate()
        if self.columns:
            if mt5 is None:
                self.columns[0].acc_lbl.setText(t("demo_mode"))
            else:
                self.columns[0].acc_lbl.setText(self.acc_text())

    def _on_lang_changed(self, text: str) -> None:
        lang = text.lower()
        if lang not in TR or lang == self.lang:
            return
        self.lang = lang
        self._save_ini("ui", "lang", lang)
        self._retranslate()

    # ── конфиг ────────────────────────────────────────────────────────────
    def _load_ini(self) -> configparser.ConfigParser:
        # interpolation=None: иначе '%' в значениях (risk_usd = 1%) роняет
        # configparser (InterpolationSyntaxError) ещё до создания окна
        cfg = configparser.ConfigParser(interpolation=None)
        if INI_PATH.exists():
            cfg.read(INI_PATH, encoding="utf-8")
        return cfg

    def _save_ini(self, section: str, key: str, value: str) -> None:
        """Точечно обновить key в section, СОХРАНЯЯ комментарии файла.

        configparser.write() выбрасывает комментарии, поэтому правим текст
        ini вручную: находим секцию, в ней строку key (активную или
        закомментированную ';key =') и заменяем; нет строки — дописываем
        в конец секции. Файла нет — создаём минимальный.
        """
        if not self.cfg.has_section(section):
            self.cfg.add_section(section)
        self.cfg.set(section, key, value)  # in-memory для текущей сессии
        try:
            text = INI_PATH.read_text(encoding="utf-8") \
                if INI_PATH.exists() else ""
            lines = text.splitlines()
            out: list[str] = []
            in_sec = False
            done = False
            sec_end = None  # индекс в out, куда дописать key, если не найден
            for ln in lines:
                stripped = ln.strip()
                if stripped.startswith("[") and stripped.endswith("]"):
                    if in_sec and not done:
                        sec_end = len(out)
                    in_sec = (stripped[1:-1].strip().lower()
                              == section.lower())
                    out.append(ln)
                    continue
                if in_sec and not done:
                    bare = stripped.lstrip(";").lstrip()
                    if bare.lower().startswith(key.lower()) and \
                            "=" in bare and \
                            bare.split("=", 1)[0].strip().lower() \
                            == key.lower():
                        out.append(f"{key} = {value}")
                        done = True
                        continue
                out.append(ln)
            if not done:
                if sec_end is not None:
                    out.insert(sec_end, f"{key} = {value}")
                elif in_sec:
                    out.append(f"{key} = {value}")
                else:
                    out += ["", f"[{section}]", f"{key} = {value}"]
            INI_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")
        except OSError:
            pass


    # ── MT5 / символы ─────────────────────────────────────────────────────
    def _init_mt5(self) -> None:
        if mt5 is None:
            return
        login = self.cfg.get("account", "login", fallback="").strip()
        password = self.cfg.get("account", "password", fallback="").strip()
        server = self.cfg.get("account", "server", fallback="").strip()
        if login and password and server:
            ok = mt5.initialize(login=int(login), password=password,
                                server=server)
        else:
            ok = mt5.initialize()
        if not ok:
            self._acc_line = f"MT5: {mt5.last_error()}"
            return
        acc = mt5.account_info()
        if acc:
            self._acc = (acc.login, acc.balance, acc.currency)

    def live_balance(self) -> Optional[Decimal]:
        """Свежий баланс из терминала (для риска в %). Обновляет и данные
        шапки. None — MT5 недоступен."""
        if mt5 is None:
            return None
        acc = mt5.account_info()
        if not acc:
            return None
        self._acc = (acc.login, acc.balance, acc.currency)
        return Decimal(str(acc.balance))

    def acc_text(self) -> str:
        """Строка аккаунта для шапки первой колонки (переводимая)."""
        if self._acc:
            login, bal, cur = self._acc
            return self.tr("acc_line", login=login, bal=f"{bal:.2f}", cur=cur)
        return self._acc_line  # ошибка MT5 или пусто

    def _load_symbol_cache(self) -> None:
        favs = [s.strip() for s in
                self.cfg.get("symbols", "favorites", fallback="").split(",")
                if s.strip()]
        if mt5 is not None:
            try:
                self.symbols_all = [s.name for s in (mt5.symbols_get() or [])]
            except Exception:
                self.symbols_all = []
        self.symbol_items = favs + [s for s in self.symbols_all
                                    if s not in favs]

    # ── UI ────────────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        if self.cfg.get("ui", "always_on_top",
                        fallback="true").lower() == "true":
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setStyleSheet(DARK_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(6)
        # окно всегда равно размеру контента: растёт И ужимается само
        # (добавление/удаление TP-полей и колонок) — без ручных adjustSize
        root.setSizeConstraint(QVBoxLayout.SetFixedSize)

        head = QHBoxLayout()
        self.lang_box = QComboBox()
        self.lang_box.addItems(["RU", "EN"])
        self.lang_box.setCurrentText(self.lang.upper())
        self.lang_box.currentTextChanged.connect(self._on_lang_changed)
        self.lang_box.setFixedWidth(52)
        self.addcol_btn = QPushButton()
        self.addcol_btn.setObjectName("addcol")
        self.addcol_btn.clicked.connect(lambda: self.add_column())
        self.info_btn = QPushButton()
        self.info_btn.setObjectName("info")
        self.info_btn.clicked.connect(self._show_help)
        head.addStretch(1)
        head.addWidget(self.addcol_btn)
        head.addWidget(self.lang_box)
        head.addWidget(self.info_btn)
        root.addLayout(head)

        self.cols_lay = QHBoxLayout()
        self.cols_lay.setSpacing(8)
        root.addLayout(self.cols_lay, 1)



    # ── колонки ───────────────────────────────────────────────────────────
    def add_column(self, symbol: str = "") -> None:
        if len(self.columns) >= MAX_COLUMNS:
            return
        col = TradeColumn(self, symbol)
        if self.columns:
            sep = QFrame()
            sep.setObjectName("vline")
            sep.setFrameShape(QFrame.VLine)
            self.cols_lay.addWidget(sep)
        self.cols_lay.addWidget(col)
        self.columns.append(col)
        col.retranslate()
        self.save_columns()

    def remove_column(self, col: "TradeColumn") -> None:
        if len(self.columns) <= 1:
            return  # последнюю не закрываем
        idx = self.columns.index(col)
        self.columns.remove(col)
        # убрать колонку и её разделитель из layout'а
        col.setParent(None)
        col.deleteLater()
        # разделители: пересобрать layout проще, чем искать соседний QFrame
        while self.cols_lay.count():
            item = self.cols_lay.takeAt(0)
            w = item.widget()
            if w is not None and not isinstance(w, TradeColumn):
                w.deleteLater()
        for i, c in enumerate(self.columns):
            if i:
                sep = QFrame()
                sep.setObjectName("vline")
                sep.setFrameShape(QFrame.VLine)
                self.cols_lay.addWidget(sep)
            self.cols_lay.addWidget(c)
        self.save_columns()

    def _restore_columns(self) -> None:
        """Старт всегда с ОДНОЙ колонкой (дефолтное окно); помним только
        символ первой — набор колонок не восстанавливается (решение
        v1.2.0: чистый старт)."""
        raw = self.cfg.get("ui", "last_symbols", fallback="").strip()
        if not raw:  # миграция со старого ключа
            raw = self.cfg.get("ui", "last_symbol", fallback="").strip()
        names = [s.strip() for s in raw.split(",") if s.strip()]
        self.add_column(names[0] if names else "")

    def save_columns(self) -> None:
        names = [c.symbol_box.currentText() for c in self.columns]
        self._save_ini("ui", "last_symbols", ", ".join(names))

    def _show_help(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(self.tr("help_title"))
        dlg.setStyleSheet(DARK_QSS)
        dlg.resize(430, 400)
        lay = QVBoxLayout(dlg)
        txt = QTextBrowser()
        txt.setOpenLinks(False)  # ссылки обрабатываем сами (см. _on_link)

        def render(copied: bool = False) -> None:
            txt.setHtml(self.tr(
                "help_text", ver=APP_VERSION,
                cloudtips=DONATE_CLOUDTIPS, paypal=DONATE_PAYPAL,
                usdt=DONATE_USDT, issues=PROJECT_ISSUES, tg=CONTACT_TG,
                channel=CHANNEL_TG,
                copylbl=self.tr("btn_copied" if copied else "btn_copy")))

        def _on_link(url) -> None:
            if url.scheme() == "copy":  # клик по [Копировать] у USDT
                QApplication.clipboard().setText(DONATE_USDT)
                render(True)
                QTimer.singleShot(1500, render)
            else:
                QDesktopServices.openUrl(url)

        txt.anchorClicked.connect(_on_link)
        render()
        lay.addWidget(txt)
        dlg.exec()

    # ── таймер ────────────────────────────────────────────────────────────
    def _tick(self) -> None:
        for col in self.columns:
            col.tick()


ICON_PATH = _base / "tradepilot.ico"


def _excepthook(etype, value, tb) -> None:
    """Любое необработанное исключение (в т.ч. в Qt-слотах) — окном с
    трейсбеком, а не молчанием pythonw. Статические строки без tr():
    может сработать до создания Panel/TR."""
    import traceback
    text = "".join(traceback.format_exception(etype, value, tb))
    sys.__excepthook__(etype, value, tb)  # и в консоль/лог, если есть
    try:
        QMessageBox.critical(
            None, "TradePilot — ошибка / error",
            "Непредвиденная ошибка / Unexpected error:\n\n" + text[-1500:])
    except Exception:
        pass


def _check_core_revision() -> bool:
    got = getattr(core, "CORE_REVISION", None)
    if got == REQUIRED_CORE:
        return True
    QMessageBox.critical(
        None, "TradePilot",
        "Файлы разных версий / mismatched files:\n"
        f"tradepilot.py ждёт ядро {REQUIRED_CORE}, "
        f"tradepilot_core.py = {got}.\n"
        "Замените ОБА файла из одного релиза.\n"
        "Replace BOTH files from the same release.")
    return False


def main() -> int:
    # Windows: без собственного AppUserModelID taskbar группирует окно под
    # python.exe и показывает его иконку. Задаём свой ID до создания окна.
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "TradePilot.Panel")
        except Exception:
            pass
    app = QApplication(sys.argv)
    sys.excepthook = _excepthook
    app.setFont(QFont("Segoe UI", 9))
    if not _check_core_revision():
        return 1
    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))
    w = Panel()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
