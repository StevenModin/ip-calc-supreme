<#
.SYNOPSIS
构建可独立分发的压缩单文件 HTML。
.DESCRIPTION
需要 Node.js 与 npm；先在 web/ 运行 npm ci。
脚本从任意工作目录调用项目本地 Vite+，生成 web/dist/ip-calc.zh-CN.html 与 web/dist/ip-calc.en.html。
#>

$ErrorActionPreference = 'Stop'

Push-Location $PSScriptRoot
try {
    & npm run build
    if ($LASTEXITCODE -ne 0) {
        throw "Web 构建失败，退出码 $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}
