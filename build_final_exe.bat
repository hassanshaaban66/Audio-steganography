@echo off
REM Final project: build a standalone Windows program (no Python needed on the target PC)
REM onedir build: fewer antivirus false positives than onefile
python -m pip install pyinstaller
python -m PyInstaller --onedir --noconfirm --name DSSS_Stego_Final ^
    --exclude-module numpy --exclude-module matplotlib --exclude-module scipy ^
    final_app.py
if not exist dist\DSSS_Stego_Final\samples mkdir dist\DSSS_Stego_Final\samples
copy /Y samples\song_100s.wav dist\DSSS_Stego_Final\samples\ >nul
if exist ffmpeg.exe copy /Y ffmpeg.exe dist\DSSS_Stego_Final\ >nul
if exist ffmpeg.exe (echo ffmpeg.exe copied: the MP3 test will work.) else (echo NOTE: put ffmpeg.exe in this folder and build again to include the MP3 test.)
echo.
echo Done: dist\DSSS_Stego_Final\DSSS_Stego_Final.exe
echo Send the WHOLE folder dist\DSSS_Stego_Final as a zip.
pause
