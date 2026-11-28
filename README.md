# 超级IP地址计算器

**简体中文** · **[English README →](README.en.md)**

**地址清单，不必先统一格式。**

IP Calculator Supreme · 把复杂的地址计算，装进一份 HTML。

IP、CIDR、掩码、反掩码、起止范围，**IPv4 与 IPv6 混合粘贴，直接批量查询和集合运算**。无需先把每行转成同一种写法，也不用按地址族拆成两份清单。查网段、合并地址、找交集、扣除已占用范围，打开浏览器就能完成，所有计算都在本地进行。

**完全离线 · 无需安装 · 数据不上传 · 中文 / English**

**[在线体验 · 中文](https://stevenmodin.github.io/ip-calc-supreme/)** · **[Try in English](https://stevenmodin.github.io/ip-calc-supreme/ip-calc.en.html)** · [下载离线版](https://github.com/StevenModin/ip-calc-supreme/releases)

[开始使用](#开始使用) · [看看它能做什么](#不止查一个网段) · [动手试试](#一分钟试出不同) · [开发与构建](#开发与构建)

![功能示意：从地址查询、批量处理到集合表达式，均在一个离线 HTML 中完成](assets/readme-overview.svg)

*上图为功能示意，非界面截图。*

## 开始使用

直接打开 **[中文在线版](https://stevenmodin.github.io/ip-calc-supreme/)** 或 **[English](https://stevenmodin.github.io/ip-calc-supreme/ip-calc.en.html)** 即可体验。在线版与离线版使用相同的构建产物；在线访问需要加载页面，地址计算仍在本地浏览器进行。

需要断网使用或随身携带：

1. 在仓库的 [Releases 页面](https://github.com/StevenModin/ip-calc-supreme/releases) 下载对应语言的 HTML 附件。
2. 用现代浏览器打开，直接双击即可。
3. 粘贴地址，开始计算。也可以把这个文件复制到另一台电脑继续使用。

| 发布文件 | 页面语言 |
| --- | --- |
| `ip-calc.zh-CN.html` | 中文 · 超级IP地址计算器 |
| `ip-calc.en.html` | English · IP Calculator Supreme |

**每个文件都包含完整的程序与样式。** 使用时不需要联网、Python、Node.js 或本地服务器，也没有 CDN、在线字体等外部依赖。选择一个语言文件即可，无需同时下载两个。

如果 Releases 尚无发布版本，可以按下方步骤从源码构建。请打开构建产物，而不是直接双击源码中的 `web/index.html`。

## 不止查一个网段

### 地址不规整，也能算清楚

除了 IP、CIDR、掩码与反掩码，还可以直接输入一个包含首尾地址的范围，例如 `10.1.1.2-10.1.1.5`。

工具会同时给出两种答案，帮你区分“覆盖它”和“恰好就是它”：

| 你想知道的事 | 这个例子的结果 |
| --- | --- |
| 用一个网段把它包住 | `10.1.1.0/29`，但会额外包含 `.0`、`.1`、`.6`、`.7` |
| 用最少的 CIDR 精确表示它 | `10.1.1.2/31` + `10.1.1.4/31`，恰好覆盖这 4 个地址 |

这对整理访问规则、核对网段范围尤其有用。结果中的覆盖网段与精确拆分网段还可以直接点击，继续查询。

### 多种格式，一份清单，直接开算

拿到的地址清单，有的是单个 IP，有的是网段，还有的是掩码或起止范围？不用先逐条转换成 CIDR。**单条查询支持的地址格式，批量处理也支持，而且可以混用。**

把下面整段复制到「批量处理」，选择「逐条查询」或「并集」即可试用：

```text
# IP、CIDR、掩码、反掩码、完整范围与末段简写
10.1.1.1
10.1.2.0/24
10.1.3.1 255.255.255.0
10.1.4.1 0.0.0.255 inv
10.1.5.2-10.1.5.12
10.1.6.2-12
2001:db8::/64
2001:db8::1-2001:db8::ffff
```

每行一条，支持空行和 `#` 注释。IPv4 和 IPv6 可出现在同一份清单中，运算时分别处理；交集、差集的 A、B 输入区和定义集合的地址列表，也使用相同的输入规则。

**少一步格式整理，多一步直接处理。** 查询时保留顺序和重复项，错误行标明原因；做集合运算时再按地址含义合并与比较，无需提前去重。

混合格式的清单既可以逐行粘贴，也可以通过 TXT 导入。同一套输入方式，直接完成：

| 操作 | 适合解决的问题 |
| --- | --- |
| 逐条查询 | 检查一批地址；保留顺序、重复项与错误行，便于对照原清单 |
| 并集 | 将重复、重叠和相邻的地址合并为连续区间 |
| 交集 | 找出两份清单共同包含的地址 |
| 差集 | 从地址池中扣除另一份清单，找出剩余范围 |

无效输入会标明行号与原因；批量差集跳过无效输入前会请求确认。

> 批量差集默认计算 A − B；当 A 是 B 的非空真子集时，会自动改算 B − A，并在结果中说明实际方向。需要严格控制方向时，使用集合表达式。

### 给地址起名字，让计算变成表达式

将常用地址清单保存为 `office`、`vpn`、`blocked` 等集合，就可以组合计算：

```text
(office v vpn) - blocked
```

先合并办公网与 VPN 地址，再排除封禁地址。表达式支持并集 `v`、交集 `^`、差集 `-` 和括号，输入集合名时可按 **Tab 补全**，计算结果也能命名保存，继续参与下一次运算。

集合运算按地址区间计算，不逐个枚举 IP；IPv6 的巨大地址空间也不必展开成地址清单。数量使用 `BigInt` 精确计算，避免普通浮点数的整数精度限制。

### 算完之后，接得上你的工作流

- **按需复制**：复制单条查询的某个字段，或点击表头选择一列、多列，再复制到表格软件。
- **表格可调整**：拖动列边界调整宽度，双击恢复；也支持方向键调整。
- **CSV 交接**：下载带 UTF-8 BOM 的 CSV，附带运行汇总；也能将本工具导出的 CSV 导入为集合。
- **预览与导出分开**：页面预览最多 200 条记录，复制和导出包含全部结果。
- **离线剪贴板兜底**：浏览器不允许直接复制时，会显示文本框供手动复制。

## 一分钟试出不同

下面的输入可直接复制到对应工作区。点击展开查看操作与预期结果。

<details>
<summary><strong>① 单条查询：一个不对齐的范围，如何精确变成 CIDR？</strong></summary>

在「单条查询」输入：

```text
10.1.1.2-10.1.1.5
```

你会看到总数为 `4`，最小覆盖网段为 `10.1.1.0/29`，精确拆分为 `10.1.1.2/31` 和 `10.1.1.4/31`。点击其中一个网段继续查询，再用「返回上一条」回到原范围。

</details>

<details>
<summary><strong>② 批量差集：从 /24 地址池中扣除已占用的 /25</strong></summary>

在「批量处理」选择「差集」，分别填写：

**A 集合：**

```text
10.0.0.0/24
```

**B 集合：**

```text
10.0.0.0/25
```

结果是 `10.0.0.128/25`，共 128 个地址。集合运算包含网络地址和广播地址，结果数量表示区间中的全部地址。

</details>

<details>
<summary><strong>③ 集合表达式：先合并，再排除</strong></summary>

在「集合运算」依次保存三份集合：

| 集合名 | 地址列表 |
| --- | --- |
| `office` | `10.0.0.0/25` |
| `vpn` | `10.0.0.128/25` |
| `blocked` | `10.0.0.64/26` |

输入并计算：

```text
(office v vpn) - blocked
```

结果是两个精确区间：`10.0.0.0-10.0.0.63` 与 `10.0.0.128-10.0.0.255`，共 192 个地址。可以为结果命名保存，再参与其他表达式。

运算符两侧需要空格。优先级为括号 > `^` > `-` > `v`，表达式差集始终按左减右。

</details>

## 使用前了解这几件事

- **本地会话**：保存的集合、查询历史和列宽仅保留在当前页面会话；刷新或关闭前，请导出需要保留的结果。集合名称支持英文字母、数字与下划线，须以字母或下划线开头，`v` 为保留运算符。
- **两种语言，一套 CSV 协议**：页面标题与提示随语言变化，CSV 表头仍保留原有中文字段，方便中英文版本与 Python CLI 互通；说明和汇总文本会本地化。
- **地址计算不等于网络探测**：“约定网关”是按地址规则计算的参考值；工具不会探测真实网关、在线设备或地址占用情况。
- **输入边界**：范围包含首尾，IPv6 不支持 zone ID；IPv4 掩码和反掩码必须连续，不支持非连续 ACL 通配掩码。
- **浏览器与表格软件**：使用支持 ES2022 与 `BigInt` 的现代浏览器。CSV 中的超长整数在表格软件里应按文本导入，避免自动转换导致精度丢失。

## 开发与构建

Web 使用原生 HTML、CSS、JavaScript 模块及项目本地 Vite+，开发时不需要全局安装工具。推荐 Node.js 24.15+，具体版本见 [web/.node-version](web/.node-version)。

在仓库根目录运行：

```powershell
cd web
npm ci
npm run dev
```

英文开发预览：`npm run dev -- --mode en`。

```powershell
npm run check   # 格式与静态检查
npm test        # 计算、交互、翻译与离线产物测试
npm run build   # 一次生成中英文两个独立 HTML
```

构建后 `web/dist/` 仅包含两个发布 HTML。JS/CSS 全部内联，HTML 与资源进一步压缩，不使用运行时解压或 `eval`。每个 HTML 均内嵌项目许可证全文与版权声明，便于独立分发。模块划分、翻译维护和构建细节见 [Web 开发说明](web/README.md)。

### 开发检查

除了 Web 测试，仓库还保留 Python/Web 的计算对照测试，覆盖 IPv4、IPv6、无效地址及随机集合运算。以下命令在仓库根目录运行，需要 Node.js 与 `uv`：

```powershell
uv sync --project cli --group dev
uv run --project cli python -m unittest discover -s tests
uv run --project cli python -m unittest discover -s cli/tests
ruff check cli/src cli/tests tests
ruff format --check cli/src cli/tests tests
ty check --project cli
```

`ruff`、`ty` 使用通过 `uv tool` 安装的命令。产物测试在 JSDOM 的 `file://` 环境执行两个语言的压缩 HTML，检查交互、输入框样式、CSV 导入导出及外部资源请求；这不等同于完整的浏览器兼容性测试。

### 发布

[GitHub Actions](.github/workflows/web.yml) 在相关推送和 PR 中执行 Web 检查、测试、双语言构建与 Python/Web 对照验证。推送 `web-v*` 标签（如 `web-v0.1.0`）会在验证通过后创建 Release，附件只有两个 HTML；默认分支验证通过后自动部署 GitHub Pages，根地址默认中文，`ip-calc.en.html` 为英文。手动触发默认分支的 workflow 也会部署 Pages，不会创建 Release。

发布操作见 [Web 发布说明](web/README.md#github-自动化)。构建产物不提交到源码仓库，GitHub Release 不打包或上传 CLI EXE、wheel。

## 也提供 Python CLI

喜欢终端工作流，可以使用独立的 Python 3.14+ 命令行版本：

```powershell
uv sync --project cli
uv run --project cli ip-calc
```

支持交互查询、批量处理与集合表达式，也可自行打包 Windows EXE。详见 [CLI README](cli/README.md) 和 [完整使用说明](docs/guide.md)。

## 仓库结构

```text
web/       离线 Web 源码、测试与双语言单文件构建
cli/       Python CLI 与参考实现
tests/     Python/Web 计算对照测试
assets/    图标与 README 配图
docs/      使用说明与开发文档
```

## 许可证

Copyright 2026 StevenModin。项目采用 [Apache License 2.0](LICENSE)，版权声明见 [NOTICE](NOTICE)。第三方依赖保留各自的许可证。
