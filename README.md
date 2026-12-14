# Volvo Cars CN（沃尔沃汽车）

> Home Assistant integration for Volvo Cars China accounts (the 「沃尔沃汽车」 app). It works the way the official app does: live status over server-pushed streams, and commands that wait for the car's final result. **Work in progress, not usable yet.**

国内版「沃尔沃汽车」App 车主用的 Home Assistant 集成，集成域名 `volvo_cars_cn`。

目标：在 HA 里复刻官方 App 的实现和体验，能做到的地方做得比 App 更好。

- **状态实时**：和官方 App 一样一直挂着状态流，服务端有变化就推送过来，不靠定时轮询。
- **指令可靠**：一直等到车端返回最终结果。执行中显示「正在上锁」这类过渡状态，失败时说清原因。
- **用好 HA**：自动化、历史统计、HomeKit 这些 App 做不到的事，交给 HA 来补。

> **状态：设计阶段，还没有可以安装的代码。**

## 已知限制

本集成和手机 App 共用一个登录会话，两边会互相顶号。这是沃尔沃账号体系的限制：

- 手机 App 重新登录后，集成要在 HA 里重新认证。
- 在集成里重新登录，手机 App 会掉线。
- 不要和 hass-volvooncall-cn 同时登录同一个账号。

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
