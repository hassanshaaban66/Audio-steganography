@echo off
REM Build a standalone Windows program (no Python needed on the target PC)
REM onedir build: fewer antivirus false positives than onefile
python -m pip install pyinstaller
python -m PyInstaller --onedir --noconfirm --name DSSS_Stego ^
    --exclude-module numpy --exclude-module matplotlib --exclude-module scipy ^
    app.py
if not exist dist\DSSS_Stego\samples mkdir dist\DSSS_Stego\samples
copy /Y samples\clean_music.wav dist\DSSS_Stego\samples\ >nul
echo.
echo Done: dist\DSSS_Stego\DSSS_Stego.exe
echo Send the WHOLE folder dist\DSSS_Stego as a zip.
pause