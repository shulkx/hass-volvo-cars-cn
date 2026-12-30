# 国内后端接口总览

适用范围：国内「沃尔沃汽车」App 账号。实测车辆是一辆燃油车，用的是 Sensus 车机，时间 2026-12-14。安卓车机（AAOS）车型的接口可能不同，还没有验证。

字段号来自实测解码，2026-12-15 已和官方 App 的 protobuf 定义逐一核对，两边一致。App 的定义里有、实测没有见到的字段，下面标为「定义里有」。本集成的 proto 文件在 `custom_components/volvo_cars_cn/api/proto/`。

## 主机

| 用途 | 主机 | 协议 |
|---|---|---|
| 账号登录、刷新令牌、车辆列表 | `apigateway.digitalvolvo.com` | HTTPS REST |
| 车辆状态与车控指令 | `cepmobtoken.prod.c3.volvocars.com.cn:443` | gRPC（HTTP/2） |
| 车辆位置、行车日志，以及天气、空调定时、充电设置、发送目的地（见「其他服务」） | `cepmobtoken.lbs.prod.c3.volvocars.com.cn:443` | gRPC 与 HTTPS REST |
| 云端配置 | `cnepmob.volvocars.com` | 不要用：按请求来源 IP 返回区域，从国内服务器请求会拿到韩国、美国区的地址 |

## 鉴权与会话

- gRPC 调用带 metadata `authorization: Bearer <token>`。
  - 大多数服务还带 `vin: <VIN>`。官方 App 对预净化状态（`PreCleaningService/GetPreCleaning`）和车辆偏好（`CarPreferences/GetPreferences`）不带（这两个请求的正文里本来就有 VIN）。集成照做。
  - 令牌是刷新令牌回包里的 `globalAccessToken`（JWT）。官方 App 登录后不用登录回包里的这个令牌，而是马上刷新一次令牌，用刷新回包里的那个。集成照做。
  - App 在 JWT 的 `exp` 前 30 秒内刷新令牌；每次冷启动也先刷新一次。集成每次加载（包括 HA 重启）时同样先刷新。
  - 刷新回包整体替换旧令牌，不和旧值合并。回包里有全部四个令牌。
  - `accessToken` 只用于账号接口，不能拿来调 gRPC。
  - gRPC 服务对解析不了的令牌回 `UNAUTHENTICATED`「Unauthorized: malformed_token」，对格式对但无效的 JWT 回「Unauthorized: invalid_token」（2026-12-15 用假令牌实测）。
- 账号体系（IAM）对每个「用户 + appId」只保留一个会话。原生 App 的 appId 是 `267`。
  - 集成用账号密码走 `POST /app/iam/api/v1/auth` 登录，占用的正是这个会话，所以会和手机 App 互相顶号。
  - 手机上重新登录，会吊销集成手里的 refreshToken（`/app/iam/api/v1/refreshToken` 返回 HTTP 424，正文 `code: 401`、`errCode: App300005`）。
  - 集成用密码重新登录，也会把手机 App 顶下线。

### 账号接口（`apigateway.digitalvolvo.com`）

按官方 App 的实现整理。登录和车辆列表已经实测通过（2026-12-15）。

| 用途 | 请求 |
|---|---|
| 登录 | `POST /app/iam/api/v1/auth`，JSON `{"authType": "password", "phoneNumber": "0086<手机号>", "password": "<密码>"}` |
| 刷新令牌 | `GET /app/iam/api/v1/refreshToken?refreshToken=<refreshToken>`，和其他账号接口一样带 `authorization: Bearer <accessToken>` |
| 车辆列表 | `GET /app/account/vehicles/api/v1/owner/listBindCar`，带 `authorization: Bearer <accessToken>` |

- 回包是 `{code, success, message, data}`。成功时 `success` 为 true（没有这个字段时看 `code` 是不是 200 或 0）。
- 登录失败时 HTTP 状态仍是 200，回包是 `success: false`，`errCode` 和 `errMsg` 给出原因。密码错误和其他原因用的是同一种回包，所以集成会把 `errMsg` 原样显示给用户。
- 缺少 `version` 时，登录一律回 `App900028`「网络异常，请重试」；带上以后才会真正校验手机号和密码（例如格式不对回 `9202`）。`deviceid`、`uuid` 不是必需的（2026-12-15 用假号码实测，版本号 5.53.1 和 5.55.2 都能过）。集成仍按官方 App 的格式发这些请求头，见下。
- 车辆列表 `GET /app/account/vehicles/api/v1/owner/listBindCar` 只带 `authorization: Bearer <accessToken>`，App 不带 `X-Token`。令牌无效时回 HTTP 403，正文 `code: 403`、`errCode: App300008`「Token failure」（2026-12-15 用假令牌实测）。
- 账号接口回 HTTP 424 时，官方 App 不看正文，一律退出登录。刷新令牌无效时就这样回：HTTP 424，正文里同时有 `code: 401` 和 `errCode: App300005`「refreshToken failed」。
  - 集成遇到任何 424 都要求重新登录。
  - 其他错误状态（例如 401、403、5xx）和 `success: false`，App 只当这次请求失败，不退出登录。集成同样只当请求失败，稍后重试。
  - 登录例外：登录被拒（`success: false` 或 HTTP 4xx）时，表单显示服务器的原话。
- API 网关自己拒绝请求时，回包用另一种格式：`error_code` / `error_msg`。
- 登录和刷新的 `data` 里都有 `accessToken`、`refreshToken`、`globalAccessToken`、`jwtToken`、`expiresIn`（秒，字符串）等。集成在调试日志里记下这些令牌的格式（JWT 头部字段、声明名和类型），从不记令牌本身。登录回包还有 `userId`、`memberId`、`customerId` 等账号标识，集成用第一个非空的做配置条目的唯一 ID。
- 车辆列表的 `data` 是数组，每辆车有 `vinCode`、`seriesName`（车系）、`modelName`、`modelYear`、`licencePlate` 等。
- 带令牌的请求遇到下面任一情况，说明 accessToken 过期了，要刷新令牌后重发。条件和 App 完全一样：
  - HTTP 403，且响应头 `X-Ca-Error-Code: A403JE`；
  - 正文 `resultCode` 是 `40105`；
  - 正文 `code` 是 `10001`；
  - HTTP 403，且正文 `errCode` 是 `App300008`。
- 刷新令牌请求本身不套用上面的过期规则。
- 请求头和官方 App（iOS 版 5.72.0）一致：
  - `user-agent: vca_ios/5.72.0`、`platform: iOS`、`version: 5.72.0`、`accept-language: zh`、`x-ca-version: 1.0`、`x-ca-timestamp`（毫秒）；
  - `deviceid`：小写 UUID，同一台设备固定不变；
  - `uuid`：64 位十六进制，App 每次启动时随机生成一个，之后不变。集成每次 HA 启动时生成一个；
  - `accept: application/json; charset=utf-8`；有 JSON 正文时 `content-type: application/json`，没有时 `application/json; charset=utf-8`；
  - 只有登录和刷新令牌带 `apikey: volvoKey`；
  - 签名头 `v587sign`，见下。

签名用华为云 API 网关（APIG）的 SDK-HMAC-SHA256 方案：

- 先补上 `X-Sdk-Date`（UTC，`YYYYMMDDTHHMMSSZ`）、`host`、`x-sdk-content-sha256: UNSIGNED-PAYLOAD`；有正文时再补 `content-length`。
- 所有请求头都参与签名，名字转小写后排序。
- 规范请求依次是：方法、路径（结尾补 `/`）、按键排序并编码的查询串、各请求头 `名:值`、签名头列表、`UNSIGNED-PAYLOAD`（不对正文做哈希）。
- 待签字符串是 `SDK-HMAC-SHA256`、`X-Sdk-Date` 和规范请求的 SHA-256 十六进制串，用换行连接；用 AppSecret 做 HMAC-SHA256。
- 结果放进 `v587sign: SDK-HMAC-SHA256 Access=<AppKey>, SignedHeaders=<...>, Signature=<...>`。
- AppKey 和 AppSecret 是 App 内置的常量（App 配置里的 prod 环境），每个安装包里都一样，不属于用户的凭据。集成里直接用这两个值，见 `api/auth.py`。

## 消息的公共结构

状态服务的回包都是同一个形状：

| 字段 | 含义 |
|---|---|
| 1 | 推送 ID（UUID）。只在服务端主动推送的消息里出现，主动读取得到的快照里没有。它和指令 ID 不是同一个值。 |
| 2 | VIN |
| 3 | 数据。数据里的字段 1 是车辆上报这份数据的时间（`{1: 秒, 2: 纳秒}`） |

注意：有的第三方 proto 定义把 `vin` 标成字段 1，这和实测不符。实测字段 2 才是 VIN，字段 1 是推送 ID，官方 App 的定义也是这样。

## 状态服务

请求体都是 `{2: VIN}`（定义里还有字段 1 `id`，留空即可）。除特别注明的以外，都是服务端流：连上后立刻收到一条快照，之后数据有变化时服务端会继续推送。服务端每 120 秒正常结束一次流（2026-12-14 实测）。

这里的「数据有变化」是指车上报了新数据（2026-12-15 实测）：

- 从车上报（数据里的时间）到推送到达，实测 0.2–0.4 秒。别的客户端发的指令引起的上报，也会推过来。
- 车只在特定时机上报，例如执行远程指令之后、熄火时。在车上直接操作（用钥匙上锁或解锁、开关车门或尾门）不会马上上报，官方 App 也看不到这些变化。
- `UpdateStatus` 能让车立刻上报一次。

| 方法 | 数据（字段号） | 说明 |
|---|---|---|
| `services.vehiclestates.exterior.ExteriorService/GetExterior` | 中控锁 2（1 开 / 2 锁）；四门 3–6；四窗 7–10；引擎盖 11；尾门 12；油箱盖 13；天窗 14；防盗警报 15（1 正常 / 2 触发）；尾门锁 16（定义里有） | 车门车窗的取值：1 开、2 关、3 半开。实测车辆不发送油箱盖字段 |
| `services.vehiclestates.fuel.FuelService/GetFuel` | 续航公里 2；平均油耗 3；油量 4；续航英里 5；自动清零的平均油耗 6（定义里有） | |
| `services.vehiclestates.odometer.OdometerService/GetOdometer` | 总里程（米）2；小计里程 A/B 3/4；平均速度 5 | 字段 6–8 不发（定义里是自动清零的平均速度、充电后里程、充电后平均速度）。车上报时会推送（实测） |
| `services.vehiclestates.availability.AvailabilityService/GetAvailability` | 在线状态 3；不可用原因 4；使用模式 5 | 没有字段 2。使用模式枚举：ABANDONED / INACTIVE / CONVENIENCE / ACTIVE / DRIVING / ENGINE_ON / ENGINE_OFF，实测熄火时为 7（ENGINE_OFF）。不可用原因：1 没有网络 / 2 省电模式 / 3 使用中 / 4 正在安装升级 / 5 被盗追踪 / 6 维修模式。实测点火后 1 秒内变成「使用中」，熄火后恢复在线；这期间照样能执行刷新指令 |
| `services.vehiclestates.engineremotestart.EngineRemoteStartService/GetEngineRemoteStart` | 发动机运行状态 2（1 关 / 2 启动中 / 3 运行 / 4 停止中）；错误 3；开始 / 结束时间 4/5 | 错误取值 0–16，见下文「远程启动失败」。官方 App 只把 3 显示为「运行中」，其他都是「未运行」；错误只在车端状态时间后约 5 分钟内提示 |
| `services.vehiclestates.precleaning.PreCleaningService/GetPreCleaning` | 运行状态 6（1 运行 / 2 关闭 / 3 等待）；启动原因 7（1 远程 / 2 车内手动）；开始 4；预计结束 5；剩余分钟 11；错误 13（1 一般错误 / 2 被中断）。定义里还有：上个周期完成 2、测量时间 3、上个周期有效 8 | 不发 AQI（9）和 PM2.5（10），实测也没发过 2、3、8。没有字段 12。从没运行过时数据为空；运行过一次以后，一直返回最后一个周期。用指令停止后错误为空（实测一次）；车端提前结束时错误为 2，并一直留在最后一个周期里。官方 App 只在状态时间后 30 秒内显示「运行中断」，之后显示「未运行」 |
| `services.vehiclestates.health.HealthService/GetHealth` | 距保养小时 2、天数 3、公里 4；保养提醒 5；制动液 6、冷却液 7、机油 8；四轮胎压警告 9–12；玻璃水 13；灯光警告 14–28 和 30–37（没有 29）；12 V 电池警告 38；四轮胎压 kPa 39–42 | 实测车辆不发胎压 kPa、灯光警告、12 V 电池警告。天数不是每天更新。车上报时会推送（实测），集成用这个 |
| `services.vehiclestates.health.HealthService/GetLatestHealth` | 同上 | 一元调用，旧版官方 App 用；新版改用上面的流 |
| `services.vehiclestates.battery.BatteryService/GetBattery` | 电量 % 2；续航公里 4、英里 8；充满分钟数 5；充电枪连接 6；充电状态 7；充电功率（瓦）10；充电电流（安）11；平均电耗（kWh/100 km）：手动 3、自动 12、上次充电后 13 | 汽油车为空。没有在新能源车上实测，见下文「电量和充电」 |
| `services.vehiclestates.parkingclimatization.ParkingClimatizationService/GetParkingClimatization` | 运行状态 2（1 运行 / 2 关闭 / 3 等待）；剩余分钟 3；错误 4（可以有多个）；警告 5；通风 6；车内温度 7；设定温度 8；座椅加热 9–12（左前、右前、左后、右后）；方向盘加热 13；开始 14；启动原因 15；预计结束 16 | 实测车辆不支持远程空调，只回状态 2（关闭）。见下文「远程空调」 |
| `dtlinternet.DtlInternetService/StreamLastParkedLocations`（位置主机，请求 `{1: VIN}`） | VIN 1；位置 2 `{1: 经度, 2: 纬度, 3: 时间}` | 最近一次停车的位置，和行车日志里最后一段行程的终点一致（实测）。新版官方 App 用这个，集成也用这个。坐标是 GCJ-02，集成里转换成 WGS-84 |
| `dtlinternet.DtlInternetService/StreamLastKnownLocations`（位置主机，请求 `{1: VIN}`） | 经度 2、纬度 3。定义里还有：VIN 1；时间戳 4（uint64，单位未确认）；位置 5 `{1: 经度, 2: 纬度, 3: 时间}` | 旧版官方 App 用。坐标是 GCJ-02 |
| `voc_subscriptions.VocSubscriptions/GetPremiumSubscription`（请求 `{1: VIN}`） | 订阅类型、起止日期 | 一元调用 |
| `car_preferences.CarPreferences/GetPreferences`（请求 `{1: VIN}`） | `{1: {1: 车辆昵称}}` | 一元调用。昵称是用户在 App 里给车起的名字，集成用它做设备名。`UpdatePreferences` 改昵称（`{1: VIN, 2: {1: 昵称}}`），集成不用 |

### 电量和充电

按官方 App 的定义和做法整理，没有在新能源车上实测。

- App 逐个判断数字有没有发：没发的显示「--」，发了 0 就显示 0；平均电耗是负数时也显示「--」。车不发某个值时，服务端是不带这一项还是发 0，没有实测过。
- 充电枪连接（6）：1 已连接 / 2 未连接 / 3 故障。
- 充电状态（7）：1 充电中 / 2 空闲 / 3 已预约 / 4 放电 / 5 错误 / 6 智能充电 / 7 已完成 / 8 智能充电暂停。App 先看充电枪：未连接显示「未插枪」，故障显示「充电中断」，已连接才看充电状态；空闲显示「已插枪」，两种智能充电没有对应的文字。
- 充满分钟数（5）：App 只在充电中显示，加上当前时间，写成「预计完成于」。车设了充电上限时，这个时间算到上限还是算到充满，还不知道。
- 平均电耗和油耗一样分三种：手动清零后、上次行程（自动）、上次充电后，各看一个能力标志，见「能力表」。
- 定义里还有：充电类型 17（1 无 / 2 交流 / 3 直流 / 4 无线）、充电电压 18、充电桩供电状态 26、总能耗 14–16 及其分项 20–25、到目标里程和最低电量的分钟数 9 和 19。App 不用。

### 其他服务

集成目前都不用下面这些服务。

状态主机上的，实测车辆返回空数据：

- `ota_mobcache.OtaDiscoveryService/GetSoftwareInfo`
- `ota_mobcache.SchedulerService/GetSchedule`

位置主机上的（官方 App 的做法）：

| 服务 | 用途 | 验证情况 |
|---|---|---|
| `weather.WeatherService/GetWeatherReport` | 天气 | 官方 App 在国内能收到回包 |
| `chronos.services.v1.ParkingClimateTimerService` | 空调定时 | 官方 App 在国内能收到回包（`GetTimers`） |
| `senpai.SenpaiService/SendPoi` | 把目的地发到车机导航 | 国内有这个服务，没有实际发送过 |
| `chronos.services.v1.TargetSocService` | 充电上限 | 没有实测 |
| `chronos.services.v1.AmpLimitService` | 充电电流限制 | 没有实测 |
| `chronos.services.v1.ChargeLocationService` | 充电地点 | 没有实测 |
| `chronos.services.v2.GlobalChargeTimerService` | 充电定时 | 没有实测 |

- 前三个发到状态主机会返回 gRPC 12（消息 `RNF`）。这是发错了主机，不是国内没有部署。
- `SendPoi` 按官方 App 的定义整理：
  - 请求是 `{1: {1: ID, 2: VIN}, 2: {1: 纬度（double）, 2: 经度（double）, 3: 名称}}`；
  - 回包是服务端流 `{1: ID, 2: VIN, 3: 状态, 4: 状态文字, 5: 时间戳}`；
  - 能力表里 `supportsSendNavigationDestination` 为 true 的车才有这个功能；
  - 坐标用 GCJ-02 还是 WGS-84，还没有确认。

## 车控指令

服务 `invocation.InvocationService`，都是服务端流。请求体的字段 1 都是头部 `{1: VIN}`，下表只列其余字段。除 UpdateStatus、PreCleaning 和 Unlock 外，请求体按官方 App 的定义整理，还没有实测。

| 方法 | 请求体其余字段 | 说明 |
|---|---|---|
| `Lock` | 2：上锁方式（0 普通 / 1 降低防护等级） | 回包字段 2 是上锁错误（1 有车门开着），官方 App 不用这个字段。失败的情况见下文「上锁失败」 |
| `Unlock` | 2：解锁方式（0 默认 / 1 只开尾门） | 回包字段 2 是「准备解锁」的截止时间（毫秒时间戳），见下文 |
| `HonkFlash` | 2：0 鸣笛加闪灯 / 1 只鸣笛 / 2 只闪灯 | 官方 App 只用 0 和 2 |
| `WindowControl` | 2：1 全开 / 2 全关 | 官方 App 里有车窗开着时只能全关，都关着时只能全开 |
| `TailgateControl` | 2：1 打开 / 2 关闭 | 官方 App 只用打开，并提示要手动关闭；尾门已经打开时不给这个操作 |
| `EngineStart` | 2：启动（bool）；3：运行分钟数（uint32） | 停止发动机也用这个方法：`start: false`，不带分钟数。官方 App 可选 1–15 分钟，默认 8 分钟 |
| `UpdateStatus` | 无 | 让车立刻上报一次状态 |
| `PreCleaning` | 2：true 启动 / false 停止 | |
| `ClimatizationStart` | 2：启动（固定为 true）；3：车内温度（float，摄氏度）；4–7：右前、左前、右后、左后座椅加热；8：方向盘加热 | 加热档位 1 关、2–4 一到三档。要带哪些值见下文「远程空调」。实测车辆返回 gRPC 9「Remote climate start is not supported by car」 |
| `ClimatizationStop` | 无 | 同上 |

官方 App 的指令定义里没有 `SunroofControl`（App 只有「是否支持天窗控制」的标志），集成暂不实现天窗控制。

回包是 `{1: {1: 指令 ID, 2: VIN, 3: 状态, 4: 状态文字, 5: 毫秒时间戳（uint64）}}`。状态取值如下：

| 值 | 名称 | 含义 |
|---|---|---|
| 0 | UNKNOWN_ERROR | 未知错误。proto3 不发送 0，所以缺省就是这个值 |
| 1 | SENT | 已发出，进行中 |
| 2 | CAR_OFFLINE | 车辆离线 |
| 3 | RETRYING | 重试中，进行中（实测没有见过） |
| 4 | DELIVERED | 已送达车辆，进行中（状态文字为 `DELIVERED_TO_VEHICLE`） |
| 5 | DELIVERY_TIMEOUT | 送达超时 |
| 6 | SUCCESS | 成功 |
| 7 | RESPONSE_TIMEOUT | 车辆响应超时 |
| 8 | UNKNOWN_CAR_ERROR | 车端未知错误。实测开着车门上锁时回的是它，见下文「上锁失败」 |
| 9 | NOT_ALLOWED_PRIVACY_ENABLED | 车辆开启了隐私模式 |
| 10 | NOT_ALLOWED_WRONG_USAGE_MODE | 当前使用模式不允许 |
| 11 | INVOCATION_SPECIFIC_ERROR | 指令相关错误。上锁时官方 App 当作有车门开着 |
| 12 | NOT_ALLOWED_CONFLICTING_INVOCATION | 与正在执行的指令冲突 |

一次指令的流程是 SENT → DELIVERED → 最终状态，收到最终状态后服务端立刻结束这条流。实测耗时：

| 指令 | SENT → DELIVERED | → SUCCESS | 合计 |
|---|---|---|---|
| UpdateStatus | 5.2 s | 8.0 s | 13.5 s |
| 空气净化启动（第一次） | 4.0 s | 6.0 s | 10.0 s |
| 空气净化启动（第二次） | 1.3 s | 2.0 s | 3.5 s |
| 空气净化停止 | 1.7–4.2 s | 5.0–6.1 s | 7.8–9.5 s |
| 解锁（准备解锁） | 没有 DELIVERED | 2.0 s | 2.0–2.2 s |

### 远程启动失败

`EngineStart` 的回包没有说明失败原因的字段，只有上面的通用状态。原因在 `GetEngineRemoteStart` 流的错误字段里：

| 值 | 原因 | 值 | 原因 |
|---|---|---|---|
| 1 | 已经连续远程启动两次，要先用钥匙启动一次 | 9 | 油量过低 |
| 2 | 车没锁 | 10 | 蓄电池电量过低 |
| 3 | 钥匙在车内 | 11 | 蓄电池电量和油量过低 |
| 4 | 车门开着 | 12 | 充电线已连接 |
| 5 | 引擎盖开着 | 13 | 发动机冷却故障 |
| 6 | 不在 P 挡 | 14 | 电池冷却故障 |
| 7 | 车内有人 | 15 | 需要保养或维修 |
| 8 | 踏板被踩下 | 16 | 其他 |

官方 App 在指令有了最终状态（成功或失败）之后才看这个字段，执行期间收到的状态不处理。

### 远程空调

按官方 App 的做法整理，没有在支持的车上实测。

- App（安卓版）只有启动和停止，不能设温度和加热。启动时把车在状态里报的设定温度、座椅和方向盘加热原样发回去，每一项都发，值是 0 也发；还没收到过状态时用 20 ℃、加热全关。
- App 不预先检查任何条件，能不能启动由车决定。车内手动启动、定时启动也会出现在同一份状态里。
- App 只把「运行」（1）当作在运行，「等待」（3）显示为未运行。
- 和远程启动一样，指令回包没有失败原因，原因在状态的错误字段里。有多个时，App 按下表的顺序取第一个：

| 顺序 | 值 | 原因 |
|---|---|---|
| 1 | 1 | 油量低 |
| 2 | 2 | 电量低 |
| 3 | 3 | 没接通充电电源 |
| 4 | 5 | 需要保养 |
| 5 | 7 | 持续故障 |
| 6 | 6 | 暂时不可用 |
| 7 | 8 | 达到最长运行时间 |
| 8 | 4 | 不需要启动：车内温度已经合适。App 当作提示，不算失败 |

- 运行时间：有开始时间（14）就显示从几点开始，没有才显示剩余分钟（3）。App 不用预计结束时间（16）。

### 解锁和「准备解锁」

有些车远程解锁后不会马上开锁，而是进入「准备解锁」：

- 回包是 SENT → SUCCESS，SUCCESS 的状态文字是 `WAITING_FOR_PULL_TRUNK_HANDLE`，`UnlockResponse` 的字段 2（`ready_to_unlock_until`）是截止时间，等于 SUCCESS 的时间戳加 120 秒。
- 截止前有人拉动后备箱把手，车才解锁；否则车保持上锁。
- 车的门锁状态在这期间不变，门锁状态流里也没有「准备解锁」这个状态。这期间车不上报状态；窗口结束后约 5 秒，车会主动上报一次（车外状态和油量各推送一次）。状态流重开时的快照带的是更早那次上报的时间。
- 窗口内再发 `Unlock`：仍是 SUCCESS，但状态文字是 `SERVICE_ALREADY_ONGOING`，截止时间是这次 SUCCESS 加 120 秒。车并不延长窗口，仍在第一次的截止时间结束（实测窗口结束后的上报在第一次截止后 4–6 秒，第二次截止后没有上报）。
- 窗口内发 `Lock`：回包停在 DELIVERED（`DELIVERED_TO_VEHICLE`），车不执行也不给最终状态，窗口结束后也没有。
- 官方 App 收到这样的回包后显示「准备解锁」，提示「在2分钟内拉动后备箱把手以解锁您的Volvo汽车」，到截止时间提示「您的Volvo不能解锁。」。窗口内 App 的按钮仍是「解锁」（车报已上锁），可以再点；App 不处理 `SERVICE_ALREADY_ONGOING`，会按新的截止时间重新倒计时。这个状态只来自指令回包，所以别的客户端发的解锁，App 里看不到。
- `ready_to_unlock_until` 为 0 时，车直接解锁，门锁状态流会推送已解锁。

### 上锁失败

- 官方 App 只看最终状态：
  - INVOCATION_SPECIFIC_ERROR 提示「由于有一扇或多扇车门打开，您的Volvo汽车无法锁定」；
  - 其他失败一律提示「您的Volvo不能锁定。」。
- 实测开着驾驶位车门上锁（2026-12-15）：
  - 发出约 17 秒后只收到一条 UNKNOWN_CAR_ERROR，之前没有 SENT 和 DELIVERED。
  - 车其实锁上了其他车门并设防（后视镜折叠、灯闪），随后上报中控锁未上锁、那扇车门打开。这时碰车门会触发报警。
  - 换成官方 App，也只会提示「您的Volvo不能锁定。」。
- 集成的提示：INVOCATION_SPECIFIC_ERROR 是「无法上锁：有车门开着」；上锁时的 UNKNOWN_CAR_ERROR 是「车没能上锁」，并提醒关好车门、尾门和引擎盖再试。其他失败用通用的原因（例如「车辆离线」）。

## 能力表（REST）

```
GET https://cepmobtoken.prod.c3.volvocars.com.cn/car-information/car
Authorization: Bearer <token>
```

返回一个列表，账号下每辆车一项，用 `vin` 区分。官方 App 靠它决定显示哪些功能：

- 约 120 个 `supports…`、`reports…` 开头的布尔值，例如 `supportsAirPurification`、`supportsRemoteWindowControl`、`supportsRemoteTrunkControl`、`supportsEngineRemoteStart`、`supportsDrivingJournal`、`reportsAvgSpeed`。
- `supportsDirectUnlock`：为 false 的车，远程解锁后进入「准备解锁」（在一辆车上核对过）。
- `engineType`：`PETROL`、`PETROL_HYBRID` 或 `ELECTRIC`。App 按它决定显示油量、电量还是两个都显示；不认识的值当作纯电。
- 平均电耗：`reportsAvgElectricConsumption`（手动）、`reportsAvgElectricConsumptionLastTrip`（自动）、`reportsAvgElectricConsumptionLastCharge`（上次充电后）。
- `supportsParkingClimatization`：有没有远程空调。
- `supportsChargingFunctions`：有没有充电设置。为 false 的车也可能有电量。
- `fuelTankVolume`：油箱容积（升）。App 首页的油量条是剩余油量除以它。
- 其他数值，例如 `unlockDurationSeconds`（准备解锁的时长）、`airPurificationFixedRuntimeMinutes`。
- 响应带 `ETag`，可以用 `If-None-Match` 查询有没有变化。

令牌无效时回 HTTP 401（行车日志也一样）。

## 行车日志（REST）

```
GET https://cepmobtoken.lbs.prod.c3.volvocars.com.cn/journallog-trip-api/vehicles/{vin}/trips?quantity=N&tripsWithoutLocations=INCLUDE
Authorization: Bearer <token>
```

回包结构：

```
{trips: [{id, category, name, userNotes,
          tripDetails: [{distance（米）, fuelConsumption（升）,
                         startOdometer / endOdometer（米）, startTime / endTime（毫秒）,
                         startPosition / endPosition {lat, lon, city, region, streetAddress, …}}]}]}
```

- 请求头带 `vin`。
- 行程从新到旧排列，`quantity` 取最近的几段。几十米的短距离移动可能不记成行程。`tripDetails` 的第一项是整段行程；用户在 App 里合并过的行程，后面还有合并前的各段，不能把所有项加起来。官方 App 的时长取各段之和，不含中间停车的时间。
- 官方 App 用 `startDate`、`stopDate`（例如 `2026-01-01T00:00:00Z`）加 `quantity=0` 取一段时间内的全部行程。

App 运行时从云端配置的 `c3Lbs.url` 取这个地址。但云端配置按来源 IP 返回区域，不可靠，所以集成里直接写死国内位置主机。

## 常见 gRPC 状态

| 状态 | 场景 | 处理 |
|---|---|---|
| 0 OK，流存活 120 秒后结束 | 状态流的正常结束 | 立刻重开 |
| 1 CANCELLED，消息 `RST_STREAM closed stream. HTTP/2 error code: INTERNAL_ERROR` | 网关重置了这条流（实测在第 46 秒出现过一次） | 稍等后重开。官方 App 对 CANCELLED 不重开，我们要重开 |
| 9 FAILED_PRECONDITION | 车辆不支持这个功能 | 不再重试，隐藏或禁用对应实体 |
| 12 UNIMPLEMENTED（`RNF`） | 这台主机上没有这个方法：可能发错了主机，也可能国内没有部署 | 不再重试 |
| 16 UNAUTHENTICATED | 令牌失效 | 官方 App 不处理这个状态（下次调用前令牌快过期了才刷新）。集成会刷新一次令牌再重连，刷新后仍被拒才要求重新登录 |
