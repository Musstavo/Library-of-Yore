@echo off
REM One click for a whole release. Double-click it, and the release folder gets:
REM   LibraryOfYore.exe                       portable app
REM   LibraryOfYore_Setup.exe                 installer (needs Inno Setup 6)
REM   Library.of.Yore.Browser.Extension.zip   browser extension
REM   SHA256.txt                              checksums for the release notes
call "%~dp0build.bat" --release
