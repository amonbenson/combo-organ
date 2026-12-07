//! Copies the chip's memory layout to `memory.x`, where the linker finds it, and adds the
//! linker scripts.

use std::env;
use std::fs;
use std::path::PathBuf;

fn main() {
    // The chip comes from the `rp2350` or `rp2040` feature, exactly one of them.
    let is_rp2350 = env::var_os("CARGO_FEATURE_RP2350").is_some();
    let is_rp2040 = env::var_os("CARGO_FEATURE_RP2040").is_some();
    let memory_layout: &[u8] = match (is_rp2350, is_rp2040) {
        (true, false) => include_bytes!("memory-rp2350.x"),
        (false, true) => include_bytes!("memory-rp2040.x"),
        _ => panic!(
            "enable exactly one chip feature: rp2350 (the default) or rp2040 (with --no-default-features)"
        ),
    };

    let out_directory = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    fs::write(out_directory.join("memory.x"), memory_layout).unwrap();
    println!("cargo:rustc-link-search={}", out_directory.display());
    println!("cargo:rerun-if-changed=memory-rp2350.x");
    println!("cargo:rerun-if-changed=memory-rp2040.x");

    println!("cargo:rustc-link-arg-bins=--nmagic");
    println!("cargo:rustc-link-arg-bins=-Tlink.x");
    println!("cargo:rustc-link-arg-bins=-Tdefmt.x");
}
