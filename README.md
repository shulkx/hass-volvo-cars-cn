# Volvo Cars CN（沃尔沃汽车）

> Home Assistant integration for Volvo Cars China accounts (the 「沃尔沃汽车」 app). It works the way the official app does: live status over server-pushed streams, and commands that wait for the car's final result. **Work in progress: phase 1 (lock, doors and windows, fuel, air purification) is being tested on a real car; the first release, 0.1.0, follows once that is done.**

国内版「沃尔沃汽车」App 车主用的 Home Assistant 集成，集成域名 `volvo_cars_cn`。

目标：在 HA 里复刻官方 App 的实现和体验，能做到的地方做得比 App 更好。

- **状态实时**：和官方 App 一样一直挂着状态流，服务端有变化就推送过来，不靠定时轮询。
- **指令可靠**：一直等到车端返回最终结果。执行中显示「正在上锁」这类过渡状态，失败时说清原因。
- **用好 HA**：自动化、历史统计、HomeKit 这些 App 做不到的事，交给 HA 来补。

> **状态：开发中，还没有发布版本。第 1 阶段（登录、门锁、门窗、油量、空气净化、刷新按钮）正在真车上验收，验收完成后发布 0.1.0。在那之前不建议安装。**

## 安装

需要 Home Assistant 2026.12.2 或更新的版本。

### 用 HACS 安装（推荐）

1. 在 HACS 右上角的菜单里选「自定义存储库」。
2. 存储库填 `https://github.com/shulkx/hass-volvo-cars-cn`，类别选「集成」，点「添加」。
3. 在 HACS 里搜索「Volvo Cars CN」，下载。
4. 重启 Home Assistant。

### 手动安装

1. 从 [Releases](https://github.com/shulkx/hass-volvo-cars-cn/releases) 下载 `volvo_cars_cn.zip`。
2. 在 HA 配置目录下新建 `custom_components/volvo_cars_cn` 目录，把压缩包解压进去。
3. 重启 Home Assistant。

## 添加集成

1. 打开「设置 → 设备与服务」，点「添加集成」，搜索「Volvo Cars CN」。
2. 填写登录信息：

   | 字段 | 说明 |
   |---|---|
   | 手机号 | 「沃尔沃汽车」App 的登录手机号，中国大陆号码，可以带 +86 |
   | 密码 | App 的登录密码。只用来登录，不会保存 |

3. 登录后，账号下的每辆车成为一个设备：
   - 设备名优先用你在 App 里给车起的昵称；没有昵称时用「Volvo + 车系」，例如「Volvo XC60」。
   - 几辆车名字相同时，会请你给每辆车分别命名，表单里显示车型和车牌。

登录会让手机 App 下线，见下面的「已知限制」。

实体 ID 由设备名生成，不含 VIN：

- 例如 `lock.volvo_xc60_lock`；中文昵称会转成拼音。
- 如果添加时把车分到了某个区域（例如「车库」），区域名会加在前面，例如 `lock.che_ku_volvo_xc60_lock`。

## 支持的车辆

- 能在「沃尔沃汽车」App 里远程控制的车。
- 目前只在一辆车上验证过，其他车型还没验证。车不支持的功能，对应的实体显示为不可用。

## 实体

每辆车有这些实体：

| 实体 | 说明 |
|---|---|
| 车门锁 | 上锁、解锁。发出指令后显示「正在上锁」「正在解锁」，车端确认后变成最终状态 |
| 左前门、右前门、左后门、右后门 | 打开 / 关闭 |
| 左前窗、右前窗、左后窗、右后窗 | 打开 / 关闭 |
| 引擎盖、尾门 | 打开 / 关闭 |
| 油量 | 单位：升 |
| 续航里程 | 单位：公里 |
| 空气净化 | 开关：开启或停止车内空气净化 |
| 空气净化状态 | 运行中、启动中、未运行、运行中断、出错。车端提前结束时一直显示「运行中断」，直到下一次运行 |
| 空气净化结束时间 | 运行时显示车端给出的预计结束时间；不运行时为未知 |
| 刷新车辆状态 | 按钮：让车马上上报一次状态 |

远程启动、车窗和天窗控制、位置、里程、保养等功能在第 2 阶段加入，见[路线图](docs/design.md#路线图)。

## 数据怎么更新

- 车辆状态由服务端推送。每辆车的每类状态（第 1 阶段是门锁门窗、油量、空气净化）各挂一条状态流，车端有变化就推过来。集成不定时轮询。
- 状态流每次重开都会先收到一份完整状态，断线期间漏掉的变化会补上。断线重连期间，实体保持最后的状态。
- 「刷新车辆状态」按钮让车马上上报一次状态。这会唤醒车辆、消耗 12 V 电池，所以只在按下时发送，不会定时发。
- 发出指令后，实体先显示过渡状态（例如「正在上锁」），收到车端推送的新状态后再变成最终状态；2 分钟内没收到，就回到车端上报的状态。

## 已知限制

本集成和手机 App 共用一个登录会话，两边会互相顶号。这是沃尔沃账号体系的限制：

- 手机 App 重新登录后，集成要在 HA 里重新认证。重新认证之前，受影响的实体显示为不可用。
- 在集成里重新登录，手机 App 会掉线。
- 不要和 hass-volvooncall-cn 同时登录同一个账号。

其他限制：

- 账号下新绑定的车，要重新加载集成才会出现；解绑的车在重新加载时删除。
- 网络长时间断开时，实体仍显示最后收到的状态，不会变成不可用。

## 遇到问题

- **提示重新认证，或者实体都不可用**：通常是在手机上重新登录了 App。按 HA 的提示重新认证，只需要输入密码。
- **指令失败**：HA 会显示车端给的原因，例如「车辆离线」「无法上锁：有车门开着」。
- **提 issue**：请附上诊断信息（「设置 → 设备与服务 → Volvo Cars CN」，在配置条目的菜单里选「下载诊断信息」）。诊断信息里有每条状态流的状态和最近的错误，手机号、令牌、VIN 已经自动隐去。

## 删除

1. 打开「设置 → 设备与服务 → Volvo Cars CN」，在配置条目的菜单里选「删除」。这个账号下的设备和实体会一起删除。
2. 用 HACS 安装的，在 HACS 里找到「Volvo Cars CN」，选「删除」；手动安装的，删掉 `custom_components/volvo_cars_cn` 目录。
3. 重启 Home Assistant。

如果手机 App 之前被顶下线了，在手机上重新登录即可。

## 文档

- [国内后端接口](docs/api.md)
- [设计方案与路线图](docs/design.md)

## 与其他项目的关系

- 本项目是独立实现，不包含其他项目的代码。
- [hass-volvooncall-cn](https://github.com/idreamshen/hass-volvooncall-cn) 是此前的国内版集成。
- 与 HA 内置的 `volvo` 集成、[thomasddn/ha-volvo-cars](https://github.com/thomasddn/ha-volvo-cars) 无关。这两个用的是海外版接口，国内账号不能用。
- 本项目是非官方的，与沃尔沃汽车公司无关。

## 许可

[MIT](LICENSE)
