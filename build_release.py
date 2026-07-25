# -*- coding: utf-8 -*-
"""
build_release.py — сборка релиза TradePilot.

Что делает:
  1. Читает APP_VERSION из tradepilot.py (единственный источник версии).
  2. Ставит pyinstaller в venv, если его нет.
  3. Собирает onedir-сборку без консоли: папка с TradePilot.exe и его
     библиотеками. Почему НЕ onefile: самораспаковывающийся монолит —
     любимый паттерн ML-эвристик антивирусов (ложный Wacatac.B!ml у
     Defender на VirusTotal, 7/65); onedir снимает это + стартует быстрее.
  4. Складывает в release/TradePilot_v{версия}/: содержимое onedir +
     tradepilot.ini + README.md (ini и README перезаписываются всегда —
     релиз = эталон).
  5. Чистит временные build/, dist/, *.spec.

Запуск (из папки trade_pilot, venv активировать не обязательно):
    venv\\Scripts\\python.exe build_release.py
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
APP = HERE / "tradepilot.py"
INI = HERE / "tradepilot.ini"
RELEASE_ROOT = HERE / "release"


def read_version() -> str:
    m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', APP.read_text(encoding="utf-8"))
    if not m:
        sys.exit("APP_VERSION не найдена в tradepilot.py")
    return m.group(1)


def ensure_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
        return
    except ImportError:
        pass
    print("Ставлю pyinstaller...")
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "pyinstaller", "-q"])


def build() -> Path:
    print("Сборка exe (может занять пару минут)...")
    subprocess.check_call([
        sys.executable, "-m", "PyInstaller",
        "--onedir", "--noconsole", "--name", "TradePilot",
        # DLL/зависимости — в подпапку _internal, рядом только exe
        "--contents-directory", "_internal",
        "--icon", str(HERE / "tradepilot.ico"),
        # try/except вокруг import MetaTrader5 прячет его от анализа
        # PyInstaller — включаем принудительно (+numpy, его зависимость).
        "--hidden-import", "MetaTrader5",
        "--collect-all", "MetaTrader5",
        "--hidden-import", "numpy",
        "--distpath", str(HERE / "dist"),
        "--workpath", str(HERE / "build"),
        "--specpath", str(HERE),
        str(APP),
    ])
    appdir = HERE / "dist" / "TradePilot"
    if not (appdir / "TradePilot.exe").exists():
        sys.exit("Сборка не дала dist/TradePilot/TradePilot.exe — см. лог")
    return appdir


def main() -> None:
    version = read_version()
    print(f"TradePilot v{version}")
    ensure_pyinstaller()
    appdir = build()

    out = RELEASE_ROOT / f"TradePilot_v{version}"
    # onedir копируем целиком, старую релизную папку сносим (иначе в ней
    # остались бы файлы прошлых версий библиотек)
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(appdir, out)
    # ini перезаписывается всегда: релиз = свежий эталон настроек.
    # (Локальные правки ini в релизной папке при пересборке будут затёрты.)
    if INI.exists():
        shutil.copy2(INI, out / "tradepilot.ini")
    else:
        print("  ВНИМАНИЕ: tradepilot.ini не найден рядом со скриптом")
    # иконка окна: exe несёт свою в ресурсах, но setWindowIcon грузит файл
    ico = HERE / "tradepilot.ico"
    if ico.exists():
        shutil.copy2(ico, out / "tradepilot.ico")
    # README — всегда свежий
    readme = HERE / "README.md"
    if readme.exists():
        shutil.copy2(readme, out / "README.md")
    else:
        print("  ВНИМАНИЕ: README.md не найден рядом со скриптом")

    # уборка
    for p in (HERE / "build", HERE / "dist"):
        shutil.rmtree(p, ignore_errors=True)
    (HERE / "TradePilot.spec").unlink(missing_ok=True)

    print(f"\nГотово: {out}")
    print("Раздавать: ZIP всей папки (exe + _internal + ini). "
          "Запуск: TradePilot.exe. Python не нужен.")


if __name__ == "__main__":
    main()
