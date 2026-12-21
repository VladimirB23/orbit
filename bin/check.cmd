@echo off
rem Every check of the project in one command: see bin\check.py.
uv run --quiet --project "%~dp0..\backend" python "%~dp0check.py" %*
