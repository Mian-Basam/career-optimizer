@echo off
cd /d "%~dp0"
where python >nul 2>nul && (python server.py & goto :eof)
where py >nul 2>nul && (py -3 server.py & goto :eof)
echo Python 3 is not installed. Get it from https://www.python.org/downloads/ (tick "Add Python to PATH").
pause
