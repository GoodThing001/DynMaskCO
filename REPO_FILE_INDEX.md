# 仓库文件索引（自动生成）

本文件由 `tools/build_repo_index.py` 从 `HEAD` 生成，是 GitHub 上**唯一完整**的
文件清单：共 23727 个文件、464.7 MB。`REPO_FILE_INDEX.csv` 每行给出
`path,bytes,blob_sha1,top_level`，可用于不克隆而逐文件定位与核对。

## 为什么需要它

GitHub 无法一次性交出本仓的文件树：`GET /git/trees/{sha}?recursive=1` 的响应超过
7 MB 上限会被截断；有 4 个端点目录各含 1,000 个以上文件，而网页目录视图与
`GET /contents/{path}` 都硬性截到 1,000 项。因此“子目录打不开／文件树不完整”
是访问方式的上限，不是仓库缺文件。

## 各顶层目录

| 顶层 | 文件数 | 大小 |
| --- | ---: | ---: |
| `research` | 11208 | 68.1 MB |
| `C-VRP_Cold-chainVehicleRoutingProblem` | 7047 | 261.9 MB |
| `CC_Compare` | 5351 | 129.3 MB |
| `MASKCO_code` | 101 | 1.2 MB |
| `tools` | 5 | 0.1 MB |
| `.claude` | 1 | 0.0 MB |
| `.cursor` | 1 | 0.0 MB |
| `.cursorignore` | 1 | 0.0 MB |
| `.gitattributes` | 1 | 0.0 MB |
| `.gitignore` | 1 | 0.1 MB |
| `AGENTS.md` | 1 | 0.0 MB |
| `CLAUDE.md` | 1 | 0.0 MB |
| `GITHUB_SYNC.md` | 1 | 0.0 MB |
| `READING_GUIDE.md` | 1 | 0.0 MB |
| `README.md` | 1 | 0.0 MB |
| `REPOSITORY_MAP.md` | 1 | 0.0 MB |
| `REPO_FILE_INDEX.csv` | 1 | 4.1 MB |
| `REPO_FILE_INDEX.md` | 1 | 0.0 MB |
| `project_guide_zh_20261202` | 1 | 0.0 MB |
| `工作区导航.md` | 1 | 0.0 MB |

## 用法

```bash
# 1) 只列出全部路径（不下载内容）
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/GoodThing001/DynMaskCO.git
cd DynMaskCO && git ls-tree -r --name-only HEAD

# 2) 按需取一个子树
git sparse-checkout init --cone
git sparse-checkout set research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp_v2
git checkout
```

内容获取与长路径、超大目录的完整说明见仓库根目录 `READING_GUIDE.md`。
