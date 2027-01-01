# gazebo_ros_io

[English](../README.md) · [繁體中文](../doc/README.zh-TW.md) · [简体中文](../doc/README.zh-CN.md) · [MuJoCo との違い（英語）](PARITY.md)

## ビルド済みイメージ

`gazebo_ros_io` は `mujoco_ros_io` と同様にシミュレーターと I/O プラグインをまとめたイメージです。バージョンを固定した ROS なしの Gazebo に GZ_IO プラグインを追加しています。Jazzy のブリッジと関節アダプターは別のコンテナで `gazebo_ros_io-sidecar` を起動して使います。両方の `<tag>` を同じ[リリース](https://github.com/ycpss91255-lab/gazebo_ros_io/releases)のタグに置き換えてください。イメージを厳密に固定するには、リリースノートの `tag@sha256` を含む完全な参照を使います。

```bash
TAG='<tag>'
docker pull "ghcr.io/ycpss91255-lab/gazebo_ros_io:$TAG"
docker pull "ghcr.io/ycpss91255-lab/gazebo_ros_io-sidecar:$TAG"
```

## Jazzy / Gazebo Harmonic

Jazzy サイドカーは `ros_gz_bridge` を使い、Gazebo Harmonic と通信します。付属の YAML は統合テスト用ワールドに対応します。変更する場合は、起動前に完成した YAML をマウントし、コンテナ内のパスをサイドカー内でのみ `GZ_BRIDGE_CONFIG` に指定します。

以下の探索動作は、このソースからビルドしたサイドカーイメージに適用されます。プラグインモードも同様です。公開済みの rc2 と rc3 は従来の動作を維持します。空文字列は未設定として扱います。ドメイン（0–232）と探索範囲には個別に既定値が適用されます。`GZ_PARTITION` と `GZ_IP` は両方とも未設定の場合に限り Gazebo の既定値を使います。指定する場合は両方を設定し、シミュレーターとクライアントで設定を揃えてください。

`LOCALHOST` ではシミュレーターに `sim` と名前を付け、ポートを公開せずに `--network bridge` で起動します。サイドカーと各 ROS クライアントには `--network container:sim --ipc=none` を指定します。既定の設定（静的ピアの指定なし）では、ホスト上のプロセスを含め、シミュレーターのネットワーク名前空間外の ROS プロセスはトピックを検出できなくなります。`GZ_IP=127.0.0.1` だけでは Gazebo Transport リレーからの注入を防げません。`SUBNET` の場合のみ両コンテナに `--network host` を指定し、全参加者の探索範囲を設定します。この場合はリレーから注入できます。

```sh
ROS_DOMAIN_ID=0
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
GZ_PARTITION=gazebo_ros_io
GZ_IP=127.0.0.1
```

`LOCALHOST` では `/bridge/fastdds.xml` で UDPv4 をループバックに限定します。`SUBNET` では `/bridge/fastdds-subnet.xml` を使い、ROS 標準の `ROS_STATIC_PEERS` を利用できます。ほかの探索範囲や `LOCALHOST` での静的ピアの指定は起動エラーになります。`FASTRTPS_DEFAULT_PROFILES_FILE` に別のパスを指定する場合は、読み取り可能な通常ファイルが必要です。サイドカーは分離が利用者の責任になることを警告し、有効な範囲、ドメイン、パスを標準エラー出力に記録します。全クライアントで同じプロファイルを使ってください。`ROS_DISCOVERY_SERVER`、`ROS_LOCALHOST_ONLY`、`GZ_RELAY` は未設定にしてください。`rmw_fastrtps_cpp` のみサポートします。

公開済みの rc2 サイドカーには、後から導入されたループバックの許可リストがありません。そのため、同じ Docker ブリッジ上または Docker ホスト上の ROS クライアントは静的ピアを指定するとトピックを受信できる可能性がありますが、rc2 では未検証です。

各 ROS コンテナでイメージ内の UDPv4 プロファイルと `--ipc=none` を使います。テストでは UDP の実受信、移動、別のドメインを明示的に指定したパブリッシャーとの間で `/clock` と `/joint_states` が双方向に分離されることを確認します。 `LOCALHOST` では `/dev/shm` が存在すると ROS のセットアップが終了します。

### ローカルの ROS ツール

ドメイン 0 が空いていることを確認し、リポジトリのルートから同じ Bash セッションで実行します。rc4 シミュレーターでテスト用ワールドを開き、このソースからビルドしたサイドカーで単独のブリッジを起動します。クライアントは同じ設定と UDPv4 プロファイルで `/clock` を 1 件表示します。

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

`rviz2` には Jazzy デスクトップイメージを使い、リポジトリ内の同じ UDPv4 プロファイルをマウントします。ローカルの X11 ディスプレイと `xauth` が必要です。GUI とディスプレイ設定は未検証です。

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

クライアントを閉じてから両方のコンテナを停止します。

```bash
docker stop sim-bridge sim
```

公開済みの rc2 イメージの組み合わせは引き続き rc3 のシミュレーターを使用します。`cross_host.py` はこの組み合わせで ROS の探索と移動を検証します。リレーテストでは下記のコミットを含む Gazebo の Git 作業ツリーを `GZ_SOURCE` に設定し、シミュレーター側で `SIM_IMAGE="$SIM" bash layer/build.sh` を実行します。生成したローカルイメージを `--layer` に指定します。テストはベースの各レイヤーを確認します。`--sidecar` と `--injector` でイメージを指定できます。

```sh
SIM='ghcr.io/ycpss91255-lab/gazebo-sim:v0.1.0-rc4@sha256:4ba23f9fa73006d25bec3d03e671fbd34eaf4c1c8263b7500a60d4225351d73d'
GZ_REVISION=9b9ec54833f4ba69ac6c8f062d5ce4bec1ef2298
git -C "$GAZEBO_SOURCE" rev-parse --verify "$GZ_REVISION^{commit}"
python3 test/integration/cross_host.py "$SIM_SSH" "$CLIENT_SSH"
GZ_SOURCE="$GAZEBO_SOURCE" python3 test/integration/gz_relay.py "$SIM_SSH" "$CLIENT_SSH" --layer localhost/gazebo-ros-io:layer
```

ローカルの統合テストは Gazebo `v0.1.0-rc4` からビルドした ROS を含まない OSRF Harmonic の `headless` イメージのみをサポートします。Jazzy ベンダー版のシミュレーターは対象外です。下記の手順でローカルイメージのダイジェスト参照を `SIM` に設定し、リポジトリ直下で実行します。以下のローカルテストではシミュレーターを自動取得しません。

ブリッジとジョイントのテストでは、`GZ_IMAGE` にローカルタグも指定できます。どちらも `gz-up headless` を実行し、`gz-harmonic` が必要で、`/opt/ros` があるイメージは拒否します。`GZ_BRIDGE_CONFIG` と `GZ_JOINT_MAP` は Jazzy サイドカーでのみ設定します。

```sh
GZ_IMAGE="$SIM" bash test/integration/run.sh
GZ_IMAGE="$SIM" bash test/integration/joints.sh
```

`run.sh` と `layer.sh` の既定値は `IT_RENDERER=software`（llvmpipe）です。`/dev/dxg` と `/usr/lib/wsl` が使える WSL では、`IT_RENDERER=d3d12` でハードウェア描画を有効にできます。テストは Gazebo の Ogre2 レンダラー名を表示します。設定値が無効な場合や、名前を取得できない場合、設定と一致しない場合は失敗します。

### Fast DDS の共有メモリエラーへの対処

`ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` と `--ipc=none` を併用すると、Jazzy の各参加者が次の 3 行を標準出力に書き出すことがあります。セグメント ID は毎回変わります。時刻と色は省略しています。

```text
[RTPS_TRANSPORT_SHM Error] Failed to create segment 406d2af65dbc5cfe: No such file or directory -> Function compute_per_allocation_extra_size
[RTPS_TRANSPORT_SHM Error] Failed to create Shared Memory Manager for domain fastrtps: No such file or directory -> Function create
[RTPS_PARTICIPANT Error] Unable to Register SHM Transport. SHM Transport is not supported in the current platform. -> Function RTPSParticipantImpl
```

[UDPv4 プロファイル](../sidecar/fastdds.xml)で組み込みトランスポートを無効にしても、Jazzy の `rmw_fastrtps` はコード内で共有メモリ（SHM）を追加します。`/dev/shm` がないため Fast DDS は SHM を登録できませんが、UDPv4 での通信は続きます。トピックを受信できていれば、この 3 行だけなら問題ありません。受信できない場合や別のエラーが出た場合は、各参加者のプロファイルのパスとドメインを確認してください。

同じ条件で Fast DDS を使う場合、自分で用意した標準の Jazzy コンテナでも同じメッセージが出ます。`FASTDDS_BUILTIN_TRANSPORTS=UDPv4` を設定しても、UDPv4 プロファイルでループバックだけを許可しても、SHM の登録処理は実行されます。Fast DDS のログをすべて無効にすると、ほかの診断メッセージも見えなくなります。

## シーン用プラグイン

ローカルの ROS 非依存の `headless` イメージと対応する読み取り可能な Gazebo ソースを用意します（`v0.1.0-rc4` で検証）。`SIM` に完全な参照 `name[:tag]@sha256:<16進数64桁>` を設定し、`SIM_IMAGE` として `layer/build.sh` に渡します。タグのみの指定、ローカルにないイメージ、ダイジェストの不一致は拒否します。既定のビルダーでは一時的な localhost タグを使います。`BUILDX_BUILDER=gazebo_ws` ではローカルイメージを一時的な OCI レイアウトに書き出し、ビルド結果を Docker に読み込みます。統合テストは同じ参照を `GZ_IMAGE` で受け取り、両イメージをビルドし、ソースを `/repo` にマウントします。センサー受信、関節の動き、壁までの距離を検証し、両コンテナのライブラリバージョンと各トピックの受信数と実時間あたりの受信頻度を表示します。終了時にコンテナ、ボリューム、派生イメージを削除します。

プラグインはシーン内で検出したセンサーと関節コマンドから `bridge.yaml` と `joints.json` を自動生成します。テストでは `gz_ros_io:plugin` と本リポジトリのサイドカーを使います。Gazebo rc3 では内蔵ブリッジが削除され、従来のプラグイン指定は拒否されます。プローブは PosePublisher の `/robot/link.poses` と `/robot/link.poses_static` から届く `/tf` の `robot/arm` と `/tf_static` の `robot/base` を、DiffDrive のオドメトリとは別に確認します。

`sim:local` をローカルタグに置き換え、出力された完全な参照を一つ選んで `SIM` に設定します。Docker の従来のイメージストアでは、ローカルでビルドして一度もプッシュしていないイメージにダイジェストが表示されない場合があります。出力が空なら、ローカルにリポジトリダイジェストがあるイメージを使用してください。イメージ ID は代用できません。

```bash
docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' sim:local
```

```sh
SIM_IMAGE="$SIM" bash layer/build.sh
GZ_IMAGE="$SIM" GZ_SOURCE="$GAZEBO_SOURCE" bash test/integration/layer.sh
```

マウントする場合はシミュレーターに `$PWD/layer:/opt/gz-io:ro`、`GZ_IO_PLUGIN_PATH=/opt/gz-io`、`GZ_IO_PLUGIN=gz_ros_io:plugin` と上記のネットワーク変数 4 項目を設定し、シーンドライバーを実行します。同じ数値 UID で専用の `GZ_IO_DIR` を共有し、サイドカーは読み取り専用にします。起動ごとに新しい UUID を両方の `GZ_IO_SESSION` に指定します。サイドカーは最大 `GZ_IO_TIMEOUT` 秒（既定 60 秒）待ち、実行 ID を二度確認してシミュレーターの通信設定と生成ファイルを使います。関節リストが空ならブリッジだけを起動します。

下表の名前は、このソースからビルドしたレイヤーとサイドカー、および上記の単独ブリッジに適用されます。公開済みの rc2、rc3 イメージは従来の名前を使います。センサートピックは `/<namespace>/<sensor>/<suffix>` で、名前空間の既定値は空です。SDF のセンサー名を `header.frame_id` に使います。名前は `[A-Za-z_][A-Za-z0-9_]*` に合わせてください。名前が無効な場合や、フレームやトピックが重複する場合、コアトピックと衝突する場合は起動できません。

v0.1.0 で RGB-D を使うには、SDF に `camera`（rgb8）と `depth_camera`（32FC1）を 1 台ずつ置きます。`rgbd_camera` は検出対象外です。v0.2 では `<name>_color` と `<name>_depth` に分割する予定です。各カメラは `image_raw` と `camera_info` を配信します。1 台の `gpu_lidar` は SDF の `update_rate` に従って `scan` と `points` を配信します。省略時はプラグインがシミュレーション時間で 10 Hz に設定します。IMU は `data` を配信します。

`GZ_ROS_ARGS` は引用符で囲んで 1 つの文字列としてサイドカーに渡します。`shlex.split` で解析し、最初の `__ns` を相対名に適用します。キーごとに最後の `-p` で絶対トピック名を指定します。カメラと IMU には `topics.<sensor>` を使います。カメラの `camera_info` は画像と同じ階層に移ります。LiDAR には `topics.<lidar>.scan` と `topics.<lidar>.points` を個別に指定します。LiDAR のサブキーを省略した場合や、他のセンサーにサブキーを指定した場合は起動に失敗します。

パラメーター適用後、各トピックに最初に一致した `-r` が適用されます。`-r __node:=x` または `-r __name:=x` でブリッジノードに名前を付けます。絶対名のコアトピック `/clock`、`/joint_states`、`/joint_command`、`/cmd_vel`、`/tf`、`/tf_static` は `__ns` の影響を受けず、明示的にリマップできます。関節アダプターは `/joint_command` のリマップに従い、静的 TF は transient local の耐久性を維持します。シーンで使わない場合も 6 件すべてを検査し、最終名が重複すると両方の指定元を表示して起動を中止します。

上のローカル例でコンテナを停止する前に次を実行すると、`/cam/camera_info` を受信できます。画像と IMU はそれぞれ `/cam/raw` と `/bot/gyro` に届きます。

```bash
docker stop sim-bridge
docker run -d --rm --init --name sim-bridge "${client[@]}" \
  -e GZ_ROS_ARGS='--ros-args -r __node:=x -r __ns:=/bot -r /clock:=/sim/clock -p topics.color:=/cam/raw -r imu/data:=gyro -p topics.lidar.scan:=/s -p topics.lidar.points:=/p' "$SIDE"
docker run --rm "${client[@]}" "$SIDE" timeout 90 ros2 topic echo \
  /cam/camera_info sensor_msgs/msg/CameraInfo --once
```

プラグインのテストでは起動前に両イメージを検査し、起動後に各コンテナ内で固定バージョンを再確認します。CI は `.github/workflows/main.yaml` で固定したリリースイメージを取得し、シミュレーターと Jazzy サイドカーのライブラリを比較してから、ソフトウェアレンダリングでブリッジ、ジョイント、レイヤーのテストを実行します。`GZ_IMAGE="$SIM" bash test/integration/versions.sh` でローカルの ROS 非依存イメージを検査できます。gz-transport と gz-msgs はシミュレーター側で `13.7.1 / 10.4.0`、サイドカー側で `13.7.1 / 10.4.0` に固定します。各バージョンの完全一致と、ライブラリごとの両側のメジャーバージョンの一致を確認します。

動的な `Pose_V` はすべて `/tf` に配信します。プラグインは末尾が `_static` の TF トピックを静的とみなし、`/tf_static` に転送します。`Sensor` には静的かどうかを示すフラグがありません。動的な配信元も末尾が `_static` だと `/tf_static` に転送されるため、この接尾辞は避けてください。サイドカーは耐久性を transient local に設定するため、同じ設定で後から購読しても保持された変換を受信できます。Jazzy の `ros_gz_bridge` は単一の `Pose` を `TFMessage` に変換できません。プラグインは警告を出し、その配信元だけをスキップします。TF を有効にするには PosePublisher で `<use_pose_vector_msg>true</use_pose_vector_msg>` を設定してください。

## 検証済みの ROS トピック

| 方向 | トピックまたはストリーム | 用途 |
| --- | --- | --- |
| 配信 | `/clock` | シミュレーション時刻 |
| 配信 | `/joint_states` | 関節の状態フィードバック |
| 配信 | `/color/image_raw`, `/color/camera_info` | 画像とキャリブレーション情報 |
| 配信 | `/depth/image_raw`, `/depth/camera_info`, `/lidar/scan`, `/lidar/points`, `/imu/data` | シーンに存在するセンサーのデータ |
| 配信 | TF (`/tf`, `/tf_static`) | シーンから取得できる座標系の変換 |
| 購読 | `/cmd_vel` | 移動台車の速度指令 |
| 購読 | `/joint_command` | 関節名を指定し、駆動モードに応じて位置、速度、力またはトルクの目標値を送信。受動関節は除外。 |

## /joint_command

各サイドカーの内部トピック名（`/_gz_joint_*`）は予告なく変わることがあります。これらのトピックを直接購読しないでください。

マウントした JSON のパスを `GZ_JOINT_MAP` に設定すると、Rust/r2r の購読ノードが起動し、既定または `GZ_BRIDGE_CONFIG` で指定した設定に `std_msgs/msg/Float64` → `gz.msgs.Double` の規則が加わります。未設定時はブリッジのみ起動します。`joint_command` センサーのフィールドを空でない配列で指定します。名前と Gazebo トピックはそれぞれ一意にします。トピックは UTF-8 で 65,535 バイト以内とし、空文字列と `/` は使えません。半角スペース、`~`、`//`、`@`、`:=` は使用禁止です。ROS の `/joint_command` 名前空間を予約し、ワールドに対応するコントローラーを配置します。ApplyJointForce のトピックは `/model/<model>/joint/<joint>/cmd_force` 固定です。

Isaac は USD から駆動モードを読み取り、`sensor_msgs/msg/JointState` の全配列をそのまま関節コントローラーに渡します。こちらでは JSON マップに従い、関節ごとに 1 つのフィールドを選びます。他のフィールドはゼロまたは NaN なら無言で、それ以外の有限値なら警告を記録して無視します。選択した値はゼロも含めて適用します。選択した値が NaN の場合や関節を省略した場合は前の指令が維持されます。力を解除するにはゼロを送信してください。

マップが不正なら起動を中止します。名前の一覧が空、関節名が空・未登録・重複、空でない配列の長さが `name` と異なる、無限大を含む、または指定した関節に必要なモードの配列がない場合は、ログに記録してメッセージ全体を拒否します。

マップに速度上限がないため、ノードは速度をそのまま転送し、SDF の上限超過を警告できません。Gazebo の JointController テストで 4 rad/s を指令すると、SDF に `<velocity>1</velocity>` を設定した関節は Gazebo の物理エンジンにより 1 rad/s に制限され、上限を明示しない関節は 4 rad/s になりました。実際の動作は `/joint_states` で確認してください。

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

[移行計画](../SOURCE.md) · [ライセンス (Apache-2.0)](../LICENSE)
