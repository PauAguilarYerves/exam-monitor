@echo off
REM Instala el agente como tarea programada en Windows
REM Ejecutar como Administrador

set AGENT_DIR=%~dp0
set AGENT_SCRIPT=%AGENT_DIR%agent.py
set TASK_NAME=ExamMonitorAgent

pip install requests --quiet

schtasks /create /tn "%TASK_NAME%" /tr "pythonw.exe \"%AGENT_SCRIPT%\"" /sc ONLOGON /ru "%USERNAME%" /rl HIGHEST /f

schtasks /run /tn "%TASK_NAME%"

echo Agente instalado y corriendo.
echo Para parar: schtasks /end /tn "%TASK_NAME%"
echo Para eliminar: schtasks /delete /tn "%TASK_NAME%" /f
pause
