use serde::Deserialize;
use std::{collections::HashSet, fmt::Write};

pub fn startup_error(error: &dyn std::fmt::Display) -> String {
    let mut line = String::from("ros_io error: ");
    for c in error.to_string().chars() {
        match c {
            '\\' => line.push_str(r"\\"),
            '\n' => line.push_str(r"\n"),
            '\t' => line.push_str(r"\t"),
            '\r' => line.push_str(r"\r"),
            '\u{2028}' => line.push_str(r"\u2028"),
            '\u{2029}' => line.push_str(r"\u2029"),
            c if c.is_control() => write!(line, "\\x{:02x}", c as u32).unwrap(),
            _ => line.push(c),
        }
    }
    line
}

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

fn invalid_string(input: &str, error: &serde_json::Error) -> Option<String> {
    let line = input.lines().nth(error.line().checked_sub(1)?)?;
    let prefix = line.get(..error.column())?;
    let (start, _) = prefix.strip_suffix('"')?.rmatch_indices('"').find(|(i, _)| {
        let slashes = prefix[..*i].bytes().rev().take_while(|&b| b == b'\\');
        slashes.count() % 2 == 0
    })?;
    serde_json::from_str(&prefix[start..]).ok()
}

fn map_error(input: &str, error: serde_json::Error) -> String {
    let message = error.to_string();
    if message.starts_with("invalid type: string ") {
        if let Some(value) = invalid_string(input, &error) {
            return message.replacen(&format!("{value:?}"), &format!("\"{value}\""), 1);
        }
    }
    message
}

pub fn parse(input: &str) -> Result<Vec<Joint>, String> {
    let map: Vec<Joint> = serde_json::from_str(input).map_err(|e| map_error(input, e))?;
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
            return Err(format!("invalid or duplicate joint \"{name}\""));
        }
        if topic.is_empty()
            || topic == "/"
            || topic.len() > 65535
            || topic.contains([' ', '~', '@'])
            || topic.contains("//")
            || topic.contains(":=")
            || !topics.insert(topic.trim_matches('/'))
        {
            return Err(format!("invalid or duplicate gz topic \"{topic}\""));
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
        for (k, field) in fields.iter().enumerate() {
            let Some(&x) = field.get(i) else { continue };
            let label = ["position", "velocity", "effort"][k];
            if x.is_infinite() {
                return Err(format!("infinite {label} for {name}"));
            }
            if k != selected && x != 0.0 && !x.is_nan() {
                eprintln!("Warning: ignoring {label}={x} for {name} ({mode:?} mode)");
            }
        }
        if value.is_finite() {
            commands.push((index, value))
        }
    }
    Ok(commands)
}

#[cfg(test)]
mod tests;
