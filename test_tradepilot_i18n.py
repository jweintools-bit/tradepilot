# -*- coding: utf-8 -*-
"""
test_tradepilot_i18n.py — тест полноты переводов TradePilot.

Ловит рассинхрон при добавлении функционала:
  • наборы ключей ru и en идентичны (ничего не переведено наполовину);
  • каждый warning-код ядра имеет warn_* в обоих языках;
  • каждый reject-код ядра имеет rej_* в обоих языках;
  • у каждого поля формы есть tip_* в обоих языках;
  • плейсхолдеры {param} в ru и en совпадают (format не упадёт).

Словарь TR парсится из tradepilot.py без импорта (PySide6 не нужен).
Запуск: python test_tradepilot_i18n.py
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent


def _c(t, c): return f"\033[{c}m{t}\033[0m"


def _ok(label, cond):
    print(f"  {_c('✅ PASS', '32') if cond else _c('❌ FAIL', '31')}  {label}")
    return 0 if cond else 1


def load_tr() -> dict:
    """Достать словарь TR из tradepilot.py через AST (без импорта Qt)."""
    tree = ast.parse((HERE / "tradepilot.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "TR":
                    return ast.literal_eval(node.value)
    raise AssertionError("словарь TR не найден в tradepilot.py")


def core_codes() -> tuple[set, set]:
    """Warning- и reject-коды из tradepilot_core.py (по литералам)."""
    src = (HERE / "tradepilot_core.py").read_text(encoding="utf-8")
    warns = set(re.findall(r'warnings\.append\(\("(\w+)"', src))
    rejs = set(re.findall(r'PanelReject\("(\w+)"', src))
    return warns, rejs


def ui_codes() -> tuple[set, set]:
    """Коды, порождаемые UI-слоем (manual_lot, no_symbol и т.п.)."""
    src = (HERE / "tradepilot.py").read_text(encoding="utf-8")
    warns = set(re.findall(r'\("(\w+)", \{\}\)\]', src))  # [("manual_lot", {})]
    rejs = set(re.findall(r'core\.PanelReject\("(\w+)"', src))
    return warns, rejs


def placeholders(s: str) -> set:
    return set(re.findall(r"\{(\w+)\}", s))


def main() -> int:
    print("=" * 70)
    print("  TEST: i18n полнота (TradePilot)")
    print("=" * 70)
    failed = 0
    tr = load_tr()

    print("\n— паритет ru/en —")
    ru, en = set(tr["ru"]), set(tr["en"])
    failed += _ok(f"языки: {sorted(tr)}", set(tr) == {"ru", "en"})
    only_ru, only_en = ru - en, en - ru
    failed += _ok(f"нет ключей только в ru {sorted(only_ru) or ''}", not only_ru)
    failed += _ok(f"нет ключей только в en {sorted(only_en) or ''}", not only_en)

    print("\n— покрытие кодов ядра —")
    cw, cr = core_codes()
    failed += _ok(f"warning-коды найдены ({len(cw)})", len(cw) >= 5)
    for code in sorted(cw):
        failed += _ok(f"warn_{code} есть в ru+en",
                      f"warn_{code}" in ru and f"warn_{code}" in en)
    failed += _ok(f"reject-коды найдены ({len(cr)})", len(cr) >= 10)
    for code in sorted(cr):
        failed += _ok(f"rej_{code} есть в ru+en",
                      f"rej_{code}" in ru and f"rej_{code}" in en)

    print("\n— покрытие кодов UI-слоя —")
    uw, ur = ui_codes()
    for code in sorted(uw):
        failed += _ok(f"warn_{code} (UI) есть в ru+en",
                      f"warn_{code}" in ru and f"warn_{code}" in en)
    for code in sorted(ur):
        failed += _ok(f"rej_{code} (UI) есть в ru+en",
                      f"rej_{code}" in ru and f"rej_{code}" in en)

    print("\n— тултипы полей —")
    for tip in ("tip_symbol", "tip_risk", "tip_entry", "tip_sl", "tip_lot",
                "tip_tp", "tip_add_tp", "tip_del_tp", "tip_calc", "tip_sell",
                "tip_buy", "tip_lang", "tip_info", "tip_add_col",
                "tip_close_col"):
        failed += _ok(f"{tip} в ru+en", tip in ru and tip in en)

    print("\n— справка и плейсхолдеры —")
    failed += _ok("help_text в ru+en", "help_text" in ru and "help_text" in en)
    mismatch = [k for k in (ru & en)
                if placeholders(tr["ru"][k]) != placeholders(tr["en"][k])]
    failed += _ok(f"плейсхолдеры {{param}} совпадают {mismatch or ''}",
                  not mismatch)

    print("\n" + "=" * 70)
    print(_c("  ВСЕ ТЕСТЫ ПРОШЛИ ✅", "32") if failed == 0
          else _c(f"  ОШИБОК: {failed} ❌", "31"))
    print("=" * 70)
    return failed


if __name__ == "__main__":
    sys.exit(main())
