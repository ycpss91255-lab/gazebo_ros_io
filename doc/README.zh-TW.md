# gazebo_ros_io

[English](../README.md) · [简体中文](../doc/README.zh-CN.md) · [日本語](../doc/README.ja.md)

Jazzy 側車容器透過主機網路執行 `ros_gz_bridge`，與 Gazebo Harmonic 通訊。內附的 YAML 對應整合測試場景。如需替換，請在啟動前掛載完整的 YAML，並僅在側車容器中將 `GZ_BRIDGE_CONFIG` 設為容器內的路徑。

請將 Gazebo 的四項設定原樣傳給各容器，包括為該工作目錄保留的網域。僅在四項都未設定時才使用下列預設值。每個模擬應使用不同的網域（1–232）與分區。只有明確指定 `SUBNET` 才會擴大 ROS 探索範圍，Gazebo 仍使用回送介面。

```sh
ROS_DOMAIN_ID=215
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
GZ_PARTITION=gazebo_ros_io
GZ_IP=127.0.0.1
```

所有 ROS 容器都使用映像內的 UDPv4 設定檔與 `--ipc=none`。Jazzy 在 `LOCALHOST` 模式下會加入共享記憶體，因此停用 IPC 時 Fast DDS 會記錄 SHM 註冊錯誤。測試會確認 UDP 實際接收資料、模型移動，以及與使用 `mujoco_ros_io` 預設值的發布者之間的 `/clock` 和 `/joint_states` 雙向隔離。 在 `LOCALHOST` 模式下，若存在 `/dev/shm`，ROS 初始化會中止。

```sh
docker build -t gazebo_ros_io:bridge sidecar
docker run --rm --network host --ipc=none gazebo_ros_io:bridge
```

在儲存庫根目錄執行測試，將 `GZ_IMAGE` 設為不含 ROS 且支援 `gz-up headless` 的本機 OSRF Harmonic 映像標籤。兩項測試都要求安裝 `gz-harmonic`，拒絕含有 `/opt/ros` 的映像，且不會下載模擬器映像。僅在 Jazzy 側車中設定 `GZ_BRIDGE_CONFIG` 和 `GZ_JOINT_MAP`。

```sh
GZ_IMAGE=local/gazebo:headless bash test/integration/run.sh
GZ_IMAGE=local/gazebo:headless bash test/integration/joints.sh
```

`run.sh` 預設為 `IT_RENDERER=software`（llvmpipe）。在提供 `/dev/dxg` 和 `/usr/lib/wsl` 的 WSL 環境中，可設定 `IT_RENDERER=d3d12` 啟用硬體算繪。測試會印出 Gazebo 的 Ogre2 算繪器。選項無效、找不到算繪器名稱或名稱與設定不符時，測試會失敗。

## 已驗證的 ROS 主題

| 方向 | 主題或資料流 | 用途 |
| --- | --- | --- |
| 發布 | `/clock` | 模擬時間 |
| 發布 | `/joint_states` | 關節狀態回饋 |
| 發布 | `/camera/image`, `/camera/camera_info` | 影像與校正資訊 |
| 發布 | `/depth`, `/scan`, `/points`, `/imu` | 場景中現有感測器的資料 |
| 發布 | TF (`/tf`) | 場景可提供的座標系轉換 |
| 訂閱 | `/cmd_vel` | 移動底盤的速度指令 |
| 訂閱 | `/joint_command` | 依名稱指定關節，按驅動模式傳送位置、速度或力矩／力目標值。略過被動關節。 |

## /joint_command

將 `GZ_JOINT_MAP` 設為掛載的 JSON 路徑即可啟動 Rust/r2r 訂閱端，並在啟動時為預設或 `GZ_BRIDGE_CONFIG` 指定的設定加入 `std_msgs/msg/Float64` → `gz.msgs.Double` 規則。未設定時只啟動橋接器。使用非空的 `joint_command` 感測器欄位陣列，名稱與 Gazebo 絕對主題各自不可重複。路徑各段限 ASCII 英數字、底線與連字號。保留 ROS 命名空間 `/joint_command`。世界中須配置對應控制器，ApplyJointForce 固定使用 `/model/<model>/joint/<joint>/cmd_force`。

Isaac 從 USD 讀取驅動模式，將 `sensor_msgs/msg/JointState` 的所有陣列原樣交給關節控制器。這裡依 JSON 對照表為每個關節選取一個欄位。其他欄位為零或 NaN 時直接忽略，為其他有限值時記錄警告後忽略。選定欄位的值仍會生效，包括零。選定值為 NaN 或省略關節時會保留先前指令。停止施力須傳送零。

對照表錯誤時停止啟動。名稱清單為空、關節名稱為空、未知或重複、非空陣列與 `name` 長度不同、任何值為無限大，或缺少指定關節所需的模式陣列時，節點會記錄錯誤並拒絕整筆訊息。

對照表不含速度上限，節點會原樣轉送速度，無法對超過 SDF 上限的指令發出警告。Gazebo JointController 測試送出 4 rad/s 時，SDF 設有 `<velocity>1</velocity>` 的關節由 Gazebo 物理引擎限制在 1 rad/s，未明訂上限的關節則達到 4 rad/s。可從 `/joint_states` 確認實際運動。

```json
[
  {"name":"arm","mode":"position","topic":"/model/rig/joint/arm/0/cmd_pos"},
  {"name":"wheel","mode":"velocity","topic":"/model/rig/joint/wheel/cmd_vel"},
  {"name":"hub","mode":"effort","topic":"/model/rig/joint/hub/cmd_force"}
]
```

```sh
docker run --rm --network host --ipc=none \
  -v "$PWD/test/integration/joints.json:/map.json:ro" -e GZ_JOINT_MAP=/map.json \
  -v "$PWD/test/integration/joints.yaml:/rules.yaml:ro" -e GZ_BRIDGE_CONFIG=/rules.yaml gazebo_ros_io:bridge
```

## PLANNED

根據場景中的感測器資訊自動產生橋接 YAML 設定檔的功能仍在規劃中。

[遷移計畫](../SOURCE.md) · [授權條款 (Apache-2.0)](../LICENSE)
