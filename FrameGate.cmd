@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0"
if "%~1"=="" (
  node framegate.mjs --demo
) else (
  node framegate.mjs kv-loop-1080p %*
)
set "result=%errorlevel%"
popd
pause
exit /b %result%
