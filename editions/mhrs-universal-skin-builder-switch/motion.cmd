@echo off
python -B "%~dp0scripts\motion_doctor.py" %*
if errorlevel 1 exit /b 2
python -B "%~dp0scripts\run_motion.py" %*
exit /b %errorlevel%
