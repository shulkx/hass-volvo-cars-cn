---
name: release
description: 发布 volvo_cars_cn 的新版本：核对 CI、改版本号、写更新说明、打标签、建 GitHub release，并确认 HACS 能装上。用户说「发版」「发布 x.y.z」「出个新版本」时使用。
---

# 发版

每一步涉及提交、推送、打标签、建 release 的，都要先得到用户明确同意（见 `CLAUDE.md`）。

## 1. 发版前检查

- `main` 上最新一次 CI 全部通过：pytest、hassfest、HACS 校验、公开检查（`gh run list --branch main --limit 5`）。
- 本地运行 `python script/check_public.py`，没有发现问题。
- 用 `ha-review` 技能把上一个版本到现在的改动过一遍：`git diff <上一个标签>..main`。
- 上一个版本之后改过的功能，都在真车或用户的 HA 上验证过；没验证的，要在更新说明里写明。

## 2. 定版本号

- 按语义化版本：1.0 之前，有不兼容改动（实体 ID、配置项、行为变化）时升次版本号，否则升修订号。
- 预发布版本用 `X.Y.Z-beta.N`，在 GitHub 上标成 pre-release。HACS 里用户要打开「显示测试版」才能看到。

## 3. 改版本号并提交

- 改 `custom_components/volvo_cars_cn/manifest.json` 里的 `version`。
- 提交信息：`Release vX.Y.Z`。

## 4. 写更新说明（中文为主，开头一句英文概括）

按这个顺序写：

1. **不兼容改动**：用户要做什么，按步骤写。
2. 新功能。
3. 修复。
4. 已知问题。

不写内部重构细节，不写逆向和实测环境的细节。

## 5. 打标签并建 release

```bash
git tag vX.Y.Z && git push origin main vX.Y.Z
gh release create vX.Y.Z --title "vX.Y.Z" --notes-file <更新说明文件> [--prerelease]
```

`release.yml` 工作流会在 release 发布时：

1. 核对标签和 `manifest.json` 的版本号一致；
2. 把 `custom_components/volvo_cars_cn` 打包成 `volvo_cars_cn.zip`，附到 release 上。

## 6. 发版后

- `gh run list --workflow release.yml --limit 1` 确认工作流成功，release 上有 `volvo_cars_cn.zip`。
- 需要在用户的 HA 上升级时，按私有仓库里的实车联调技能操作。
