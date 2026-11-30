# ELDAHEHA Desktop

The Windows desktop client is packaged with Tauri 2 after the web client is configured.

Prerequisites on the build machine:
- Node.js LTS and npm
- Rust stable toolchain
- Microsoft C++ Build Tools and WebView2 runtime

Build steps:
1. From `frontend`, install the JavaScript dependencies with `npm install`.
2. Install the Tauri CLI and initialize the desktop shell using the official Tauri 2 guide.
3. Configure the Tauri frontend distribution to use the files in this directory (the PWA remains the shared UI).
4. Build a Windows installer with the Tauri bundler on a Windows build runner.

The repository intentionally does not commit generated installers, signing certificates, or private keys. A Windows installer must be built and tested on a Windows runner and signed with a certificate controlled by the publisher.
