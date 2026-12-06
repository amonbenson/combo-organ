//! Copies `memory.x` to where the linker can find it and adds the linker scripts.

use std::env;
use std::fs;
use std::path::PathBuf;

fn main() {
    let out_directory = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    fs::write(out_directory.join("memory.x"), include_bytes!("memory.x")).unwrap();
    println!("cargo:rustc-link-search={}", out_directory.display());
    println!("cargo:rerun-if-changed=memory.x");

    println!("cargo:rustc-link-arg-bins=--nmagic");
    println!("cargo:rustc-link-arg-bins=-Tlink.x");
    println!("cargo:rustc-link-arg-bins=-Tdefmt.x");
}
