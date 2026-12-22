@echo off
rem Starts the 3D site on this computer and opens it in the browser. Close this window to stop it.
cd /d "%~dp0web"
if not exist node_modules call npm install
call npm run dev -- --open
pause
