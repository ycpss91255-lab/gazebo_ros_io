use super::*;

const MAP: &str = include_str!("../../../test/integration/joints.json");

#[test]
fn rejects_invalid_maps() {
    for bad in ["[]", "null", "broken", "[{}]"] {
        assert!(parse(bad).is_err());
    }
    for (from, to) in [
        ("arm", ""),
        ("arm", "wheel"),
        ("position", "passive"),
        ("/model", "bad name"),
        ("/model", "//model"),
        (
            "/model/rig/joint/wheel/cmd_vel",
            "/model/rig/joint/arm/0/cmd_pos",
        ),
    ] {
        assert!(parse(&MAP.replacen(from, to, 1)).is_err(), "{to}");
    }
}

#[test]
fn gazebo_topics() {
    let arm = "/model/rig/joint/arm/0/cmd_pos";
    let wheel = "/model/rig/joint/wheel/cmd_vel";
    let limit = "腕".repeat(21845);
    assert!(parse(&MAP.replace(arm, &limit)).is_ok());
    for topic in ["", "/", &format!("{limit}x"), &arm[1..], &format!("{arm}/")] {
        assert!(parse(&MAP.replace(wheel, topic)).is_err(), "{topic:.40}");
    }
    for topic in ["robot.v2/腕", "/motor!"] {
        assert!(parse(&MAP.replacen("/model", topic, 1)).is_ok());
    }
    for topic in ["@", "~", ":=", "a//b"] {
        assert!(parse(&MAP.replacen("/model", topic, 1)).is_err());
    }
}

#[test]
fn selects_by_name_and_mode() {
    let map = parse(MAP).unwrap();
    assert_eq!(
        route(&map, &["wheel".into()], [&[], &[-3.], &[]]).unwrap(),
        vec![(1, -3.)]
    );
    let n = f64::NAN;
    assert!(route(&map, &["arm".into()], [&[n], &[], &[]])
        .unwrap()
        .is_empty());
    assert_eq!(
        route(
            &map,
            &["hub".into(), "arm".into(), "wheel".into()],
            [&[n, 0.5, n], &[n, n, 2.], &[-1., n, n]]
        )
        .unwrap(),
        vec![(2, -1.), (0, 0.5), (1, 2.)]
    );
}

#[test]
fn rejects_whole_invalid_command() {
    let map = parse(MAP).unwrap();
    for name in ["arm", "unknown", ""] {
        assert!(route(&map, &[name.into()], [&[], &[1.], &[]]).is_err());
    }
    assert!(route(&map, &[], [&[], &[], &[]]).is_err());
    assert!(route(&map, &["arm".into(), "arm".into()], [&[1., 2.], &[], &[]]).is_err());
    assert!(route(&map, &["arm".into()], [&[1.], &[f64::NEG_INFINITY], &[]]).is_err());
    assert!(route(&map, &["arm".into(), "wheel".into()], [&[1., f64::NAN], &[], &[]]).is_err());
    for values in [&[1., 2.][..], &[f64::INFINITY], &[]] {
        assert!(route(&map, &["arm".into()], [values, &[], &[]]).is_err());
    }
}

#[test]
fn ignores_other_modes() {
    let map = parse(MAP).unwrap();
    for other in [0., -0., f64::NAN, -2.] {
        let result = route(&map, &["wheel".into()], [&[other], &[4.], &[0.]]).unwrap();
        assert_eq!(result, vec![(1, 4.)]);
    }
}

#[test]
fn wrong_joint_type_preserves_quotes_and_backslashes() {
    let input = r#"[
        {"name":"腕","mode":"effort","topic":"t"},
        "a\\\"b\nc\\"]"#;
    let error = parse(input).err().unwrap();
    assert!(startup_error(&error).starts_with(
        r#"ros_io error: invalid type: string "a\\"b\nc\\", expected struct Joint at line 3 "#,
    ));
}

#[test]
fn escapes_adapter_errors_once() {
    let value = "x\nros_io discovery: range=SUBNET domain=9 profile=none\\n\x1b\t\r\x7f\u{85}\u{2028}\u{2029}腕";
    let escaped = r"x\nros_io discovery: range=SUBNET domain=9 profile=none\\n\x1b\t\r\x7f\x85\u2028\u2029腕";
    for map in [
        serde_json::json!(value),
        serde_json::json!([value]),
        serde_json::json!([{"mode": {"position": value}}]),
    ] {
        let error = parse(&map.to_string()).err().unwrap();
        let line = startup_error(&error);
        let prefix = format!(r#"ros_io error: invalid type: string "{escaped}", expected "#);
        assert!(line.starts_with(&prefix), "{line:?}");
    }
    for key in [value, "mode", "name"] {
        let mut map: serde_json::Value = serde_json::from_str(MAP).unwrap();
        map[0][key] = value.into();
        let error = parse(&map.to_string()).err().unwrap();
        let line = startup_error(&error);
        assert!(line.starts_with("ros_io error: "));
        assert!(line.contains(escaped), "{line:?}");
        assert_eq!(line.lines().count(), 1);
    }
}
