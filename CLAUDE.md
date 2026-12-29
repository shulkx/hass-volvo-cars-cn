# CLAUDE.md

国内版沃尔沃汽车的 Home Assistant 集成，域名 `volvo_cars_cn`。

- 目标：复刻官方 App 的实现和体验，能做到的地方超过它；按热门集成的标准来做。
- 设计见 [docs/design.md](docs/design.md)。
- 本机如果有 `CLAUDE.local.md`，它引用私有仓库里的说明，也要读。

## 约定

- 文档用简体中文；README 开头另有一段英文简介。
- 代码、注释、提交信息、PR 用英文。
- 照官方 App 的做法实现。拿不准 App 怎么做时，先逆向或实测，再写代码。
- 本项目是独立实现，不要从其他集成复制代码。
- 有了新结论就更新文档：接口相关的写进 `docs/api.md`，设计变化写进 `docs/design.md`。

## 公开与私有的划分

本仓库是公开的。`local/` 是一个独立的私有仓库，克隆在本仓库的 `local/` 目录下，被 `.gitignore` 忽略。

| 放哪里 | 内容 |
|---|---|
| 公开仓库（本仓库） | 集成代码；只用编造数据的测试；接口参考 `docs/api.md`；设计 `docs/design.md`；面向用户的说明 |
| 私有仓库（`local/`） | 逆向分析笔记、实验记录、探测脚本、逆向辅助工具、本机环境说明 |
| 哪个仓库都不放 | 官方 App 安装包和反编译输出（`local/re/`，私有仓库也忽略它）；探测结果文件；令牌、密码、VIN、手机号、车辆坐标、行程地址 <!-- public-check: allow --> |

规则：

- 新写的研究笔记默认放私有仓库。只有对用户或贡献者有用、而且不含逆向细节和个人数据的结论，才整理进公开文档。
- 公开文档只写结论（接口什么样、App 怎么做），不写怎么逆向出来的，不贴反编译代码，也不写实测环境的细节（账号、会话、设备）。<!-- public-check: allow -->
- 提交到公开仓库之前，`script/check_public.py` 会自动检查（见下一节）。它报出的问题要改掉，不能绕过。

## 目录

- `custom_components/volvo_cars_cn/`：集成代码，第 1 阶段开始写。
- `tests/`：测试，第 1 阶段开始写。
- `docs/api.md`：国内后端接口参考。
- `docs/design.md`：设计方案与路线图。
- `local/`：私有仓库，见上一节。
- `.claude/skills/`：给 Claude 用的技能，见下一节。
- `script/check_public.py`、`.githooks/`：提交前的公开检查。

## 技能与检查

技能放在 `.claude/skills/`：

| 技能 | 什么时候用 |
|---|---|
| `ha-integration-knowledge` | 写、测、审集成代码时的总规范 |
| `ha-quality-scale-verify` | 按 HA 质量等级逐条核对规则（目标白金级） |
| `ha-review` | 审代码 |
| `release` | 发版 |

- 前三个改编自 HA 核心仓库的同名技能（Apache-2.0，许可证见 `.claude/skills/LICENSE-home-assistant.md`），保持英文，方便和上游对照。
- 本项目自己写的技能用中文。

公开检查：

- `script/check_public.py` 检查 VIN、手机号、坐标、令牌、私钥。本机还会读取私有仓库里的私有词清单（`local/public-check-terms.txt`）一起检查。
- 每次克隆后要运行一次 `git config core.hooksPath .githooks`，之后每次提交前会自动检查暂存的内容。
- CI 的 `public-check.yml` 在 GitHub 上再查一遍，但只跑通用规则。
- 确实需要的占位数据（例如测试用的假坐标），在那一行加上 `public-check: allow`。

## 测试（第 1 阶段起）

- 接口层和流逻辑写成不依赖 HA 的纯单元测试（用假的 `grpc.aio` 流），Windows 上也能直接跑。
- 用到 HA 的测试用 `pytest-homeassistant-custom-component`，在 CI（Linux）上跑。
- 类型检查：在仓库根目录运行 `mypy`（严格模式，设置在 `pyproject.toml`），CI 也会跑。
- Windows 上 HA 测试夹具默认跑不起来：HA 的事件循环要建 socketpair，被 pytest-socket 拦下。本机要用补丁才能跑（见 `local/CLAUDE.md`）；没有补丁时以 CI 结果为准。

## 安全规则

这些规则必须遵守：

- **账号**：
  - 不要自己用账号密码登录。每个账号只保留一个原生 App 会话，自己登录会把手机 App 或 HA 顶下线。
  - 凭据由用户在 HA 界面里输入，不要代为输入、读取或保存。
- **日志**：VIN 必须遮蔽；测试只用编造的数据。
- **令牌**：只发往集成本身用的官方主机，即 `*.volvocars.com.cn` 和 `apigateway.digitalvolvo.com`。
- **实车指令**：
  - 上锁、解锁、发动机、车窗、天窗、尾门、鸣笛闪灯，每次都要先得到用户明确同意。
  - 只读查询可以直接做。
- **需要用户明确同意的操作**：提交、推送、打标签、发版、开 PR（公开仓库和私有仓库都一样）。

## 发版（第 1 阶段起）

1. 改 `manifest.json` 里的 `version`，提交。
2. 打标签 `vX.Y.Z`，推送，在 GitHub 上建 release。
3. 发版工作流会把 `volvo_cars_cn.zip` 附到 release 上。

发版前要等 CI 通过。
