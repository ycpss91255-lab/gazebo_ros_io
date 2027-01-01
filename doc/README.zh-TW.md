# gazebo_ros_io

[English](../README.md) · [简体中文](../doc/README.zh-CN.md) · [日本語](../doc/README.ja.md) · [與 MuJoCo 的差異（英文）](PARITY.md)

## 預先建置的映像檔

`gazebo_ros_io` 與 `mujoco_ros_io` 一樣，將模擬器和 I/O 外掛打包在一起。它在固定版本、不含 ROS 的 Gazebo 上加入 GZ_IO 外掛。請另開容器執行 `gazebo_ros_io-sidecar`，提供 Jazzy 橋接器和關節轉接器。將兩個 `<tag>` 換成同一個[發行版本](https://github.com/ycpss91255-lab/gazebo_ros_io/releases)的標籤。若要精確鎖定映像檔，請使用發行說明中含有 `tag@sha256` 的完整參照。

```bash
TAG='<tag>'
docker pull "ghcr.io/ycpss91255-lab/gazebo_ros_io:$TAG"
docker pull "ghcr.io/ycpss91255-lab/gazebo_ros_io-sidecar:$TAG"
```

## Jazzy / Gazebo Harmonic

Jazzy 側車容器執行 `ros_gz_bridge`，與 Gazebo Harmonic 通訊。內附的 YAML 對應整合測試場景。如需替換，請在啟動前掛載完整的 YAML，並僅在側車容器中將 `GZ_BRIDGE_CONFIG` 設為容器內的路徑。

以下探索行為適用於從本版原始碼建置的側車映像檔，包含外掛模式。已發布的 rc2 與 rc3 映像檔仍沿用原有行為。空字串視為未設定。網域（0–232）與探索範圍各自套用預設值。僅在 `GZ_PARTITION` 與 `GZ_IP` 都未設定時才套用 Gazebo 預設值，否則兩者都必須提供。模擬器與用戶端應採用相同設定。

在 `LOCALHOST` 模式下，使用 `--network bridge` 啟動名為 `sim` 的模擬器，不發布任何連接埠。側車和所有 ROS 用戶端都使用 `--network container:sim --ipc=none`。預設情況下（未指定靜態對等端），模擬器網路命名空間外的 ROS 程序（包括主機上的程序）將不再探索到主題。單靠 `GZ_IP=127.0.0.1` 無法阻擋 Gazebo Transport 中繼注入。僅在 `SUBNET` 模式下讓兩個容器使用 `--network host`，並在各端設定探索範圍。此時中繼可注入訊息。

```sh
ROS_DOMAIN_ID=0
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
GZ_PARTITION=gazebo_ros_io
GZ_IP=127.0.0.1
```

`LOCALHOST` 使用 `/bridge/fastdds.xml` 將 UDPv4 限於回送介面。`SUBNET` 使用 `/bridge/fastdds-subnet.xml`，支援 ROS 原生的 `ROS_STATIC_PEERS`。其他探索範圍或在 `LOCALHOST` 設定靜態對等端都會導致啟動失敗。`FASTRTPS_DEFAULT_PROFILES_FILE` 若指定其他路徑，必須指向可讀的一般檔案。側車會先警告使用者需自行確保隔離，再將生效的範圍、網域和路徑寫入標準錯誤。所有用戶端應使用相同的設定檔。請勿設定 `ROS_DISCOVERY_SERVER`、`ROS_LOCALHOST_ONLY` 或 `GZ_RELAY`。僅支援 `rmw_fastrtps_cpp`。

已發布的 rc2 側車早於回送介面允許清單的引入，因此同一 Docker 網橋上或 Docker 主機上的 ROS 用戶端指定靜態對等端後可能收到其主題，但尚未在 rc2 上實測。

所有 ROS 容器都使用映像內的 UDPv4 設定檔與 `--ipc=none`。測試會確認 UDP 實際接收資料、模型移動，以及與明確指定另一網域的發布者之間的 `/clock` 和 `/joint_states` 雙向隔離。 在 `LOCALHOST` 模式下，若存在 `/dev/shm`，ROS 初始化會中止。

### 本機 ROS 工具

確認網域 0 未使用後，在儲存庫根目錄的同一個 Bash 工作階段執行以下指令。rc4 模擬器載入測試世界，從本版原始碼建置的側車執行獨立橋接器。用戶端使用相同的設定與 UDPv4 設定檔，輸出一筆 `/clock` 訊息。

```bash
SIM='ghcr.io/ycpss91255-lab/gazebo-sim:v0.1.0-rc4@sha256:4ba23f9fa73006d25bec3d03e671fbd34eaf4c1c8263b7500a60d4225351d73d'
SIDE=localhost/gazebo-ros-io:sidecar
docker build -t "$SIDE" sidecar
settings=(-e ROS_DOMAIN_ID=0 -e ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
          -e GZ_PARTITION=gazebo_ros_io -e GZ_IP=127.0.0.1)
client=(--network container:sim --ipc=none "${settings[@]}"
        -e FASTRTPS_DEFAULT_PROFILES_FILE=/bridge/fastdds.xml)
docker run -d --rm --init --name sim --network bridge "${settings[@]}" \
  -v "$PWD/test/integration/world.sdf:/fixtures/world.sdf:ro" \
  -e GZ_WORLD=/fixtures/world.sdf -e GZ_RUN=1 -e LIBGL_ALWAYS_SOFTWARE=1 \
  -e GZ_SIM_EXTRA_ARGS=--headless-rendering "$SIM" gz-up headless
docker run -d --rm --init --name sim-bridge "${client[@]}" "$SIDE"
docker run --rm "${client[@]}" "$SIDE" timeout 90 ros2 topic echo \
  /clock rosgraph_msgs/msg/Clock --once --qos-reliability best_effort
```

執行 `rviz2` 時，使用 Jazzy 桌面映像並掛載儲存庫中相同的 UDPv4 設定檔。此範例需要本機 X11 顯示器與 `xauth`。圖形介面與顯示設定尚未驗證。

```bash
cookie=$(mktemp)
xauth nlist "$DISPLAY" | sed 's/^..../ffff/' | xauth -f "$cookie" nmerge -
docker run --rm "${client[@]}" -e DISPLAY -e XAUTHORITY=/tmp/xauth \
  -v "$cookie:/tmp/xauth:ro" -v /tmp/.X11-unix:/tmp/.X11-unix:ro \
  -e QT_X11_NO_MITSHM=1 -e LIBGL_ALWAYS_SOFTWARE=1 \
  -v "$PWD/sidecar/fastdds.xml:/bridge/fastdds.xml:ro" \
  osrf/ros:jazzy-desktop rviz2
rm -f "$cookie"
```

關閉用戶端後停止兩個容器。

```bash
docker stop sim-bridge sim
```

已發布的 rc2 映像組仍使用 rc3 模擬器。`cross_host.py` 使用這組映像測試 ROS 探索及移動。測試中繼時，將 `GZ_SOURCE` 設為含下列提交的 Gazebo Git 工作目錄，在模擬端執行 `SIM_IMAGE="$SIM" bash layer/build.sh`，再用 `--layer` 指定建置出的本機映像。測試會檢查基底映像層，可用 `--sidecar` 與 `--injector` 指定映像。

```sh
SIM='ghcr.io/ycpss91255-lab/gazebo-sim:v0.1.0-rc4@sha256:4ba23f9fa73006d25bec3d03e671fbd34eaf4c1c8263b7500a60d4225351d73d'
GZ_REVISION=9b9ec54833f4ba69ac6c8f062d5ce4bec1ef2298
git -C "$GAZEBO_SOURCE" rev-parse --verify "$GZ_REVISION^{commit}"
python3 test/integration/cross_host.py "$SIM_SSH" "$CLIENT_SSH"
GZ_SOURCE="$GAZEBO_SOURCE" python3 test/integration/gz_relay.py "$SIM_SSH" "$CLIENT_SSH" --layer localhost/gazebo-ros-io:layer
```

本機整合測試僅支援從 Gazebo `v0.1.0-rc4` 建置且不含 ROS 的 OSRF Harmonic `headless` 映像，不支援使用 Jazzy vendor 套件的模擬器。依下方說明將本機映像的完整摘要參照設為 `SIM`，在儲存庫根目錄執行。以下本機測試不會下載模擬器映像。

橋接和關節測試也可以將 `GZ_IMAGE` 設為本機映像標籤。兩項測試都執行 `gz-up headless`，要求安裝 `gz-harmonic`，並拒絕含有 `/opt/ros` 的映像。僅在 Jazzy 側車中設定 `GZ_BRIDGE_CONFIG` 和 `GZ_JOINT_MAP`。

```sh
GZ_IMAGE="$SIM" bash test/integration/run.sh
GZ_IMAGE="$SIM" bash test/integration/joints.sh
```

`run.sh` 和 `layer.sh` 預設為 `IT_RENDERER=software`（llvmpipe）。在提供 `/dev/dxg` 和 `/usr/lib/wsl` 的 WSL 環境中，可設定 `IT_RENDERER=d3d12` 啟用硬體算繪。測試會印出 Gazebo 的 Ogre2 算繪器。選項無效、找不到算繪器名稱或名稱與設定不符時，測試會失敗。

### 排查 Fast DDS 共享記憶體錯誤

同時使用 `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` 和 `--ipc=none` 時，每個 Jazzy 參與者都可能在標準輸出印出以下三行。區段 ID 每次都不同，此處省略時間戳記和顏色。

```text
[RTPS_TRANSPORT_SHM Error] Failed to create segment 406d2af65dbc5cfe: No such file or directory -> Function compute_per_allocation_extra_size
[RTPS_TRANSPORT_SHM Error] Failed to create Shared Memory Manager for domain fastrtps: No such file or directory -> Function create
[RTPS_PARTICIPANT Error] Unable to Register SHM Transport. SHM Transport is not supported in the current platform. -> Function RTPSParticipantImpl
```

即使 [UDPv4 設定檔](../sidecar/fastdds.xml) 停用了內建傳輸，Jazzy 的 `rmw_fastrtps` 仍會在程式碼中加入共享記憶體（SHM）傳輸。因為沒有 `/dev/shm`，Fast DDS 無法註冊 SHM，但 UDPv4 仍能傳送資料。若能收到主題資料，單獨出現這三行無妨。若收不到資料或有其他錯誤，請檢查各參與者的設定檔路徑與網域。

在相同條件下，自己使用的原版 Jazzy 容器只要採用 Fast DDS，也會顯示這三行。設定 `FASTDDS_BUILTIN_TRANSPORTS=UDPv4` 或調整 UDPv4 設定檔選項（例如只允許迴送介面）都無法阻止 SHM 註冊嘗試。關閉所有 Fast DDS 日誌也會隱藏其他診斷訊息。

## 場景驅動程式外掛

準備本機不含 ROS 的 `headless` 映像及對應且可讀取的 Gazebo 原始碼（已測試 `v0.1.0-rc4`）。將 `SIM` 設為完整參照 `name[:tag]@sha256:<64 位十六進位數>`，透過 `SIM_IMAGE` 傳給 `layer/build.sh`。腳本拒絕僅含標籤的參照、本機不存在的映像和不符的摘要。預設建置器使用暫時的 localhost 標籤。設定 `BUILDX_BUILDER=gazebo_ws` 時，腳本會將本機映像匯出為暫存的 OCI 配置，並將建置結果載入 Docker。整合測試透過 `GZ_IMAGE` 接收同一參照，建置兩個映像，將原始碼掛載至 `/repo`，驗證感測器資料、關節動作及與牆面的距離，並輸出兩個容器的函式庫版本及各主題的訊息接收數量和依實際時間計算的接收頻率。結束後移除容器、資料卷及衍生映像。

外掛程式根據場景中偵測到的感測器與關節命令自動產生 `bridge.yaml` 和 `joints.json`。測試使用 `gz_ros_io:plugin` 和本專案的側車。Gazebo rc3 已移除內建橋接器，並拒絕舊的外掛程式設定。探針分別驗證 PosePublisher 透過 `/robot/link.poses` 和 `/robot/link.poses_static` 傳至 `/tf` 的 `robot/arm` 與傳至 `/tf_static` 的 `robot/base`，並另外檢查 DiffDrive 里程計。

將 `sim:local` 換成本機標籤，從輸出中複製一個完整參照並指定給 `SIM`。使用 Docker 傳統映像儲存區時，在本機建置且從未推送的映像可能沒有儲存庫摘要。若輸出為空，請使用本機已有儲存庫摘要的映像。映像 ID 無法取代儲存庫摘要。

```bash
docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' sim:local
```

```sh
SIM_IMAGE="$SIM" bash layer/build.sh
GZ_IMAGE="$SIM" GZ_SOURCE="$GAZEBO_SOURCE" bash test/integration/layer.sh
```

也可在模擬器掛載 `$PWD/layer:/opt/gz-io:ro`，設定 `GZ_IO_PLUGIN_PATH=/opt/gz-io`、`GZ_IO_PLUGIN=gz_ros_io:plugin` 和上述四個網路變數，再執行場景驅動程式。兩端以相同數字 UID 共用專用的 `GZ_IO_DIR`，模擬器可寫入，側車唯讀。每次啟動都為兩端的 `GZ_IO_SESSION` 設定同一個全新 UUID。側車最多等候 `GZ_IO_TIMEOUT` 秒（預設 60 秒），兩次核對執行 ID 後採用模擬器的網路設定與產生的檔案。關節清單為空時只啟動橋接器。

下表適用於從本版原始碼建置的模擬器層與側車，也適用於上方的獨立橋接器。已發布的 rc2、rc3 映像仍使用舊名稱。感測器主題為 `/<namespace>/<sensor>/<suffix>`，命名空間預設為空。SDF 感測器名稱就是 `header.frame_id`，須符合 `[A-Za-z_][A-Za-z0-9_]*`。名稱無效、座標框架或主題重複、與核心主題衝突時會拒絕啟動。

v0.1.0 的 RGB-D 需在 SDF 放一顆 `camera`（rgb8）和一顆 `depth_camera`（32FC1）。探索機制不支援 `rgbd_camera`，v0.2 計畫將它拆成 `<name>_color` 和 `<name>_depth`。每顆相機發布 `image_raw` 和 `camera_info`。一顆 `gpu_lidar` 依 SDF 的 `update_rate` 同時發布 `scan` 和 `points`，省略時外掛預設為模擬時間 10 Hz。IMU 發布 `data`。

將 `GZ_ROS_ARGS` 用引號包成一個字串傳給側車，由 `shlex.split` 解析。第一個 `__ns` 套用至相對名稱。每個鍵以最後一個 `-p` 指定絕對主題。相機與 IMU 使用 `topics.<sensor>`，相機的 `camera_info` 跟著影像移到同一層。LiDAR 請分別使用 `topics.<lidar>.scan` 和 `topics.<lidar>.points`。省略 LiDAR 子鍵或對其他感測器使用子鍵都會導致啟動失敗。

套用參數後，每個主題以第一個符合的 `-r` 重新映射。使用 `-r __node:=x` 或 `-r __name:=x` 命名橋接節點。六個絕對核心主題 `/clock`、`/joint_states`、`/joint_command`、`/cmd_vel`、`/tf`、`/tf_static` 不受 `__ns` 影響，皆可明確重新映射。關節轉接器跟隨 `/joint_command` 的映射，靜態 TF 保留 transient local 持久性。即使場景未使用，也會檢查全部六個主題。最終名稱衝突時會列出雙方來源並停止啟動。

在上方本機範例停止容器前執行下列指令，可收到 `/cam/camera_info`。影像與 IMU 分別送到 `/cam/raw` 和 `/bot/gyro`。

```bash
docker stop sim-bridge
docker run -d --rm --init --name sim-bridge "${client[@]}" \
  -e GZ_ROS_ARGS='--ros-args -r __node:=x -r __ns:=/bot -r /clock:=/sim/clock -p topics.color:=/cam/raw -r imu/data:=gyro -p topics.lidar.scan:=/s -p topics.lidar.points:=/p' "$SIDE"
docker run --rm "${client[@]}" "$SIDE" timeout 90 ros2 topic echo \
  /cam/camera_info sensor_msgs/msg/CameraInfo --once
```

外掛程式測試在啟動前檢查兩個映像，並在容器啟動後再次核對固定版本。CI 下載 `.github/workflows/main.yaml` 指定的發行映像，比對模擬器與 Jazzy 側車的函式庫版本，再以軟體算繪執行橋接、關節與外掛層測試。可用 `GZ_IMAGE="$SIM" bash test/integration/versions.sh` 檢查本機無 ROS 映像。gz-transport 與 gz-msgs 在模擬器端固定為 `13.7.1 / 10.4.0`，側車端固定為 `13.7.1 / 10.4.0`。各端版本須完全符合指定值，每個函式庫的主版本也須兩端一致。

所有動態 `Pose_V` 來源共用 `/tf`。外掛將以 `_static` 結尾的 TF 主題視為靜態，轉送到 `/tf_static`。`Sensor` 記錄沒有靜態標記。自訂動態主題請避免以 `_static` 結尾，否則也會轉送到 `/tf_static`。側車採用 transient local 持久性，晚加入且要求此設定的訂閱者也能收到保留的變換。Jazzy 的 `ros_gz_bridge` 無法將單筆 `Pose` 轉成 `TFMessage`。外掛會發出警告，只跳過該來源。請在 PosePublisher 設定 `<use_pose_vector_msg>true</use_pose_vector_msg>` 以啟用 TF。

## 已驗證的 ROS 主題

| 方向 | 主題或資料流 | 用途 |
| --- | --- | --- |
| 發布 | `/clock` | 模擬時間 |
| 發布 | `/joint_states` | 關節狀態回饋 |
| 發布 | `/color/image_raw`, `/color/camera_info` | 影像與校正資訊 |
| 發布 | `/depth/image_raw`, `/depth/camera_info`, `/lidar/scan`, `/lidar/points`, `/imu/data` | 場景中現有感測器的資料 |
| 發布 | TF (`/tf`, `/tf_static`) | 場景可提供的座標系轉換 |
| 訂閱 | `/cmd_vel` | 移動底盤的速度指令 |
| 訂閱 | `/joint_command` | 依名稱指定關節，按驅動模式傳送位置、速度或力矩／力目標值。略過被動關節。 |

## /joint_command

各側車的內部主題名稱（`/_gz_joint_*`）可能隨時變更。請勿直接訂閱這些主題。

將 `GZ_JOINT_MAP` 設為掛載的 JSON 路徑即可啟動 Rust/r2r 訂閱端，並在啟動時為預設或 `GZ_BRIDGE_CONFIG` 指定的設定加入 `std_msgs/msg/Float64` → `gz.msgs.Double` 規則。未設定時只啟動橋接器。使用非空的 `joint_command` 感測器欄位陣列，名稱與 Gazebo 主題各自不可重複。主題不可為空字串或 `/`，UTF-8 編碼最多 65,535 位元組，不可包含半形空格、`~`、`//`、`@` 或 `:=`。保留 ROS 命名空間 `/joint_command`。世界中須配置對應控制器，ApplyJointForce 固定使用 `/model/<model>/joint/<joint>/cmd_force`。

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
docker build -t gazebo_ros_io:bridge sidecar
docker run --rm --network container:sim --ipc=none \
  -v "$PWD/test/integration/joints.json:/map.json:ro" -e GZ_JOINT_MAP=/map.json \
  -v "$PWD/test/integration/joints.yaml:/rules.yaml:ro" -e GZ_BRIDGE_CONFIG=/rules.yaml gazebo_ros_io:bridge
```

[遷移計畫](../SOURCE.md) · [授權條款 (Apache-2.0)](../LICENSE)
