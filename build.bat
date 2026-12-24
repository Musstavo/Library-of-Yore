@echo off
echo Building Library of Yore (single-file portable)...
python -m PyInstaller --name LibraryOfYore --onefile --windowed --noconfirm --clean --icon assets\logo.ico --add-data "scrapers;scrapers" --add-data "database;database" --add-data "ui;ui" --add-data "utils;utils" --add-data "assets;assets" --add-data "config.py;." --hidden-import scrapers.novelfire --hidden-import scrapers.novelphoenix --hidden-import scrapers.wuxiaworld --hidden-import scrapers.freewebnovel --hidden-import scrapers.flamecomics --hidden-import scrapers.mangafire --hidden-import utils.chapters --hidden-import utils.matching --hidden-import utils.importing --hidden-import utils.exporting --hidden-import utils.updates --hidden-import ui.import_dialog --hidden-import database.connection --hidden-import database.models --hidden-import database.legacy_mongo --hidden-import startup --hidden-import PyQt6.QtNetwork --hidden-import tinydb --hidden-import pymongo --hidden-import gridfs --hidden-import openpyxl --hidden-import PIL --hidden-import playwright --hidden-import requests --hidden-import bs4 --hidden-import dateutil --hidden-import adblock --hidden-import utils.reading --hidden-import utils.adblock --hidden-import utils.listening --hidden-import ui.reader_window --hidden-import ui.listener --hidden-import ui.speaker_menus --hidden-import utils.story --hidden-import ui.story_window --hidden-import ui.story_worker --hidden-import PyQt6.QtMultimedia --hidden-import PyQt6.QtQml --hidden-import PyQt6.QtQuick --hidden-import PyQt6.QtWebEngineCore --hidden-import PyQt6.QtWebEngineWidgets --exclude-module numpy --exclude-module pandas --exclude-module matplotlib main.py
if errorlevel 1 (
    echo Build failed!
    pause
    exit /b 1
)
echo Build complete! Single portable exe: dist\LibraryOfYore.exe
pause
