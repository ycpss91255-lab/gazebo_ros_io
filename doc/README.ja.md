# gazebo_ros_io

[English](../README.md) · [繁體中文](../doc/README.zh-TW.md) · [简体中文](../doc/README.zh-CN.md)

このリポジトリは Gazebo 向け ROS 2 Jazzy I/O 層のひな形です。ブリッジとカスタムノードは未実装です。

Gazebo Harmonic のシミュレーターイメージには Ubuntu 24.04 と OSRF パッケージを使い、ROS は含めない予定です。独立した I/O 層は Jazzy のみに対応し、Gazebo Transport と `ros_gz_bridge` を使う予定です。カスタムノードには Rust と `r2r` を使う予定です。

## トピック仕様（計画中） — PLANNED

| 方向 | トピックまたはストリーム | 用途 |
| --- | --- | --- |
| 配信 | `/clock` | シミュレーション時刻 |
| 配信 | `/joint_states` | 関節の状態フィードバック |
| 配信 | カメラ画像と `camera_info` | 画像とキャリブレーション情報 |
| 配信 | 深度画像、レーザースキャン、点群、IMU | シーンに存在するセンサーのデータ |
| 配信 | TF (`/tf`) | シーンから取得できる座標系の変換 |
| 購読 | `/cmd_vel` | 移動台車の速度指令 |
| 購読 | `/joint_command` | 関節名を指定し、駆動モードに応じて位置、速度、力またはトルクの目標値を送信。受動関節は除外。 |

[移行計画](../SOURCE.md) · [ライセンス (Apache-2.0)](../LICENSE)
