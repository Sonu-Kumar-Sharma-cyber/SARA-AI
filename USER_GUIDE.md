# SARA v2.0 User Guide

## Running SARA
- **Electron Desktop UI (Windows):** Double-click `Start SARA.bat` or run `npm start`.
- **CLI Fast/Autonomous Execution:**
  ```powershell
  python main.py doctor
  python main.py status
  python main.py run "Open Chrome"
  python main.py run --dry-run "Scroll down"
  ```

## Instant Local Commands (Zero LLM Latency)
`Open Chrome`, `Open Notepad`, `Open Calculator`, `Chrome kholo`, `Scroll down`, `Scroll up`, `Volume up`, `Volume down`, `Mute`, `Next tab`, `Previous tab`, `Close window`, `Minimize window`, `Maximize window`, `Take screenshot`, `Pause`, `Resume`, `Play`, `Stop`, `Lock computer`.

## Emergency Interrupts & Control
- **Abort immediately:** Press `Esc` twice within 600 ms, or press `Ctrl+Shift+Esc`.
- **Pause Drive Mode:** Move the physical mouse or press any physical key. SARA distinguishes its own synthetic input from yours and releases all held mouse buttons/keys on cancel.

## Drawing & Media Editing
- **Drawing Engine:** Supports smooth Catmull-Rom `draw_path` and built-in parametric `draw_shape` (`heart`, `circle`, `star`, `arrow`, `rectangle`, `triangle`, `spiral`, `polygon`, `freehand`) with canvas profiles for MS Paint, Paint.NET, Photoshop, Krita, GIMP, Canva, Figma, and Excalidraw.
- **Photo & Video Editing:** Local Pillow/OpenCV image edits and FFmpeg video trimming, merging, compression, 9:16/16:9 export, audio extraction, thumbnails, and subtitle burning — always preserving originals by default.
