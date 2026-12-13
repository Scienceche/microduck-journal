@echo off
rem Junction determinism probe (2026-12-12). Reproduces the ORIGINAL build
rem environment of the deployed 3275fe71 binary from the RELOCATED toolchain:
rem C:\Users\c1349\.cargo and .rustup are now junctions to E:\rust\*, so the
rem exact original paths resolve. No CARGO_HOME/RUSTUP_HOME are set on purpose:
rem rustup defaults to %USERPROFILE%\.cargo and %USERPROFILE%\.rustup, which
rem is how the original environment ran. Expected: hash 3275fe7140e77194...
rem proving the E-toolchain is bit-equivalent and 4f5f9ea4 differs only in the
rem embedded %CARGO_HOME% registry path strings (probe_binary_paths.py: 766).
rem Archive: microduck-journal/tools/migration/. ASCII ONLY (AGENTS GBK rule).
set PATH=C:\Users\c1349\.cargo\bin;E:\duck_work\pkgconf;%PATH%
set PKG_CONFIG_SYSROOT_DIR=E:\duck_work\duck-aarch64-sysroot
set PKG_CONFIG_LIBDIR=E:\duck_work\duck-aarch64-sysroot\usr\lib\aarch64-linux-gnu\pkgconfig;E:\duck_work\duck-aarch64-sysroot\usr\share\pkgconfig
set PKG_CONFIG_ALLOW_CROSS=1
set RUSTFLAGS=-L E:\duck_work\duck-aarch64-sysroot\usr\lib\aarch64-linux-gnu
set CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_LINKER=E:\duck_work\zigld-aarch64.cmd
set CC_aarch64_unknown_linux_gnu=E:\duck_work\zigcc-aarch64-cc.cmd
set AR_aarch64_unknown_linux_gnu=C:\Users\c1349\.rustup\toolchains\stable-x86_64-pc-windows-msvc\lib\rustlib\x86_64-pc-windows-msvc\bin\llvm-ar.exe
set CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_AR=C:\Users\c1349\.rustup\toolchains\stable-x86_64-pc-windows-msvc\lib\rustlib\x86_64-pc-windows-msvc\bin\llvm-ar.exe
cd /d E:\duck_work\kissqy-firmware
cargo build --release -p mediad --target aarch64-unknown-linux-gnu
exit /b %ERRORLEVEL%
