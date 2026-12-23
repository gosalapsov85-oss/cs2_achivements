@echo off
chcp 866 >nul
cd /d "%~dp0"
title CS2 Grind
if not exist .venv\Scripts\python.exe (
  echo Первый запуск: ставлю всё нужное, это займёт пару минут...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist .venv\Scripts\python.exe (
  echo Не найден Python. Установите его с python.org и отметьте "Add python.exe to PATH".
  pause
  exit /b 1
)
fc /b requirements.txt .venv\installed.txt >nul 2>nul
if errorlevel 1 (
  echo Устанавливаю библиотеки...
  .venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
  if errorlevel 1 (
    echo Не получилось установить библиотеки. Проверьте интернет и запустите ещё раз.
    pause
    exit /b 1
  )
  copy /y requirements.txt .venv\installed.txt >nul
)
echo Работает. Меню: F8. Это окно не закрывайте, его можно свернуть.
.venv\Scripts\python.exe main.py %*
if errorlevel 1 pause
