# ip-calc 命令行版

Python 3.14+ 交互式 IPv4/IPv6 地址计算器，支持单条查询、批量处理和集合表达式。
本目录是独立的 Python 项目；以下命令均在 `cli/` 下运行。

## 运行

```powershell
uv sync
uv run ip-calc
```

也可使用 `uv run python -m ip_calc`。业务规则与使用示例见 [使用说明](../docs/guide.md)。

## 开发检查

```powershell
uv sync --group dev
uv run python -m unittest discover -s tests
ruff check src tests
ruff format --check src tests
ty check src
```

跨版本测试保留在仓库根目录的 `tests/`，运行方式见 [项目 README](../README.md#开发检查)。

## Windows 单文件打包

```powershell
./packaging/build.ps1
```

脚本会切换到本目录，再执行：

```powershell
uv run pyinstaller --clean --noconfirm --distpath dist --workpath build packaging/ip_calc.spec
```

产物为 `dist/ip-calc.exe`，保留控制台窗口，无需安装 Python 即可运行。
打包图标使用仓库共用的 `../assets/ip_calc.ico`。
