# gazebo_ros_io

[English](../README.md) · [繁體中文](../doc/README.zh-TW.md) · [简体中文](../doc/README.zh-CN.md)

Jazzy サイドカーはホストネットワーク上で `ros_gz_bridge` を使い、Gazebo Harmonic と通信します。付属の YAML は統合テスト用ワールドに対応します。変更する場合は、起動前に完成した YAML をマウントし、コンテナ内のパスをサイドカー内でのみ `GZ_BRIDGE_CONFIG` に指定します。

Gazebo がチェックアウトごとに確保したドメインを含む 4 項目をそのまま各コンテナに渡します。すべて未設定の場合のみ以下の既定値を使います。シミュレーションごとに異なるドメイン（1～232）とパーティションを使います。ROS の探索範囲を広げるには明示的に `SUBNET` を指定します。Gazebo はループバックを使います。

```sh
ROS_DOMAIN_ID=215
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
GZ_PARTITION=gazebo_ros_io
GZ_IP=127.0.0.1
```

各 ROS コンテナでイメージ内の UDPv4 プロファイルと `--ipc=none` を使います。Jazzy は `LOCALHOST` で共有メモリを追加するため、IPC を無効にすると Fast DDS が SHM 登録エラーを出力します。テストでは UDP の実受信、移動、`mujoco_ros_io` の既定値で動くパブリッシャーとの間で `/clock` と `/joint_states` が双方向に分離されることを確認します。 `LOCALHOST` では `/dev/shm` が存在すると ROS のセットアップが終了します。

```sh
docker build -t gazebo_ros_io:bridge sidecar
docker run --rm --network host --ipc=none gazebo_ros_io:bridge
```

ROS を含まず `gz-up headless` が使えるローカルの OSRF Harmonic イメージのタグを `GZ_IMAGE` に指定し、リポジトリ直下で実行します。どちらのテストも `gz-harmonic` が必要で、`/opt/ros` があるイメージは拒否します。シミュレーターは自動取得しません。`GZ_BRIDGE_CONFIG` と `GZ_JOINT_MAP` は Jazzy サイドカーでのみ設定します。

```sh
GZ_IMAGE=local/gazebo:headless bash test/integration/run.sh
GZ_IMAGE=local/gazebo:headless bash test/integration/joints.sh
```

`run.sh` の既定値は `IT_RENDERER=software`（llvmpipe）です。`/dev/dxg` と `/usr/lib/wsl` が使える WSL では、`IT_RENDERER=d3d12` でハードウェア描画を有効にできます。テストは Gazebo の Ogre2 レンダラー名を表示します。設定値が無効な場合や、名前を取得できない場合、設定と一致しない場合は失敗します。

## 検証済みの ROS トピック

| 方向 | トピックまたはストリーム | 用途 |
| --- | --- | --- |
| 配信 | `/clock` | シミュレーション時刻 |
| 配信 | `/joint_states` | 関節の状態フィードバック |
| 配信 | `/camera/image`, `/camera/camera_info` | 画像とキャリブレーション情報 |
| 配信 | `/depth`, `/scan`, `/points`, `/imu` | シーンに存在するセンサーのデータ |
| 配信 | TF (`/tf`) | シーンから取得できる座標系の変換 |
| 購読 | `/cmd_vel` | 移動台車の速度指令 |
| 購読 | `/joint_command` | 関節名を指定し、駆動モードに応じて位置、速度、力またはトルクの目標値を送信。受動関節は除外。 |

## /joint_command

マウントした JSON のパスを `GZ_JOINT_MAP` に設定すると、Rust/r2r の購読ノードが起動し、既定または `GZ_BRIDGE_CONFIG` で指定した設定に `std_msgs/msg/Float64` → `gz.msgs.Double` の規則が加わります。未設定時はブリッジのみ起動します。`joint_command` センサーのフィールドを空でない配列で指定します。名前と Gazebo の絶対トピックはそれぞれ一意とし、パスの各要素には ASCII 英数字、下線、ハイフンを使います。ROS の `/joint_command` 名前空間を予約し、ワールドに対応するコントローラーを配置します。ApplyJointForce のトピックは `/model/<model>/joint/<joint>/cmd_force` 固定です。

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
docker run --rm --network host --ipc=none \
  -v "$PWD/test/integration/joints.json:/map.json:ro" -e GZ_JOINT_MAP=/map.json \
  -v "$PWD/test/integration/joints.yaml:/rules.yaml:ro" -e GZ_BRIDGE_CONFIG=/rules.yaml gazebo_ros_io:bridge
```

## PLANNED

シーン内のセンサー情報からブリッジ設定の YAML を自動生成する機能は計画中です。

[移行計画](../SOURCE.md) · [ライセンス (Apache-2.0)](../LICENSE)
