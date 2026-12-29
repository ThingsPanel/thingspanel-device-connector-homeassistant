# W33 MELCloud Home 已授权设备 → ThingsPanel（MQTT 只读复用，非原生插件）

> **这是已有 HA 用户的兼容备选，不是默认接入方式。** 不建议仅为 ThingsPanel 安装 HA。若已有兼容 MAC-568IF-E / MAC-578IF-E / MAC-588IF-E，优先确认[厂商 ECHONET Lite 直接局域网方案](https://mitsubishi-electric.co.nz/wifi/learn_echonet.aspx)，ThingsPanel 的空调支持正在开发、尚未发布。商用空调优先核对设备型号支持的 BACnet/Modbus 原生接口。

## 已核实、未核实
- Home Assistant 官方 MELCloud Home 2026.7 集成支持 Mitsubishi Electric ATA 空调和 ATW/Ecodan 热泵。它和 Classic MELCloud 是不同云服务。仅适用于客户已经使用并合法授权、维护该 HA 集成；本指南不收集云密码，不复制任何厂商登录。厂商官方 FAQ 对第三方账号密码共享有约束；仅复用已有合法、用户授权的 HA 本地状态，不保证厂商商业转售许可。
- ThingsPanel 既有 HA 插件 1.0.0（installer signed catalog source 0b3240e060def50e124495f478a79ea9d1809ab0）发现 light/switch/sensor/binary_sensor，状态数据 ha_state/ha_observed_at。它已能覆盖 MELCloud Home 多数传感器，故无需重复 connector；climate/number/water_heater 不在该版本发现范围。其 stock HA 长期访问 token 仍走 voucher（明文凭据风险），故本交付不推荐将 HA 管理 token 放入普通共享平台。
- 更窄路径复用 ThingsPanel **现有 MQTT 直连接入**，由客户自己的 HA 已获授权集成向隔离 ThingsPanel 设备 broker 发送观测数据。不是新插件、不是厂商原生云 API、现有设备模板已正式上架（非独立连接器）；不配置控制、订阅命令、写入热泵或保护参数。之前市场快照与已存在的 HA connector 与本用途不能重复建设。已通过实际 HA Core 2026.7.0 与 CE 1.4.10/backend 1.4.9 的隔离合成遥测验收；无真实 MELCloud 云授权或实物。

## 先在客户授权的隔离环境配置
1. 在 HA ≥2026.7 中验证现有 MELCloud Home 集成正常、设备属于客户且数据许可明确；从实体列表核对实际 ATA 室温及故障二进制传感器实体 ID。仅示例用 sensor.melcloud_room_temperature、binary_sensor.melcloud_error，真实 ID 通常不同。
2. 在 ThingsPanel 创建独立 MQTT 直连设备与只读物模型：room_temperature_c 数值 单位 °C；unit_error Boolean，无命令/属性写入。按实际平台授权生成独立设备 MQTT 身份并设置合理上线状态超时，不假设连接状态等于设备在线。HA MQTT 集成只能配置一个主要 Broker；**不要替换客户现有 MQTT broker**。仅当客户专用 HA 实例/已配置同一授权 broker、设备唯一身份以及 topic ACL 验证时，使用该示例。否则由客户本地受控桥接器（独立账号+ACL、过滤设备和遥测 topic）转发；该桥接器此处不提供，不建议未经授权改 broker。
3. 客户操作 HA 官方 MQTT 集成设置，使用 ThingsPanel TLS endpoint、专用设备账号和仅许可 devices/telemetry 发布的权限；凭据保存在 HA 自己的合法秘密存储，不粘贴到本指南、市场、ThingsPanel 第三方 voucher 或 YAML。在 MQTT 集成选项关闭 discovery、birth message 和 will message，避免专用遥测身份发布其他主题或订阅发现通配符。实际平台若无法提供最小权限/可信 TLS，此路径停止。不可让共享账户发送其他设备数据或命令。
4. 首先在 HA 模板开发者工具粘贴 ata-payload.jinja，替换两处 entity ID，验证输出如 {"room_temperature_c":21.25,"unit_error":false}。数值 0 保留；unknown/unavailable/非数、错误单位、未来时间戳或 HA 本地最近写入超过30分钟会单点省略，两点均无效则不发。HA 2026.7.0 官方 ATA 室温和故障实体继承 CoordinatorEntity，默认 always_update=true；因此采用 last_reported 而非值发生变化才更新的 last_updated。fresh 只指 HA 本地状态写入，不证明厂商实时测量或设备物理在线。故障实体静止不能阻止新鲜室温上报；过期故障不补 false，平台旧值应结合各点最后时间查看。实际场景应按实体更新特性调整并区分网络、HA、云可达性；不要用 fixtures 默认替换真实观察。
5. 可将 ata-automation.example.yaml 导入 HA 自动化 YAML 编辑器（不是 ThingsPanel 原生模板），变量 payload 必须输出原生映射（不要提前 to_json；含 JSON true/false 时 HA 的 literal_eval 会保留字符串），仅在 mqtt.publish 时 to_json；验证当前版本确实是映射值，condition 会拒绝空映射/非映射；再检查 HA trace、ThingsPanel 实际 QoS1 当前/历史等。示例每5分钟最多1条，不保留消息，只有 read-only MQTT publish；如果不满足、安全验证未做、或 HA 有既有 broker，保持禁用。由客户授权操作自己的配置，不应自动启用。实际 HA automation runtime → 官方 CE MQTT → 租户实时与历史数据已通过 [测试](https://github.com/ThingsPanel/thingspanel-device-connector-homeassistant/actions/runs/52482380749)，21.25/false、0/true 均精确回读，无效状态不发送。该测试模拟 HA 实体，不是实际云设备。
6. ATW 热泵可按相同方式另行选真实 zone_1/zone_2 room temperature、tank water temperature、operation status；月能耗仅支持计量设备且月初UTC清零，不能误作累计电量。尚未做 ATW 多点模板/实际设备测试；不要凭空填点名/字段、下发温控或使用任何写权限。

## 数据与安全口径
该方案只演示已授权 ATA 房温和故障两个测点；不是直接 MELCloud API，不承担控制、报警接收保证、厂商订阅费或商业发布。HA/MQTT 本地配置可以按客户实际政策提供集成服务；不得代替独立厂商 API 条款与商业授权核验。W33 原生厂商云接口及真实设备验收保持未完成。

资料：
- https://www.home-assistant.io/integrations/melcloud_home/
- https://github.com/home-assistant/home-assistant.io/blob/current/source/_integrations/melcloud_home.markdown
- https://www.home-assistant.io/integrations/mqtt/
- https://www.home-assistant.io/docs/templating/
- https://github.com/ThingsPanel/thingspanel-device-connector-homeassistant/tree/0b3240e060def50e124495f478a79ea9d1809ab0
