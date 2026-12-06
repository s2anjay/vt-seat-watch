@echo off
call C:\Users\sanja\vt-watch\config.cmd
C:\Users\sanja\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe -W ignore C:\Users\sanja\vt-watch\watch.py %* >> C:\Users\sanja\vt-watch\watch.log 2>&1
