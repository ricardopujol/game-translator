@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe uv sync
start "" .venv\Scripts\pythonw.exe -m gametranslator.app
