# MELCloud Home ATA 空调遥测（Home Assistant → MQTT）
正式 ThingsPanel 免费设备模板 1.0.0 已上架：[资源中心](https://r.thingspanel.cn/marketplace/f9a6e86d-4b63-4670-a000-841d1876f9fc)。**仅面向已经使用 Home Assistant 且已合法授权 MELCloud 的用户；不建议为接入 ThingsPanel 另外安装 HA。** 复用客户现有 HA 集成和 MQTT 直连。

优先直接接入：厂商明确兼容 MAC-568IF-E / MAC-578IF-E / MAC-588IF-E 的设备可在 Wi-Fi App 启用局域网 ECHONET Lite，无需 HA；ThingsPanel 正在扩展既有 ECHONET 插件的家用空调支持，尚未发布。确认具体型号和固件：[三菱官方说明](https://mitsubishi-electric.co.nz/wifi/learn_echonet.aspx)。商用空调优先使用具体型号支持的原生 BACnet/Modbus 接口。
- 配置/适用范围：[中文指南](GUIDE.md)、[自动化 YAML](ata-automation.example.yaml)、[开发者模板](ata-payload.jinja)。
- 原生模板：[模型定义](native-create-draft.json)；[精确审核回执](PUBLICATION.json)。
- [原版平台和实际 HA Core 合成验收](ACCEPTANCE.txt)（[CI 52486682120](https://github.com/ThingsPanel/thingspanel-device-connector-homeassistant/actions/runs/52486682120)）。实际创建原生发布快照、独立租户导入、绑定、实时及历史遥测，独立单点无效与静止重报语义均通过。模拟 HA 实体，未访问真正厂商云、未进行实机或设备控制验收。
- 现有 HA 连接器二进制未修改；此目录只是配置、物模型与复用指南。不得把 HA 本地状态报告视作厂商测量时间或物理设备在线。
