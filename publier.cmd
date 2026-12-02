@echo off
rem Publie la version de src\optixplus\version.py depuis ce poste (voir tools\publier.ps1).
rem Option : -Verifier (controles, tests et construction, sans etiquette ni publication)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\publier.ps1" %*
exit /b %ERRORLEVEL%
