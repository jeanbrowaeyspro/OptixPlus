@echo off
rem Publie la version de ce depot depuis la branche essai (essai X.Y.n ou livraison X.Y), selon publication.json.
rem Script commun : skill publication-versions du depot claude-plugins. Option : -Verifier
set "PUBLIER=%USERPROFILE%\Documents\+LOGICIELS\claude-plugins\plugins\publication-versions\skills\publication-versions\scripts\Publier.ps1"
if not exist "%PUBLIER%" (
    echo Script commun absent : %PUBLIER%
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%PUBLIER%" -Racine "%~dp0." %*
exit /b %ERRORLEVEL%
