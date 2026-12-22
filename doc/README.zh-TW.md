# gazebo_ros_io

[English](../README.md) · [简体中文](../doc/README.zh-CN.md) · [日本語](../doc/README.ja.md)

本儲存庫是 Gazebo 的 ROS 2 Jazzy I/O 層專案骨架，目前尚未提供橋接器或自訂節點。

規劃中的 Gazebo Harmonic 模擬器映像檔將採用 Ubuntu 24.04 和 OSRF 套件，不含 ROS。獨立的 I/O 層將僅支援 Jazzy，使用 Gazebo Transport 和 `ros_gz_bridge`。自訂節點將使用 Rust 和 `r2r`。

## 主題契約（規劃中） — PLANNED

| 方向 | 主題或資料流 | 用途 |
| --- | --- | --- |
| 發布 | `/clock` | 模擬時間 |
| 發布 | `/joint_states` | 關節狀態回饋 |
| 發布 | 相機影像與 `camera_info` | 影像與校正資訊 |
| 發布 | 深度影像、雷射掃描、點雲、IMU | 場景中現有感測器的資料 |
| 發布 | TF (`/tf`) | 場景可提供的座標系轉換 |
| 訂閱 | `/cmd_vel` | 移動底盤的速度指令 |
| 訂閱 | `/joint_command` | 依名稱指定關節，按驅動模式傳送位置、速度或力矩／力目標值。略過被動關節。 |

[遷移計畫](../SOURCE.md) · [授權條款 (Apache-2.0)](../LICENSE)
