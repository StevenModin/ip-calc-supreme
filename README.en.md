# IP Calculator Supreme

**English** · **[简体中文](README.md)**

**One address list. Mixed formats. Ready to calculate.**

A complete IP address workspace, in a single HTML file.

Paste IPs, CIDRs, netmasks, wildcard masks, and address ranges into the same list. **Mix IPv4 and IPv6, then query, merge, intersect, or subtract directly.** No need to convert every entry to CIDR or separate address families first. IP Calculator Supreme handles the calculations locally in your browser.

**Works offline · No installation · Your address data stays local · English / 中文**

**[Try it in English](https://stevenmodin.github.io/ip-calc-supreme/ip-calc.en.html)** · [中文在线体验](https://stevenmodin.github.io/ip-calc-supreme/) · **[Download the offline version](https://github.com/StevenModin/ip-calc-supreme/releases)**

[Get started](#get-started) · [What makes it useful](#more-than-a-subnet-lookup) · [Try the examples](#see-it-in-a-minute) · [Development](#development-and-builds)

![Three workspaces in one offline HTML file: single queries, batch processing, and reusable set expressions](assets/readme-overview.en.svg)

*Feature illustration, not a screenshot.*

## Get started

Open the **[English web app](https://stevenmodin.github.io/ip-calc-supreme/ip-calc.en.html)** to try it. The hosted and offline versions use the same builds. Loading the hosted page requires a connection; calculations run in your browser.

To use it offline or keep a portable copy:

1. Download an HTML attachment from the repository's [Releases page](https://github.com/StevenModin/ip-calc-supreme/releases).
2. Open it in a modern browser. Double-clicking the file is enough.
3. Paste an address and start calculating. Copy the file to another computer whenever you need it.

| File | Interface language |
| --- | --- |
| `ip-calc.en.html` | English · IP Calculator Supreme |
| `ip-calc.zh-CN.html` | Simplified Chinese · 超级IP地址计算器 |

**Each HTML file contains the complete app and its styles.** No network, Python, Node.js, or local server is required to use the downloaded version. There are no external CDNs or web fonts. You only need the file for your preferred language.

If no release is available yet, build from source using the instructions below. Open the built HTML file rather than double-clicking the source `web/index.html`.

## More than a subnet lookup

### Turn any range into exact CIDRs

Enter an IP address, CIDR, IPv4 netmask or wildcard mask, or an inclusive address range such as `10.1.1.2-10.1.1.5`.

The app gives you two distinct answers:

| What you need | Result for this range |
| --- | --- |
| One CIDR that covers the entire range | `10.1.1.0/29`, which also includes `.0`, `.1`, `.6`, and `.7` |
| The fewest CIDRs that cover exactly the original range | `10.1.1.2/31` + `10.1.1.4/31`, containing exactly those four addresses |

That distinction matters when reviewing access rules or checking subnet boundaries. Click a covering or contained CIDR in the results to query it, then return to your previous query.

### Mixed input, without the cleanup step

Real address lists do not always arrive in one format. Some entries are individual IPs, others use CIDR, masks, or start–end ranges. **The formats accepted by single queries also work in batch processing, mixed together in the same list.**

Paste this entire example into **Batch processing**, then select **Query each** or **Union**:

```text
# IPs, CIDRs, masks, wildcard masks, full ranges, and shorthand ranges
10.1.1.1
10.1.2.0/24
10.1.3.1 255.255.255.0
10.1.4.1 0.0.0.255 inv
10.1.5.2-10.1.5.12
10.1.6.2-12
2001:db8::/64
2001:db8::1-2001:db8::ffff
```

Use one entry per line. Blank lines and `#` comments are supported. IPv4 and IPv6 can coexist in the same list and are calculated separately. The A/B inputs for intersection and difference, and address lists for named sets, accept the same formats.

**Spend less time preparing the input.** Queries preserve order and duplicates and report invalid rows. Set operations merge and compare address coverage, so you do not need to deduplicate the list first.

Paste your mixed-format list or import it as TXT. Use the same input workflow for all four operations:

| Operation | Use it to… |
| --- | --- |
| Query each | Check every entry while preserving input order, duplicates, and invalid rows |
| Union | Merge duplicate, overlapping, and adjacent addresses into continuous intervals |
| Intersection | Find addresses shared by two lists |
| Difference | Subtract one list from another to find the remaining addresses |

Invalid input includes a line number and reason. Batch difference asks for confirmation before skipping invalid entries.

> Batch difference normally calculates A − B. If A is a nonempty proper subset of B, it automatically calculates B − A and reports the actual direction. Use a set expression when you need a fixed subtraction direction.

### Name your lists. Reuse your calculations.

Save address lists as sets such as `office`, `vpn`, and `blocked`, then combine them:

```text
(office v vpn) - blocked
```

This merges office and VPN addresses, then excludes blocked addresses. Expressions support union `v`, intersection `^`, difference `-`, and parentheses. Press **Tab to complete set names**, and save an expression result under a new name for the next calculation.

Set operations work on address intervals rather than enumerating individual IPs. Even IPv6 ranges do not need to become huge address lists. Counts use `BigInt` for exact integer arithmetic.

### Take the results with you

- **Copy what you need:** copy an individual query field, or select one or more table headers and copy those columns into a spreadsheet.
- **Adjust the table:** drag column borders to resize, double-click to reset, or use the arrow keys on a focused border.
- **Exchange CSV files:** export UTF-8 CSV with a BOM and run summary, or import this tool's CSV output as a set.
- **Keep the full result:** the table previews up to 200 records; copy and export include every record.
- **Copy offline:** if browser clipboard access is unavailable, a text box lets you copy manually.

## See it in a minute

Copy these examples into the indicated workspace. Expand each section for instructions and expected results.

<details>
<summary><strong>1. Single query: split an unaligned range into exact CIDRs</strong></summary>

In **Single query**, enter:

```text
10.1.1.2-10.1.1.5
```

The total is `4`. The smallest covering CIDR is `10.1.1.0/29`; the exact decomposition is `10.1.1.2/31` and `10.1.1.4/31`. Click a CIDR to query it, then select **Previous query** to return.

</details>

<details>
<summary><strong>2. Batch difference: remove an allocated /25 from a /24 pool</strong></summary>

In **Batch processing**, select **Difference** and fill in the two lists:

**Set A:**

```text
10.0.0.0/24
```

**Set B:**

```text
10.0.0.0/25
```

The result is `10.0.0.128/25`, containing 128 addresses. Set operations include network and broadcast addresses, so counts refer to all addresses in the interval.

</details>

<details>
<summary><strong>3. Set expression: merge first, then exclude</strong></summary>

In **Set operations**, save these three sets:

| Set name | Address list |
| --- | --- |
| `office` | `10.0.0.0/25` |
| `vpn` | `10.0.0.128/25` |
| `blocked` | `10.0.0.64/26` |

Calculate:

```text
(office v vpn) - blocked
```

The result contains two exact intervals: `10.0.0.0-10.0.0.63` and `10.0.0.128-10.0.0.255`, totaling 192 addresses. Give the result a name to reuse it in another expression.

Operators need spaces on both sides. Precedence is parentheses > `^` > `-` > `v`. Expression difference always subtracts right from left.

</details>

## Things to know

- **Session lifetime:** saved sets, query history, and column widths last only for the current page session. Export anything you need before refreshing or closing the page. Set names use ASCII letters, digits, and underscores, start with a letter or underscore, and cannot be `v`.
- **One CSV format across languages:** interface labels are localized, but CSV headers keep the original Chinese field names for compatibility with both web versions and the Python CLI. For example, `起始IP` means start IP, `终止IP` means end IP, and `说明` means notes. Notes and summaries follow the interface language.
- **Address arithmetic, not network discovery:** the conventional gateway is a calculated reference value. The app does not discover your actual gateway, online devices, or address usage.
- **Input boundaries:** ranges include both endpoints. IPv6 zone IDs are unsupported. IPv4 netmasks and wildcard masks must be contiguous; non-contiguous ACL wildcard masks are unsupported.
- **Browsers and spreadsheets:** use a modern browser supporting ES2022 and `BigInt`. Import very large CSV integers as text in spreadsheet software to preserve their precision.

## Development and builds

The web app uses native HTML, CSS, and JavaScript modules with project-local Vite+. No global tool installation is needed. Node.js 24.15+ is recommended; see [web/.node-version](web/.node-version).

From the repository root:

```powershell
cd web
npm ci
npm run dev
```

For the English development preview, run `npm run dev -- --mode en`. The default is Chinese.

```powershell
npm run check   # Formatting and static analysis
npm test        # Calculations, interactions, translations, and offline builds
npm run build   # Build both standalone HTML files
```

The build leaves only the two release HTML files in `web/dist/`. All JavaScript and CSS are inlined and minified, with no runtime decompression or `eval`. Each file also embeds the project's license and copyright notice so it can be distributed on its own. See the [Web development guide](web/README.md) (Chinese) for module boundaries and translation maintenance.

### Calculation checks

Python/Web parity tests cover IPv4, IPv6, invalid addresses, and randomized set operations. From the repository root, with Node.js and `uv` available:

```powershell
uv sync --project cli --group dev
uv run --project cli python -m unittest discover -s tests
uv run --project cli python -m unittest discover -s cli/tests
ruff check cli/src cli/tests tests
ruff format --check cli/src cli/tests tests
ty check --project cli
```

Install `ruff` and `ty` using `uv tool`. Release tests execute both minified language builds in JSDOM under `file://`, checking interactions, input styles, CSV import/export, license preservation, and external resource requests. These checks are not a full browser compatibility test.

### Releases and Pages

[GitHub Actions](.github/workflows/web.yml) runs web checks, tests, both language builds, and Python/Web parity checks for relevant pushes and pull requests. Pushing a `web-v*` tag, such as `web-v0.1.0`, creates a Release after validation, attaching only the two HTML files.

Validated default-branch builds deploy to GitHub Pages, with Chinese at the root and English at `ip-calc.en.html`. A manual workflow run on the default branch also deploys Pages, without creating a Release. The hosted app does not implement offline caching; download a release HTML file for offline use.

Build outputs are not committed. GitHub Releases do not include CLI executables or wheels. See the [publishing guide](web/README.md#github-自动化) (Chinese) for release commands.

## Python CLI

For a terminal workflow, a separate Python 3.14+ CLI provides interactive queries, batch processing, and set expressions:

```powershell
uv sync --project cli
uv run --project cli ip-calc
```

You can also build a Windows executable yourself. See the [CLI README](cli/README.md) (Chinese).

## Repository layout

```text
web/       Offline web source, tests, and bilingual single-file build
cli/       Python CLI and reference implementation
tests/     Python/Web calculation parity tests
assets/    Icons and README illustrations
docs/      Local usage and development documentation (Chinese)
```

## License

Copyright 2026 StevenModin. Licensed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for the project attribution. Third-party dependencies remain subject to their own licenses.
