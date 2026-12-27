//! Offline verification using the same verifier as tauri-plugin-updater.
use base64::{engine::general_purpose::STANDARD, Engine};
use minisign_verify::{PublicKey, Signature};
use std::{env, error::Error, fs};

fn main() -> Result<(), Box<dyn Error>> {
    let mut args = env::args().skip(1);
    let encoded = args.next().ok_or("missing updater public key")?;
    let key = PublicKey::decode(&String::from_utf8(STANDARD.decode(encoded.trim())?)?)?;
    let files: Vec<_> = args.collect();
    if files.len() != 3 {
        return Err("expected three updater payloads".into());
    }
    for file in files {
        let text = fs::read_to_string(format!("{file}.sig"))?;
        let signature = Signature::decode(&String::from_utf8(STANDARD.decode(text.trim())?)?)?;
        key.verify(&fs::read(&file)?, &signature, true)?;
        println!("Signature OK: {file}");
    }
    Ok(())
}
