# Volvo Cars CN（沃尔沃汽车）

> Home Assistant integration for Volvo Cars China accounts (the 「沃尔沃汽车」 app). It works the way the official app does: live status over server-pushed streams, and commands that wait for the car's final result. **Work in progress, not usable yet.**

国内版「沃尔沃汽车」App 车主用的 Home Assistant 集成，集成域名 `volvo_cars_cn`。

目标：在 HA 里复刻官方 App 的实现和体验，能做到的地方做得比 App 更好。

- **状态实时**：和官方 App 一样一直挂着状态流，服务端有变化就推送过来，不靠定时轮询。
- **指令可靠**：一直等到车端返回最终结果。执行中显示「正在上锁」这类过渡状态，失败时说清原因。
- **用好 HA**：自动化、历史统计、HomeKit 这些 App 做不到的事，交给 HA 来补。

> **状态：开发中。第 1 阶段的代码（登录、门锁、门窗、油量、空气净化、刷新按钮）已写完，还没有在真车上验证，暂不建议安装。**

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
