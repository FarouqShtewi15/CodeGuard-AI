@echo off
rem One-click launcher for CodeGuard AI (installs on first run, then starts everything).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
if errorlevel 1 pause
