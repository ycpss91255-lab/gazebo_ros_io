use futures::{FutureExt, StreamExt};
use joint_command::{parse, route, startup_error};
use r2r::{sensor_msgs::msg::JointState, std_msgs::msg::Float64, QosProfile};
use std::{env, fs, time::Duration};

fn main() {
    if let Err(error) = run() {
        eprintln!("{}", startup_error(&error));
        std::process::exit(1);
    }
}

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let map = parse(&fs::read_to_string(env::var("GZ_JOINT_MAP")?)?)?;
    let prefix = env::var("GZ_JOINT_PREFIX")?;
    let topic = |index| format!("{prefix}/j{index}");
    if env::args().nth(1).as_deref() == Some("--bridge") {
        let rules: Vec<_> = map
            .iter()
            .enumerate()
            .map(|(i, j)| {
                serde_json::json!({
                    "ros_topic_name":topic(i),"gz_topic_name":j.topic,
                    "ros_type_name":"std_msgs/msg/Float64","gz_type_name":"gz.msgs.Double",
                    "direction":"ROS_TO_GZ"
                })
            })
            .collect();
        println!("{}", serde_json::to_string(&rules)?);
        return Ok(());
    }
    let context = r2r::Context::create()?;
    let mut node = r2r::Node::create(context, "joint_command", "")?;
    let publishers = (0..map.len())
        .map(|i| node.create_publisher::<Float64>(&topic(i), QosProfile::default()))
        .collect::<Result<Vec<_>, _>>()?;
    let mut input =
        node.subscribe::<JointState>("/joint_command", QosProfile::default().keep_last(10))?;
    loop {
        node.spin_once(Duration::from_millis(10));
        while let Some(Some(msg)) = input.next().now_or_never() {
            match route(&map, &msg.name, [&msg.position, &msg.velocity, &msg.effort]) {
                Ok(commands) => {
                    for (index, data) in commands {
                        publishers[index].publish(&Float64 { data })?;
                    }
                }
                Err(error) => eprintln!("Rejected /joint_command: {error}"),
            }
        }
    }
}
