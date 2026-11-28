# ip-calc 离线 Web 版

开发源码采用原生 HTML、CSS 和 JavaScript 模块；通过 Vite+ 构建成可直接双击打开的单文件 HTML。
发布文件不依赖 Python、开发服务器或网络。业务规则见 [使用说明](../docs/guide.md)。

## 开发

需要 Node.js 24.15+（推荐，版本见 `.node-version`）与 npm。以下命令均在 `web/` 下运行：

```powershell
npm ci
npm run dev
```

打开终端显示的本地地址，修改源码后由开发服务器更新页面。源码 `index.html` 使用 ES 模块，应通过开发服务访问。
所有工具均安装在项目本地，不需要全局安装 Vite+、Scoop 或压缩工具。

## 模块边界

```text
index.html            完整页面结构
src/styles.css        全部样式，保留一个文件
src/main.js           页面初始化
src/i18n.js           翻译查找、模板插值与静态页面本地化
src/locales/          集中维护翻译（中文原文为键，英文为值）
src/ip.js             地址解析、格式化、CIDR 和区间算法
src/operations.js     批量输入、集合运算、表达式和补全匹配
src/csv.js            CSV 导入、序列化和安全转义
src/ui.js             公共 DOM、剪贴板、文件读取与结果表格
src/single.js         单条查询、显示模式与查询历史
src/batch.js          批量处理界面
src/sets.js           集合运算与表达式交互
vite.config.js        开发、构建、测试、检查和格式化配置
scripts/single-file.mjs  单文件产物的压缩与校验
```

计算模块不依赖 DOM；单条、批量和集合运算各自管理状态。HTML 和样式不进一步拆碎。

## 检查与测试

```powershell
npm run check
npm test
```

`check` 通过 Oxfmt 和 Oxlint 检查格式与代码；`npm run format` 自动格式化。
Vitest 测试覆盖计算规则、CSV、查询历史、表格列选择与列宽、表达式补全及导出。
产物测试实际执行压缩后的 HTML，在 `file://` 上下文验证三个工作区，不允许外部资源请求。
Python/Web 的随机计算对照测试位于仓库根目录 `tests/`，运行方式见 [项目 README](../README.md#开发检查)。

## 单文件发布

```powershell
npm run build
```

产物仅为 `dist/ip-calc.zh-CN.html` 和 `dist/ip-calc.en.html`，可直接双击打开并复制给其他用户。
也可从仓库根目录运行 `./web/build_release.ps1`，调用同一个构建命令。

一次构建依次生成中文和英文，每次只引入该语言字典；第一轮清理旧产物，第二轮保留中文文件。英文开发预览可运行 `npm run dev -- --mode en`（默认中文）。

内部结果字段和 CSV 表头始终使用原有中文协议，包括 `起始IP`、`终止IP`、`说明`；页面列标题单独翻译。CSV 说明、汇总和错误文本随语言变化，地址及表头保持兼容，两种语言导出的 CSV 均可互相导入并与 Python 互通。表达式名称与 `v`、`^`、`-` 运算符不翻译。新增界面文字时使用 `t()` 或带插值的标记模板，并在 `src/locales/en.js` 添加对应翻译；完整性测试检查静态 HTML、消息和插值占位符。

构建流程：Vite+ 打包模块、压缩 JS/CSS → `vite-plugin-singlefile` 内联资源 → HTML/CSS/JS 深度压缩 → 逐语言验证只有一个 HTML 和一个可执行内联脚本，最后仅保留两个发布文件。
构建目标为支持 `BigInt` 的 ES2022 现代浏览器，不输出源码映射；不使用运行时解压或 `eval`。
升级 Vite+ 时，同步更新 `package.json` 中的 Vite 核心别名和 Vitest override，保持与该版本内置工具一致。

## GitHub 自动化

[Web workflow](../.github/workflows/web.yml) 在相关推送和 PR 中执行检查、Web 测试、跨版本对照测试及构建，随后上传 `ip-calc-web` artifact。
推送 `web-v*` 版本标签（例如 `web-v0.1.0`）会在检查通过后创建 GitHub Release，并仅附加两个语言版本的 HTML。
也可在 Actions 页面手动触发构建；本地无需提交 `dist/` 或 `node_modules/`。

发布操作：先运行 `npm run check`、`npm test`、`npm run build` 和根目录的 Python/Web 对照测试，审核并提交源码与 workflow 后，再运行 `git tag web-v0.1.0`、`git push origin web-v0.1.0`（替换成实际版本）。标签 CI 全部通过后创建 Release，仅上传两个 HTML，不构建或上传 CLI EXE、wheel。GitHub 自动提供的源码压缩包保留。手动触发默认分支的 workflow 会构建并部署 Pages，不创建 Release。

## GitHub Pages 在线体验

- 中文：https://stevenmodin.github.io/ip-calc-supreme/
- 英文：https://stevenmodin.github.io/ip-calc-supreme/ip-calc.en.html

仓库 Pages 的发布源设为 GitHub Actions。默认分支的推送或手动触发在检查通过后，复用 `ip-calc-web` 构建 artifact 部署 Pages。部署暂存目录额外复制中文产物为 `index.html`，作为站点默认入口；`web/dist/` 和 Release 附件仍仅有两个语言文件。其他分支、PR 和版本标签不会部署 Pages。

在线版提供与离线版相同的功能，首次加载页面需要网络，计算在浏览器内进行。未实现离线缓存，断网使用请下载 Release HTML。

## 许可证

项目采用 [Apache-2.0](../LICENSE)，声明见 [NOTICE](../NOTICE)。构建在压缩完成后将两份文件全文写入每个 HTML 注释，保证独立分发时保留许可证。Release 附件仍为两个 HTML，无需额外文件。
