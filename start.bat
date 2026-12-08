@echo off
echo Starting MySQL...
start "" "E:\xampp\xampp-control.exe"
timeout /t 3 /nobreak > nul

echo Starting KnowledgeHub website...
cd /d "C:\Users\USER\OneDrive\Desktop\library Management System\KnowledgeHub"
python app.py
pause