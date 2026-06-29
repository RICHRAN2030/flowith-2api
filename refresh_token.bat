@echo off
chcp 936 >nul 2>&1
title Refresh flowith Token
powershell -ExecutionPolicy Bypass -File "%~dp0refresh_token.ps1"
pause
