# 仓库读取指南：为什么"子目录打不开、文件树不完整、克隆失败"，以及怎么绕过

本文件面向需要**逐文件、逐行完整阅读**本仓的读者（人或自动审阅器）。它记录 2026-12-03
实测到的三类访问上限与对应的正确取数方式；这些是 GitHub 侧的机制限制，不是仓库缺文件。

## 一分钟结论

| 现象 | 实际原因 | 应对 |
| --- | --- | --- |
| 某些子目录"打不开／只显示一部分" | 有 4 个端点目录各含 1,000 个以上文件；GitHub 网页目录视图与 `GET /contents/{path}` 都硬性截到 **1,000 项**，且 `contents` 不分页 | 用 `git ls-tree` 或 `REPO_FILE_INDEX.csv` 枚举 |
| "完整文件树获取失败" | `GET /git/trees/{sha}?recursive=1` 的响应约 8.7 MB，超过 **7 MB** 上限被截断（返回 `truncated: true` 或半截 JSON） | 不用递归接口；按目录取或读索引 CSV |
| 克隆失败／超时 | 仓库 GitHub 侧约 **366 MB**，完整历史 pack **1.05 GiB**、工作树 **572 MB**、**23,538** 个文件；另有 865 条路径长于 150 字符，Windows 默认 260 字符上限会中断检出 | 用浅克隆 + 无 blob + 稀疏检出，或按文件取 |

## 一、目录项数上限（1,000）

以下 4 个目录的直接子文件数超过 1,000（实测）：

| 目录 | 文件数 |
| --- | ---: |
| `research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp_v2/formal_results/cvrp/endpoints` | 1,800 |
| `research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/results_vrptw_full/endpoints` | 1,344 |
| `research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/results_stage02/endpoints` | 1,104 |
| `research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp_v2/formal_results/vrptw/endpoints` | 1,008 |

`GET /repos/GoodThing001/DynMaskCO/contents/<上述任一目录>` 恰好返回 **1,000** 个条目且不再分页，
这就是"部分子目录无法访问"的直接来源。文件本身都在，只是列表接口截断。

枚举方法（任选其一）：

```bash
# 本地（浅克隆后立即可用，不下载内容）
git ls-tree -r --name-only HEAD research/.../formal_results/cvrp/endpoints

# 纯 HTTP：读仓库根的 REPO_FILE_INDEX.csv，按 top_level 过滤即可拿到全部 23,538 条路径
```

## 二、递归树接口的 7 MB 上限

`https://api.github.com/repos/GoodThing001/DynMaskCO/git/trees/main?recursive=1` 在本仓会返回
约 8.7 MB 的响应并被截断，解析会中途报 `JSONDecodeError`。请改用非递归接口按目录逐层取：

```bash
curl -s "https://api.github.com/repos/GoodThing001/DynMaskCO/git/trees/main"
curl -s "https://api.github.com/repos/GoodThing001/DynMaskCO/git/trees/<子目录 sha>"
```

或直接使用 `REPO_FILE_INDEX.csv`（每行 `path,bytes,blob_sha1,top_level`），它由
`tools/build_repo_index.py` 从 `HEAD` 生成，是唯一完整的文件清单。

## 三、克隆的正确姿势

完整克隆是可行的，但代价是 1.05 GiB 的 pack 与 572 MB 工作树；受限环境容易超时。
推荐两条路径：

```bash
# A. 只要树结构，不要内容（本机实测约数十 MB、一分钟内）
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/GoodThing001/DynMaskCO.git
cd DynMaskCO
git ls-tree -r --name-only HEAD            # 全量路径
git sparse-checkout init --cone
git sparse-checkout set <需要的子树>
git checkout                               # 只下载该子树的 blob

# B. 只要某个子树（锥形稀疏检出，浅克隆）
git clone --depth 1 --filter=blob:none --sparse https://github.com/GoodThing001/DynMaskCO.git
cd DynMaskCO && git sparse-checkout set research/paper_preparation_20261023/manuscript_cie_20261130
```

Windows 上如遇 `Filename too long`：

```bash
git config --global core.longpaths true
```

## 四、单文件访问

```bash
# 首选：raw
curl -sO "https://raw.githubusercontent.com/GoodThing001/DynMaskCO/main/<path>"

# raw 域名不可达时（部分网络环境会返回 000）：走 API 的 raw 媒体类型
curl -s -H "Accept: application/vnd.github.raw" \
  "https://api.github.com/repos/GoodThing001/DynMaskCO/contents/<path>"
```

`api.github.com` 与 `github.com`（git over HTTPS）在本机实测可达；`raw.githubusercontent.com`
在同一网络下曾返回 `000`（连接失败），因此上面给了 API 回退。

## 五、仓库里到底有什么

- `research/` 在本仓是**白名单发布**，不是本地试验树的完整镜像：本地 `research/` 含数十万
  文件与 GB 级原始运行产物，按 `.gitignore` 整棵忽略；由 `tools/git_deliver.py` 的
  `MANIFEST` 显式挑选"报告、协议、脚本、审计证据、可复现数据"入库。
- 因此如果在 GitHub 上找不到某个中间日志或逐单元 `out/`，属于设计如此；对应的完整证据
  在本地归档（例如 P5/P5-V2 的逐文件 SHA256 清单 `archive/p5_frozen_20261126/MANIFEST.json`，
  26,282 个文件，不入库）。
- 顶层入口：`README.md`、`工作区导航.md`、`REPOSITORY_MAP.md`、`REPO_FILE_INDEX.md`；
  项目当前状态见 `C-VRP_Cold-chainVehicleRoutingProblem/项目当前状态.md`。
- 论文材料入口：`research/paper_preparation_20261023/manuscript_cie_20261130/README.md`
  与同目录 `METHOD_FREEZE.md`。

## 六、若审阅仍需要"完整原始树"

请明确说明需要哪个目录（例如 `P5_standard_vrp_v2/development_results/`），
维护者可以从本地归档按路径导出为单个压缩包或分批上传，而不依赖 GitHub 的目录接口。

## 七、链接与发布覆盖率（2026-12-03 核对）

- 本仓文档原以 `D:/PyCharm_/MASKCO-Main/...` 绝对路径互链，在 GitHub 上必然 404；
  已统一改为相对路径，共 **1,000 处**（`tools/fix_local_links.py`），并把 `path:12`
  规范为 GitHub 能解析的 `path#L12`。
- 同时补发了被导航文档引用但此前未入库的 65 个文件（`tools/nav_referenced_20261203.json`），
  以及 2026-12-02《MASKCO 项目完整说明》（Markdown 源 + PDF + Word + 29 幅图 + 图表数据）。
- 仍有约 **485** 个相对链接指向未发布的本地文件（`research` 214、`C-VRP_…` 190、
  `CC_Compare` 71、`MASKCO_code` 6）：它们属原始运行产物或只读第三方源码树，按白名单
  不发布，点开为 404 属预期。需要其中某一部分，请按第六节提出目录。
