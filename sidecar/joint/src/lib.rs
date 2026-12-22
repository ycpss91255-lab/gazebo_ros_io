use serde::Deserialize;
use std::collections::HashSet;

#[derive(Deserialize, Debug)]
#[serde(rename_all = "lowercase")]
pub enum Mode {
    Position,
    Velocity,
    Effort,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Joint {
    pub name: String,
    pub mode: Mode,
    pub topic: String,
}

pub fn parse(input: &str) -> Result<Vec<Joint>, String> {
    let map: Vec<Joint> = serde_json::from_str(input).map_err(|e| e.to_string())?;
    if map.is_empty() {
        return Err("empty joint map".into());
    }
    let mut names = HashSet::new();
    let mut topics = HashSet::new();
    for joint in &map {
        let name = &joint.name;
        let topic = &joint.topic;
        if name.is_empty()
            || name.contains(char::is_whitespace)
            || name.contains(char::is_control)
            || !names.insert(name)
        {
            return Err(format!("invalid or duplicate joint {name:?}"));
        }
        if !topic.starts_with('/')
            || topic.len() > 65535
            || topic[1..].split('/').any(|s| {
                s.is_empty()
                    || !s
                        .bytes()
                        .all(|b| b.is_ascii_alphanumeric() || b"_-".contains(&b))
            })
            || !topics.insert(topic)
        {
            return Err(format!("invalid or duplicate gz topic {topic:?}"));
        }
    }
    Ok(map)
}

pub fn route(
    map: &[Joint],
    names: &[String],
    fields: [&[f64]; 3],
) -> Result<Vec<(usize, f64)>, String> {
    if names.is_empty()
        || fields
            .iter()
            .any(|v| !v.is_empty() && v.len() != names.len())
    {
        return Err("expected names and empty or equally sized command arrays".into());
    }
    let mut seen = HashSet::new();
    let mut commands = Vec::new();
    for (i, name) in names.iter().enumerate() {
        if !seen.insert(name) {
            return Err(format!("duplicate joint {name}"));
        }
        let index = map
            .iter()
            .position(|j| j.name == *name)
            .ok_or_else(|| format!("unknown joint {name}"))?;
        let mode = &map[index].mode;
        let selected = match mode {
            Mode::Position => 0,
            Mode::Velocity => 1,
            Mode::Effort => 2,
        };
        let value = *fields[selected]
            .get(i)
            .ok_or_else(|| format!("missing {mode:?} for {name}"))?;
        if value.is_infinite()
            || fields
                .iter()
                .enumerate()
                .any(|(k, v)| k != selected && v.get(i).is_some_and(|x| !x.is_nan()))
        {
            return Err(format!("expected only {mode:?} for {name}, finite or NaN"));
        }
        if value.is_finite() {
            commands.push((index, value))
        }
    }
    Ok(commands)
}

#[cfg(test)]
mod tests;
