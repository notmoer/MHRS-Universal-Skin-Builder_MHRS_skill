@echo off
setlocal
pushd "%~dp0"
python -B scripts\run_pipeline.py %*
set result=%errorlevel%
popd
exit /b %result%
