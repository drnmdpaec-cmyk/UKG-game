@echo off
REM Launch Pip's Magic Classroom with Python 3.13.
REM (3.13 has working opencv-python + mediapipe; the 3.11 env does not.)
cd /d "%~dp0"
py -3.13 run.py %*
if errorlevel 1 pause
