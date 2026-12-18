# ZWRT 固件自动编译（ZTE / Skyworth / CMDC / STAR 光猫）

本仓库用 GitHub Actions 定时编译上游 [`fxfall/ZWRT`](https://github.com/fxfall/ZWRT)（`next` 分支），面向 **ZX279133 / ZX279132** 系列 SoC 的 PON 光猫（ONU）与网关。每 6 小时巡检上游，源码有更新才编译。源码随每次固件 Release 一起发布，上游删库后仍可用最后一份源码自行编译。

## 支持的光猫型号

共 **17 款**，全部来自上游 `target/linux/zte/image/` 下 `TARGET_DEVICES +=` 的实际机型定义。

| 内部代号（device） | 厂商 | 型号 | 类型 | 平台 |
| --- | --- | --- | --- | --- |
| `zte_f7005mv3` | ZTE | ZXHN F7005MV3 | PON 光猫 | ZX279133 |
| `zte_f7005tv3` | ZTE | ZXHN F7005TV3 | PON 光猫 | ZX279133 |
| `zte_f7015tv3` | ZTE | ZXHN F7015TV3 | PON 光猫 | ZX279133 |
| `zte_f7015uv3b` | ZTE | ZXHN F7015UV3b | PON 光猫 | ZX279133 |
| `zte_f7615mv3` | ZTE | ZXHN F7615MV3 | PON 光猫（Wi-Fi 6） | ZX279133 |
| `zte_f7615mv30` | ZTE | ZXHN F7615MV30 | PON 光猫（Wi-Fi 6） | ZX279133 |
| `zte_f7615uv3b` | ZTE | ZXHN F7615UV3b | PON 光猫（FTTR 主网关） | ZX279133 |
| `zte_g7615` | ZTE | ZXHN G7615 | PON 光猫（FTTR） | ZX279132 |
| `zte_g7615av5` | ZTE | ZXHN G7615AV5 | PON 光猫（FTTR 主网关） | ZX279133 |
| `zte_g7615v2` | ZTE | ZXHN G7615V2 | PON 光猫（FTTR 主网关） | ZX279133 |
| `zte_g7715v5` | ZTE | ZXHN G7715V5 | PON 光猫 | ZX279133 |
| `skyworth_sk-d840n` | Skyworth | SK-D840N | PON 光猫（中国移动） | ZX279133 |
| `skyworth_sk-d849n-cu` | Skyworth | SK-D849N CU | PON 光猫（中国联通） | ZX279133 |
| `cmdc_hx5-9salite` | CMDC | HX5-9saLite（OEM F627 V6.0） | PON 光猫 | ZX279133 |
| `star_sg350h` | STAR | SG350H | PON 光猫 | ZX279133 |
| `zte_zxslc-sr1010` | ZTE | ZXSLC SR1010 | 交换路由（DSA，非 PON） | ZX279133 |
| `zte_zxslc-sr1010-max` | ZTE | ZXSLC SR1010（大容量布局） | 交换路由（DSA，非 PON） | ZX279133 |

> 说明：`zte_zxslc-sr1010` 与 `-max` 是同一型号 ZXSLC SR1010 的两种 flash 布局，不是两台不同设备。前 15 款为 PON 光猫，后 2 款为不带 PON 的交换路由机型。

## 测试状态

"测试"分两层，含义不同，请分开看：

1. **上游源码标注的硬件验证**——作者本人在真机上验证过、写进机型注释的状态。
2. **本仓库 CI 编译验证**——本流水线能否把该机型编译出固件（不等于真机可用）。

### 上游源码标注的硬件验证状态

以下状态来自上游 `fxfall/ZWRT` 的 README 与机型注释，是作者对每款设备真机验证情况的原始标注，本仓库不另行判断。

| 机型（device） | 型号 | 上游标注的验证状态 |
| --- | --- | --- |
| `zte_g7715v5` | ZXHN G7715V5 | ✅ 持久化已实机验证 |
| `zte_g7615av5` | ZXHN G7615AV5 | ✅ 已完成实机测试验收（Wi-Fi 1000s 压测、2.5G、Combo PON） |
| `zte_f7615mv30` | ZXHN F7615MV30 | ✅ 已实机验证刷机 / Wi-Fi / USB（O5 光口待带纤实测） |
| `zte_f7615uv3b` | ZXHN F7615UV3b | 🔶 测试 / 实机验证中 |
| `zte_g7615` | ZXHN G7615 | ⚠️ 测试 / 未实机验证；暂仅出 initramfs.itb |
| `zte_f7615mv3` | ZXHN F7615MV3 | ⚠️ 测试机型 / 未实机验证；暂仅出 initramfs.itb（全闪存只读保护，待核验 SPI-NAND 与 U-Boot） |
| `zte_f7615v2` | ZXHN G7615V2 | ⚠️ 测试 / 未实机验证 |
| `zte_f7015uv3b` | ZXHN F7015UV3b | ⚠️ 测试 / 未实机验证 |
| `skyworth_sk-d849n-cu` | SKYWORTH SK-D849N CU | ⚠️ 测试 / 未实机验证 |
| `zte_zxslc-sr1010` | ZXSLC SR1010 | 上游未标注真机验证结论（定义齐备、纳入编译） |
| `zte_zxslc-sr1010-max` | ZXSLC SR1010 Max | 上游未标注真机验证结论 |
| `star_sg350h` | STAR SG350H | 上游未标注真机验证结论 |
| `cmdc_hx5-9salite` | CMDC HX5-9saLite | 上游未标注真机验证结论 |
| `zte_f7005mv3` | ZXHN F7005MV3 | 上游未标注真机验证结论 |
| `zte_f7005tv3` | ZXHN F7005TV3 | 上游未标注真机验证结论 |
| `skyworth_sk-d840n` | SKYWORTH SK-D840N | 上游未标注真机验证结论 |
| `zte_f7015tv3` | ZXHN F7015TV3 | 上游未标注（该机型有独立定义与 DTS，但上游 README 机型表未列出） |

> **固件 ≠ 机型数**：17 款机型中，`zte_g7615` 与 `zte_f7615mv3` 目前只产出 `initramfs.itb` 内存引导镜像（刷机需先自行验证），其余 15 款产出 `squashfs-sysupgrade.bin` 可刷固件 + `initramfs.itb`。所以严格说"可刷固件"目前是 15 款，不是 17 款。

### 本仓库 CI 编译验证状态

<!-- CI_STATUS_START -->
编译验证进行中，结果稍后更新。
<!-- CI_STATUS_END -->

## 编译与发布规则

- 见 workflow `.github/workflows/build.yml`。
- **源码随固件发布**：每次编译产出的 Release（标签格式 `zwrt-<构建日期>-<上游commit短哈希>`，如 `zwrt-2026.12.18-7ed52d73`）同时附带固件与源码快照 `zwrt-src.tar.gz`。不设独立源码镜像 Release。
- **上游不可达时**：从上一个固件 Release 取回源码快照继续编译，保证作者删库后仍可自行构建。
- **有更新才编译**：与上次固件 Release 正文记录的 `upstream_sha` 比对，未变则跳过本轮。
- **手动触发**：可在 Actions 页面 Run workflow。

## 相关链接

- 上游源码：`fxfall/ZWRT`（分支 `next`）
- 本仓库 Release：`zwrt-<日期>-<短哈希>*`
