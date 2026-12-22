# gazebo_ros_io

[English](../README.md) · [简体中文](../doc/README.zh-CN.md) · [日本語](../doc/README.ja.md)

Jazzy 側車容器透過主機網路執行 `ros_gz_bridge`，與 Gazebo Harmonic 通訊。內附的 YAML 對應整合測試場景。如需替換，請在啟動前掛載完整的 YAML，並將 `GZ_BRIDGE_CONFIG` 設為容器內的路徑。

各容器應使用相同設定。以下是側車的預設值，覆寫時須同時提供四項。每個模擬應使用不同的網域（1–232）與分區。只有明確指定 `SUBNET` 才會擴大 ROS 探索範圍，Gazebo 仍使用回送介面。

```sh
ROS_DOMAIN_ID=73
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
GZ_PARTITION=gazebo_ros_io
GZ_IP=127.0.0.1
```

兩個 ROS 容器都使用映像內的 UDPv4 設定檔與 `--ipc=none`。Jazzy 在 `LOCALHOST` 模式下會加入共享記憶體，因此停用 IPC 時 Fast DDS 會記錄 SHM 註冊錯誤。測試會確認 UDP 實際接收資料、模型移動，以及另一個網域未收到訊息。 在 `LOCALHOST` 模式下，若存在 `/dev/shm`，ROS 初始化會中止。

```sh
docker build -t gazebo_ros_io:bridge sidecar
docker run --rm --network host --ipc=none gazebo_ros_io:bridge
```

在儲存庫根目錄指定支援 `gz-up headless` 的本機映像並執行測試。測試不會下載模擬器映像。

```sh
GZ_IMAGE=local/gazebo-de9ff0dc:stream bash test/integration/run.sh
```

預設為 `IT_RENDERER=software`（llvmpipe）。在提供 `/dev/dxg` 和 `/usr/lib/wsl` 的 WSL 環境中，可設定 `IT_RENDERER=d3d12` 啟用硬體算繪。測試會印出 Gazebo 的 Ogre2 算繪器。選項無效、找不到算繪器名稱或名稱與設定不符時，測試會失敗。

## 已驗證的 ROS 主題

| 方向 | 主題或資料流 | 用途 |
| --- | --- | --- |
| 發布 | `/clock` | 模擬時間 |
| 發布 | `/joint_states` | 關節狀態回饋 |
| 發布 | `/camera/image`, `/camera/camera_info` | 影像與校正資訊 |
| 發布 | `/depth`, `/scan`, `/points`, `/imu` | 場景中現有感測器的資料 |
| 發布 | TF (`/tf`) | 場景可提供的座標系轉換 |
| 訂閱 | `/cmd_vel` | 移動底盤的速度指令 |

## PLANNED

不含 ROS 的模擬器映像、設定檔自動產生與 Rust/r2r 關節轉接器仍在規劃中。

| 方向 | 主題或資料流 | 用途 |
| --- | --- | --- |
| 訂閱 | `/joint_command` | 依名稱指定關節，按驅動模式傳送位置、速度或力矩／力目標值。略過被動關節。 |

[遷移計畫](../SOURCE.md) · [授權條款 (Apache-2.0)](../LICENSE)
