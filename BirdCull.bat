@echo off
chcp 65001 >nul
rem 把照片文件夹拖到这个文件上即可：分析 -> 分组 -> 打开确认页面
rem 也可以在命令行用: BirdCull.bat "D:\照片\某次拍摄" --keep 0.3
if "%~1"=="" (
  echo 用法: 把照片文件夹拖到 BirdCull.bat 上
  pause
  exit /b 1
)
set "HERE=%~dp0"
set "PYTHONPATH=%HERE%"
"%HERE%.venv\Scripts\python.exe" -m birdcull scan %*
pause
