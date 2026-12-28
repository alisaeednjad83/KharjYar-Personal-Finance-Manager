KHARJYAR - PORTABLE WINDOWS APP
================================

1) Copy the complete KharjYar folder to a Windows computer.
2) Double-click KharjYar.exe.
3) Your default browser opens the app automatically.
4) Keep the small app process running while using KharjYar.
   Close the app window/console from Task Manager or use the app process
   exit method provided with the distributed build.

DATA LOCATION
-------------
Your database is stored in:
%LOCALAPPDATA%\KharjYar\database.db

This keeps your data separate from program files and protects it during
application updates. Back up this folder regularly.

IMPORTANT
---------
This is a local single-computer application. It does not sync data between
different computers. The complete dist\KharjYar folder must be copied;
do not copy only KharjYar.exe.

The Windows executable must be built on Windows using build_windows.bat.
