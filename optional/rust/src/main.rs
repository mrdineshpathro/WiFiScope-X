//! Offline JSON-lines validator for administrator-supplied read-only router counters.
//! It performs no networking and does not contact or authenticate to a router.
use serde_json::{json, Value};
use std::io::{self, BufRead};

fn valid_mac(value: &str) -> bool {
    let parts: Vec<&str> = value.split(':').collect();
    parts.len() == 6 && parts.iter().all(|part| part.len() == 2 && part.chars().all(|c| c.is_ascii_hexdigit()))
}

fn validate(record: &Value) -> Result<Value, &'static str> {
    let object = record.as_object().ok_or("record must be a JSON object")?;
    let mac = object.get("mac").and_then(Value::as_str).ok_or("stable MAC identity is required")?;
    if !valid_mac(mac) { return Err("invalid MAC address"); }
    let rx = object.get("rx_bytes").and_then(Value::as_u64).ok_or("rx_bytes must be a non-negative integer")?;
    let tx = object.get("tx_bytes").and_then(Value::as_u64).ok_or("tx_bytes must be a non-negative integer")?;
    let hostname = object.get("hostname").and_then(Value::as_str).unwrap_or("");
    if hostname.len() > 253 { return Err("hostname is too long"); }
    Ok(json!({
        "mac": mac.to_ascii_lowercase(),
        "rx_bytes": rx,
        "tx_bytes": tx,
        "hostname": hostname,
        "source": "validated_external_adapter",
        "scope": "router_reported_per_device"
    }))
}

fn main() {
    for line in io::stdin().lock().lines() {
        match line {
            Ok(text) if text.trim().is_empty() => continue,
            Ok(text) => {
                let result = serde_json::from_str::<Value>(&text)
                    .map_err(|_| "invalid JSON")
                    .and_then(|value| validate(&value));
                let output = match result {
                    Ok(valid) => json!({"ok": true, "record": valid}),
                    Err(error) => json!({"ok": false, "error": error}),
                };
                println!("{}", output);
            }
            Err(_) => {
                println!("{{\"ok\":false,\"error\":\"input read error\"}}");
                std::process::exit(1);
            }
        }
    }
}
