<div align="center">

<img src="https://raw.githubusercontent.com/shulkx/hass-volvo-cars-cn/main/custom_components/volvo_cars_cn/brand/icon@2x.png" width="128" alt="Volvo Cars CN 图标">

# Volvo Cars CN（沃尔沃汽车）

国内版「沃尔沃汽车」App 的 Home Assistant 集成

[![Release](https://img.shields.io/github/v/release/shulkx/hass-volvo-cars-cn?color=2b6a99)](https://github.com/shulkx/hass-volvo-cars-cn/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/shulkx/hass-volvo-cars-cn/ci.yml?branch=main&label=CI)](https://github.com/shulkx/hass-volvo-cars-cn/actions/workflows/ci.yml)
[![HACS](https://img.shields.io/badge/HACS-Custom-41BDF5)](https://hacs.xyz/)

</div>

> Home Assistant integration for Volvo Cars China accounts (the 「沃尔沃汽车」 app). It works the way the official app does: live status over server-pushed streams, and commands that wait for the car's final result. **Early release, tested on one car so far.**

装好后，车会变成 Home Assistant（HA）里的一个设备：能看车门、车窗、油量或电量和停车位置，也能远程上锁、解锁、启动发动机或空调。

- **状态实时**：和官方 App 一样接收服务端推送，车一上报，HA 通常 1 秒内就更新。
- **指令可靠**：一直等到车给出最终结果，失败时说明原因，例如「有车门开着」。

![设备页上的控制和传感器，图中是示例数据](docs/images/device.png)

<p align="center"><sub>燃油车的设备页，图中是示例数据，排成了三列</sub></p>

> [!NOTE]
> 早期版本，有些车型和功能还没有在实车上验证过，见[支持的车辆](#支持的车辆)。

## 能用来做什么

- **停车后提醒没关窗、没锁车**：往手机发通知，见[自动化示例](#自动化示例)。
- **上车前净化空气**：定时打开「空气净化」开关。每次都会唤醒车辆。
- **提醒加油**：「油量百分比」或「续航里程」低于设定值时发通知。
- **在 Apple Home 里控制车锁**：不用打开官方 App，也可以用 Siri。
- **看长期变化**：油量、续航、里程和油耗自动进入 HA 的历史和统计。

## 支持的车辆

能在「沃尔沃汽车」App 里远程控制的车，吉利平台的除外。

<!-- 有新的验证结果时更新这张表 -->

| 车辆 | 验证情况 |
|---|---|
| 燃油车，Sensus 车机 | 在一辆车上验证过。鸣笛、车窗控制和打开尾门还没有试过 |
| 其他燃油车 | 还没有车主反馈 |
| 插混和纯电车 | 还没有车主反馈。电量、充电和远程空调按官方 App 的做法写成；充电上限、充电定时和空调定时还不支持 |
| 吉利平台的车型 | 暂不支持，用的是另一套后台 |

不管成不成功，都欢迎[反馈你的车型](https://github.com/shulkx/hass-volvo-cars-cn/issues/new?template=vehicle_report.yml)，尤其是插混和纯电车。

## 准备

- Home Assistant 2026.10.0 或更新的版本。
- 「沃尔沃汽车」App 账号的手机号和密码，账号下已经绑定了车。
- **一个账号只能有一个 App 会话**：在 HA 里登录，这个账号的手机 App 会下线；在手机上重新登录，HA 会下线。
  - 如果车主和家人各有账号，并且都绑定了这辆车，可以让 HA 用其中一个，手机用另一个，互不影响。

## 安装

### 从 Marketplace 或 HACS 安装（推荐）

Home Assistant 从 2026.11 起自带 Marketplace，接替了 HACS；2026.10 还是用 HACS。两种都能用这个按钮打开：

[![在 Home Assistant 中打开](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=shulkx&repository=hass-volvo-cars-cn&category=integration)

**Marketplace（2026.11 或更新的版本）**

1. 点上面的按钮，按提示添加仓库。还没连接过 GitHub 的话，要先连接，再点一次按钮。
   - 按钮打不开的话，打开「设置 → Marketplace」，点右上角的「从链接添加」，填 `https://github.com/shulkx/hass-volvo-cars-cn`。
2. 打开「Volvo Cars CN」，点「安装」。
3. 装好后一般会直接打开添加集成的页面。如果提示要重启，先重启 Home Assistant。

**HACS（2026.10）**

1. 点上面的按钮，把仓库添加到 HACS。
   - 按钮打不开的话，在 HACS 右上角的菜单里选「自定义存储库」，存储库填 `https://github.com/shulkx/hass-volvo-cars-cn`，类别选「集成」，点「添加」。
2. 打开「Volvo Cars CN」，点「下载」。
3. 重启 Home Assistant。

### 手动安装

1. 从 [Releases](https://github.com/shulkx/hass-volvo-cars-cn/releases) 下载 `volvo_cars_cn.zip`。
2. 在 HA 配置目录下新建 `custom_components/volvo_cars_cn` 目录，把压缩包解压进去。
3. 重启 Home Assistant。

## 添加集成

[![添加集成](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=volvo_cars_cn)

1. 点上面的按钮；或者打开「设置 → 设备与服务」，点「添加集成」，搜索「Volvo Cars CN」。
2. 填写登录信息：

   | 字段 | 说明 |
   |---|---|
   | 手机号 | 「沃尔沃汽车」App 的登录手机号，中国大陆号码，可以带 +86 |
   | 密码 | App 的登录密码。只用来登录，不会保存 |

   登录后得到的令牌存在 HA 的配置里，只发给沃尔沃的官方服务器。HA 的备份里也有它，请妥善保管备份。

3. 登录后，账号下的每辆车成为一个设备：
   - 设备名优先用你在 App 里给车起的昵称；没有昵称时用「Volvo + 车系」，例如「Volvo XC60」。
   - 几辆车名字相同时，会请你给每辆车分别命名，表单里显示车型和车牌。

实体 ID 由设备名生成，不含车架号（VIN）：

- 例如 `lock.volvo_xc60_lock`；中文昵称会转成拼音。
- 如果添加时把车分到了某个区域（例如「车库」），区域名会加在前面，例如 `lock.che_ku_volvo_xc60_lock`。

### 换了手机号或密码

不用删掉集成：打开「设置 → 设备与服务 → Volvo Cars CN」，在配置条目的菜单里选「重新配置」，用新的手机号和密码登录。

必须是同一个账号，车辆、实体和历史记录都会保留。

## 实体

和官方 App 一样，车不支持的功能不显示。标 \* 的只有部分车会上报，车第一次上报后才会出现。

### 门锁和门窗

| 实体 | 说明 |
|---|---|
| 车门锁 | 上锁、解锁。发出指令后显示「正在上锁」「正在解锁」，车确认后变成最终状态 |
| 准备解锁截止时间 | 见[远程解锁和「准备解锁」](#远程解锁和准备解锁)。能直接解锁的车没有这个实体 |
| 左前门、右前门、左后门、右后门 | 打开 / 关闭 |
| 左前窗、右前窗、左后窗、右后窗、天窗 \* | 打开 / 关闭。天窗只能看，官方 App 也不能控制 |
| 引擎盖、尾门 | 打开 / 关闭 |
| 车窗 | 控制：全部打开或全部关闭，不能单独控制某一扇。有任何一扇开着就显示「打开」 |
| 打开尾门 | 按钮：只能打开，要手动关闭，和官方 App 一样 |
| 防盗警报 \* | 已触发 / 未触发 |

### 远程启动和空气净化

| 实体 | 说明 |
|---|---|
| 远程启动 | 开关：启动或停止发动机。只有远程启动时才是「开」，正常开车时是「关」 |
| 远程启动时长 | 每次运行多久，1–15 分钟，默认 8 分钟 |
| 远程启动状态 | 运行中、正在启动、正在停止、未运行，或者上次启动失败的原因 |
| 空气净化 | 开关：开启或停止车内空气净化 |
| 空气净化状态 | 运行中、启动中、未运行、运行中断、出错。「运行中断」表示车自己提前结束了，会一直显示到下一次运行 |
| 远程启动结束时间、空气净化结束时间 | 车给出的预计结束时间；不运行时为未知 |

### 电量和充电

只有插混和纯电车有。

| 实体 | 说明 |
|---|---|
| 电量 \*、纯电续航里程 \* | |
| 充电状态 \* | 未插枪、已插枪、已预约、充电中、智能充电中、智能充电已暂停、放电中、已完成、充电中断 |
| 充电枪 \* | 已连接 / 未连接 |
| 充电预计完成时间 \* | 只在充电中显示 |
| 充电功率 \* | 单位：kW |
| 平均电耗、平均电耗（自动）、平均电耗（上次充电后） | 分别是手动清零以来、上次行程、上次充电以来的平均值 |

### 远程空调

| 实体 | 说明 |
|---|---|
| 远程空调 | 开关：启动或停止。温度、座椅和方向盘加热用车上的设置，不能在 HA 里改 |
| 远程空调状态 | 运行中、启动中、未运行，或者没有启动、提前停止的原因。「温度已合适」表示车认为不需要启动 |
| 远程空调结束时间 \* | 不运行时为未知 |

有的车靠烧油供暖，也会排出尾气，**不要在车库等封闭空间里启动远程空调**。

### 油量、里程和行程

| 实体 | 说明 |
|---|---|
| 油量、续航里程 | 纯电车没有。续航里程只算燃油 |
| 油量百分比 | 油量除以油箱容积，和官方 App 首页的油量条一样。沃尔沃没有提供油箱容积的车没有这个实体 |
| 总里程、小计里程（手动）、小计里程（自动）\* | |
| 平均油耗、平均速度 | 有的车还会上报「（自动）」的一组 \* |
| 上次行程的里程、时长、结束时间、耗油量、平均油耗 | 来自 App 的行车日志，熄火几分钟后更新 |

### 位置和找车

| 实体 | 说明 |
|---|---|
| 位置 | 最近一次停车的位置，已从国内坐标转换成 HA 地图用的坐标。HA 会把它记进历史，不想记录可以停用这个实体 |
| 闪灯、鸣笛并闪灯 | 按钮 |

### 保养和警告

| 实体 | 说明 |
|---|---|
| 保养状态 | 正常、即将到期、已到期、已过期 |
| 距保养时间、距保养里程、距保养发动机小时 | 最后一个默认停用 |
| 制动液、冷却液、机油、玻璃水、车外灯光、12 V 电池、四轮胎压警告 \* | 有警告时显示「有问题」 |
| 四轮胎压 \* | 单位：kPa |

### 连接和数据

| 实体 | 说明 |
|---|---|
| 车辆上报时间 | 车最近一次上报门锁、车门、车窗等状态的时间。隔得越久，HA 里的状态越可能和实际不一样 |
| 刷新车辆状态 | 按钮：让车马上上报一次。会唤醒车辆、消耗 12 V 电池，不要放进定时自动化 |
| 车辆使用中 | 是 / 否。点火后变成「是」，熄火后变成「否」；远程启动不算。车连不上网时为未知 |
| 在线状态 | 在线、离线，或者连不上的原因，例如省电模式、正在升级 |
| 使用模式 | 例如行驶中、发动机关闭 |

## 使用说明

### 远程启动

> [!WARNING]
> **不要在车库等封闭空间里远程启动，尾气会让人中毒。** 写自动化时尤其要注意。

- 启动前车要锁好、挂 P 挡、钥匙不在车内，车门和引擎盖都关好。不满足时车会拒绝，HA 会显示车给的原因。
- 连续远程启动两次后，要用钥匙启动一次，才能再远程启动。所以已经在运行或正在启动时再点「开」，集成不会再发指令。
- 自动化要在发动机真的启动后做事，请用「远程启动状态」变成「运行中」来触发，不要用开关变成「开」：点了开关会先显示「开」，车没能启动再变回「关」。
- 官方 App 启动前要验证手机的屏幕锁，HA 没有这一步：能操作这个实体的人和自动化都能启动发动机。

### 远程解锁和「准备解锁」

有些车远程解锁后不会马上开锁，官方 App 会提示「在2分钟内拉动后备箱把手」。这时：

- 2 分钟内拉动**后备箱把手**，车才会解锁；没人拉，车保持上锁。
- HA 和 Apple Home 里先显示「正在解锁」，几秒后变成「已解锁」，这时就可以去拉把手了。「准备解锁截止时间」显示剩下的时间；2 分钟内没人拉，变回「已上锁」。
- 这 2 分钟里任何人拉把手都能打开车，所以显示「已解锁」。这段时间不能上锁，车收到指令也不会执行；再点一次解锁也不会延长时间。
- 在官方 App 或别的账号里点的解锁，HA 看不到，会一直显示「已上锁」；反过来也一样。

### 语音助手和 Apple Home

- **HA 的语音助手（Assist）**：HA 默认会公开新的开关和窗帘类实体，「远程启动」「远程空调」和「车窗」也在内。不想用语音控制的话，在「设置 → 语音助手 → 公开」里去掉。
- **Apple Home**：用 HA 的 HomeKit Bridge 集成，只选需要的实体。
  - 适合放进去的：车门锁、空气净化、刷新车辆状态。油量、里程等数值，HomeKit 没有对应的类型，放不进去。
  - 「远程启动」在 Apple Home 里只是普通开关，不像门锁那样要先解锁手机，放进去之前要想清楚。
  - 空气净化、远程启动和远程空调不要放进「晚安」这类关闭全部设备的场景：每次执行都会给车发停止指令，把车唤醒。

## 自动化示例

用法：打开「设置 → 自动化与场景」，新建自动化，在右上角菜单里选「以 YAML 编辑」，粘贴下面的例子，然后换掉两处：

- `volvo_xc60` 换成你的车的实体 ID 前缀；
- `notify.my_phone` 换成你的手机的通知实体，例如 `notify.iphone`，不是 `notify.mobile_app_iphone` 那个动作。

### 停车后提醒没关窗

车一般在熄火时上报车窗状态，所以通知通常在停车后收到。

```yaml
alias: 车窗没关提醒
triggers:
  - trigger: window.opened
    target:
      entity_id:
        - binary_sensor.volvo_xc60_front_left_window
        - binary_sensor.volvo_xc60_front_right_window
        - binary_sensor.volvo_xc60_rear_left_window
        - binary_sensor.volvo_xc60_rear_right_window
    options:
      behavior: first
      for: "00:05:00"
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_phone
    data:
      message: 车有窗户开着超过 5 分钟了。
```

### 离车后提醒没锁车

熄火 5 分钟后检查一次。用钥匙锁车时车不会上报，所以要先按「刷新车辆状态」，等车报了新状态再判断，否则锁了车也会收到提醒。发通知前再看一次「车辆使用中」，免得车又开走了还提醒。这样每次停车会多唤醒一次车辆。

```yaml
alias: 离车没锁提醒
triggers:
  - trigger: state
    entity_id: binary_sensor.volvo_xc60_in_use
    from: "on"
    to: "off"
    for: "00:05:00"
actions:
  - action: button.press
    target:
      entity_id: button.volvo_xc60_refresh_vehicle_status
  - delay: "00:00:30"
  - condition: state
    entity_id: lock.volvo_xc60_lock
    state: unlocked
  - condition: state
    entity_id: binary_sensor.volvo_xc60_in_use
    state: "off"
  - action: notify.send_message
    target:
      entity_id: notify.my_phone
    data:
      message: 车停了超过 5 分钟，还没有上锁。
```

车停在没有信号的地方时刷新会失败，也就不会提醒。

## 数据怎么更新

- **车辆状态**由服务端推送，不靠定时轮询。但车只在特定时机上报，例如熄火时、执行远程指令之后。在车上直接操作（用钥匙上锁或解锁、开关车门或尾门）不会马上上报，HA 和官方 App 都还显示之前的状态。
- **上次行程**每小时读一次，开过车之后再读一次。
- **账号下的车**每 6 小时检查一次，自动添加新绑定的、删除解绑的；检查失败就等下一次。想马上看到变化，可以重新加载集成。以后重新绑定同一辆车，实体 ID 和你改过的设置会恢复。
- **断网时**实体先保持最后的状态，超过 5 分钟还连不上就显示为不可用，恢复后自动变回来，漏掉的变化也会补上。

## 已知限制

- 集成和同一账号的手机 App 会互相顶下线，见[准备](#准备)。其他用同一个账号登录的集成也一样。
- 车没有回应时，一条指令最多等 2 分钟。这期间再操作同一个实体会排队，请先等结果。

## 遇到问题

- **提示重新认证**：通常是在手机上重新登录了 App。按 HA 的提示输入密码即可。认证之前，车辆状态会在几分钟内陆续变为不可用。
- **没有提示重新认证，但实体不可用**：HA 连不上沃尔沃的服务器。先检查 HA 的网络；网络正常的话，多半是服务器暂时有问题，恢复后几分钟内会自动变回来。
- **门锁、车门的状态和实际不一样**：多半是在车上直接操作过，车还没上报。看「车辆上报时间」就知道状态是什么时候的，按「刷新车辆状态」让车再上报一次。
- **指令失败**：HA 会显示车给的原因，例如「车辆离线」「无法上锁：有车门开着」「车没锁，不能远程启动」。
- **开着车门上锁**：有的车会锁上其他车门并设防（后视镜折叠、灯闪），但仍然报告「未上锁」，HA 提示「车没能上锁」。这时碰开着的车门会触发报警。先关好车门、尾门和引擎盖再锁。
- **以上都不是**：请[报告问题](https://github.com/shulkx/hass-volvo-cars-cn/issues/new?template=bug_report.yml)，附上诊断信息：「设置 → 设备与服务 → Volvo Cars CN」，在配置条目的菜单里选「下载诊断信息」。手机号、令牌、VIN 和位置已经自动隐去。

## 删除

1. 打开「设置 → 设备与服务 → Volvo Cars CN」，在配置条目的菜单里选「删除」。这个账号下的设备和实体会一起删除。
2. 删掉集成的文件：
   - 从 Marketplace 安装的，在里面打开「Volvo Cars CN」，在右上角的菜单里选「卸载」。
   - 从 HACS 安装的，在里面找到「Volvo Cars CN」，选「删除」。
   - 手动安装的，删掉 `custom_components/volvo_cars_cn` 目录。
3. 重启 Home Assistant。

如果手机 App 之前被顶下线了，在手机上重新登录即可。

## 关于本项目

- 想参与开发，请看[设计方案与路线图](docs/design.md)和[国内后端接口](docs/api.md)。
- 本项目是独立实现，不包含其他项目的代码；非官方，与沃尔沃汽车公司无关。
- 与 HA 内置的 `volvo` 集成、[thomasddn/ha-volvo-cars](https://github.com/thomasddn/ha-volvo-cars) 无关。这两个用的是海外版接口，国内账号不能用。

## 许可

[MIT](LICENSE)
