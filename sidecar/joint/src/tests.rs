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
