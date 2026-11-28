<#
.SYNOPSIS
打包单文件控制台 EXE。
.DESCRIPTION
从任意目录运行本脚本即可；入口为 cli/src/ip_calc/__main__.py，构建配置见同目录的 ip_calc.spec。
产物为 cli/dist/ip-calc.exe，可独立运行，无需安装 Python，保留控制台窗口。
#>

$ErrorActionPreference = 'Stop'

$projectDir = Split-Path $PSScriptRoot -Parent
Push-Location $projectDir
try {
    uv run pyinstaller --clean --noconfirm --distpath dist --workpath build packaging/ip_calc.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller 打包失败，退出码 $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}
