# ZWRT 固件自动编译（ZTE / Skyworth / CMDC / STAR 光猫）

本仓库用 GitHub Actions 定时编译三条上游源码线，面向 **ZX279133 / ZX279132** 系列 SoC 的 PON 光猫（ONU）与网关。每 6 小时巡检上游，源码有更新才编译。源码随每次固件 Release 一起发布，上游删库后仍可用最后一份源码自行编译。

- **第一条线**：上游 [`fxfall/ZWRT`](https://github.com/fxfall/ZWRT)（`next` 分支），workflow `.github/workflows/build.yml`，Release 前缀 `zwrt-`。
- **第二条线**：上游 [`Heroicus/ZWRT-G100S-17N3`](https://github.com/Heroicus/ZWRT-G100S-17N3)（`main` 分支，FerroOS 铁核 / iStoreOS 25.12），workflow `.github/workflows/build-g100s.yml`，Release 前缀 `g100s-`。
- **第三条线**：上游 [`destan19/zwrt-g100s-fcm`](https://github.com/destan19/zwrt-g100s-fcm)（`zwrt-fcm-25.12` 分支，Heroicus ZWRT-G100S 纯净基线 + FanchmWrt patch），workflow `.github/workflows/build-g100s-fcm.yml`，Release 前缀 `g100s-fcm-`。

## 第一条线：fxfall/ZWRT 支持的光猫型号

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

## 第二条线：Heroicus FerroOS G100S 支持的机型

单内核多 profile 一次编译三版型，平台 ZX279133 + MT7993 Wi-Fi 7。

| 内部代号（device） | 厂商 | 型号与布局 | 备注 |
| --- | --- | --- | --- |
| `zte_g100s-17n3` | ZTE | G100S-17N3 / 512M G100P-17N3 | 464M 可用单区，compat 2.0 |
| `zte_g100p-17n3-256m` | ZTE | 256M 闪存版 G100P-17N3 | 213M 可用单区，compat 1.0 |
| `zte_g100p-17n6` | ZTE | G100P-17N6（512M） | 上游尚未完成实机验收，先跑 RAM 过渡包验证，不要直接写闪存 |

> 第二条线为**第三方镜像构建**：未使用上游官方 APK 签名私钥，产物不等同上游官方签名固件；17N6 与 17N3 即使容量相同也不能互刷。

## 第三条线：destan19 FCM G100S 支持的机型

基于 Heroicus ZWRT-G100S 纯净基线（ImmortalWrt 25.12.1，Linux 7.3.7）合入 FanchmWrt patch（应用过滤、上网控制、流量统计、终端管理、会话数统计、FanchmWrt 主题、harbor 文件管理等）。平台 ZX279133 + MT7993 Wi-Fi 7，单机型编译。

| 内部代号（device） | 厂商 | 型号与布局 | 备注 |
| --- | --- | --- | --- |
| `zte_g100s-17n3` | ZTE | G100S-17N3（兼容 G100P-17N3） | 464M 可用单区；本线上游仅定义此 G100 profile |

> 第三条线同为**第三方镜像构建**：未使用上游官方签名私钥，产物不等同上游官方签名固件。

## 测试状态

"测试"分两层，含义不同，请分开看：

1. **上游源码标注的硬件验证**——作者本人在真机上验证过、写进机型注释的状态。
2. **本仓库 CI 编译验证**——本流水线能否把该机型编译出固件（不等于真机可用）。

### 上游源码标注的硬件验证状态（第一条线）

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

- **第一条线**：见 workflow `.github/workflows/build.yml`，标签格式 `zwrt-<构建日期>-<上游commit短哈希>`，源码快照 `zwrt-src.tar.gz`。
- **第二条线**：见 workflow `.github/workflows/build-g100s.yml`，标签格式 `g100s-<构建日期>-<上游commit短哈希>`，源码快照 `g100s-src.tar.gz`。
- **第三条线**：见 workflow `.github/workflows/build-g100s-fcm.yml`，标签格式 `g100s-fcm-<构建日期>-<上游commit短哈希>`，源码快照 `g100s-fcm-src.tar.gz`。
- **源码随固件发布**：每次编译产出的 Release 同时附带固件与源码快照，不设独立源码镜像 Release。
- **上游不可达时**：从上一个固件 Release 取回本发布线的源码快照继续编译，保证作者删库后仍可自行构建。
- **有更新才编译**：定时运行时与上次本发布线 Release 正文记录的上游 SHA 比对，未变则跳过；手动 / 推送触发强制编译。
- **发布线隔离**：三条线只读取各自前缀（`zwrt-` / `g100s-` / `g100s-fcm-`）的 Release，互不串读 SHA。
- **手动触发**：可在 Actions 页面 Run workflow。

## 相关链接

- 第一条线上游源码：`fxfall/ZWRT`（分支 `next`）
- 第二条线上游源码：`Heroicus/ZWRT-G100S-17N3`（分支 `main`）
- 第三条线上游源码：`destan19/zwrt-g100s-fcm`（分支 `zwrt-fcm-25.12`）
- 本仓库 Release：`zwrt-<日期>-<短哈希>*`、`g100s-<日期>-<短哈希>*` 与 `g100s-fcm-<日期>-<短哈希>*`
