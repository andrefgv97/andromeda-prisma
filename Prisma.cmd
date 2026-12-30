@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
setlocal DisableDelayedExpansion
set "PRISMA_PROFILE=1"
if not defined PRISMA_HOME set "PRISMA_HOME=%USERPROFILE%\.andromeda-prisma"
set "PROFILE=%PRISMA_HOME%\perfil\5.3"
for %%F in (CONFIG SCRIPTS EXTENSIONS DATAFILES) do (
 if not exist "%PROFILE%\%%F" mkdir "%PROFILE%\%%F"
 if not exist "%PROFILE%\%%F" exit /b 1
 set "BLENDER_USER_%%F=%PROFILE%\%%F"
)
if exist "%~dp0scripts" set "BLENDER_SYSTEM_SCRIPTS=%~dp0scripts"
if exist "%~dp0Runtime\blender.exe" set "BLENDER=%~dp0Runtime\blender.exe"
if exist "%~dp0blender.exe" set "BLENDER=%~dp0blender.exe"
if not defined BLENDER set "BLENDER=%ProgramFiles%\Blender Foundation\Blender 5.3\blender.exe"
if not exist "%BLENDER%" (
 echo Se necesita Blender 5.3.1. Define BLENDER con la ruta de blender.exe.
 pause
 exit /b 1
)
if /I "%~1"=="--check" goto check
if /I "%~x1"==".blend" goto openfile
start "" "%BLENDER%" --disable-autoexec --app-template Andromeda_Prisma
exit /b %errorlevel%
:openfile
start "" "%BLENDER%" --disable-autoexec --app-template Andromeda_Prisma "%~f1"
exit /b %errorlevel%
:check
"%BLENDER%" -b -noaudio --disable-autoexec --app-template Andromeda_Prisma --python-exit-code 17 --python-expr "import bpy; assert hasattr(bpy.context.window_manager, 'prisma'); assert bpy.context.preferences.app_template == 'Andromeda_Prisma'; print('Andromeda Prisma OK', bpy.app.version_string, bpy.context.scene.name)"
exit /b %errorlevel%
