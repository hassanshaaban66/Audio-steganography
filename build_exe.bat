@echo off
REM Build standalone Windows programs (no Python needed on the target PC)
REM onedir build: fewer antivirus false positives than onefile
REM   dist\DSSS_Stego        -> Milestone 1 program (app.py)
REM   dist\DSSS_Stego_Final  -> final project program (final_app.py)
python -m pip install pyinstaller

REM ---------- Milestone 1
python -m PyInstaller --onedir --noconfirm --name DSSS_Stego ^
    --exclude-module numpy --exclude-module matplotlib --exclude-module scipy ^
    app.py
if not exist dist\DSSS_Stego\samples mkdir dist\DSSS_Stego\samples
copy /Y samples\clean_music.wav dist\DSSS_Stego\samples\ >nul

REM ---------- Final project
python -m PyInstaller --onedir --noconfirm --name DSSS_Stego_Final ^
    --exclude-module numpy --exclude-module matplotlib --exclude-module scipy ^
    final_app.py
if not exist dist\DSSS_Stego_Final\samples mkdir dist\DSSS_Stego_Final\samples
copy /Y samples\song_100s.wav dist\DSSS_Stego_Final\samples\ >nul
if exist ffmpeg.exe copy /Y ffmpeg.exe dist\DSSS_Stego_Final\ >nul
if exist ffmpeg.exe (echo ffmpeg.exe copied: the MP3 test will work.) else (echo NOTE: put ffmpeg.exe in this folder and build again to include the MP3 test.)

echo.
echo Done: dist\DSSS_Stego\DSSS_Stego.exe              (Milestone 1)
echo       dist\DSSS_Stego_Final\DSSS_Stego_Final.exe  (final project)
echo Send the WHOLE folder as a zip.
pause
