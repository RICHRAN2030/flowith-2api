@echo off
chcp 936 >nul 2>&1
title flowith-2api
powershell -ExecutionPolicy Bypass -File "%~dp0start.ps1"
pause
