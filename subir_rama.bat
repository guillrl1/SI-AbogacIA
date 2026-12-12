@echo off
rem Sube SOLO la rama manu/revision-12-12 a GitHub (nunca main, dev ni version-actual).
rem Usa tus credenciales de Git en Windows. Si no tienes permiso de escritura en guillrl1/SI-AbogacIA,
rem pide a Guillermo que te anada como colaborador o haz un fork y cambia el remoto.
cd /d "%~dp0"
for /f %%b in ('git branch --show-current') do set RAMA=%%b
if not "%RAMA%"=="manu/revision-12-12" (
  echo Estas en la rama %RAMA%. Esto solo sube manu/revision-12-12.
  pause & exit /b 1
)
echo Rama: %RAMA%
echo Commits que se van a subir:
git log --oneline origin/claude/keen-edison-n2xtbf..HEAD
echo.
git status --short | findstr /v "^??" && echo AVISO: hay cambios sin commit; no se suben.
echo.
set /p OK=Subir a origin? (s/n): 
if /i not "%OK%"=="s" exit /b 0
git push -u origin manu/revision-12-12
pause
