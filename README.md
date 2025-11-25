# Arcade Launcher

An immersive, full-screen PyQt6-based launcher for showcasing games at the **iCan Winter Expo 2026**. It presents each title with a dynamic, responsive layout: gradient-rendered title text, properly spaced author names, large thumbnail imagery, and edge-aligned author photos that intelligently avoid obstructing faces. It also integrates seamless automatic controller profile switching via **AntiMicroX** so each game has correct input mappings when launched.

---
## Table of Contents
1. [Key Features](#key-features)
2. [Screens & Flow](#screens--flow)
3. [Requirements](#requirements)
4. [Quick Start](#quick-start)
5. [Configuration (`config.json`)](#configuration-configjson)
6. [Assets & Folder Structure](#assets--folder-structure)
7. [Architecture Overview](#architecture-overview)
8. [Layout & Image Placement Logic](#layout--image-placement-logic)
9. [Controller Profile Integration](#controller-profile-integration)
10. [Input Controls](#input-controls)
11. [Animation & Visual Styling](#animation--visual-styling)
12. [Customization & Extension](#customization--extension)
13. [Troubleshooting](#troubleshooting)
14. [Future Enhancements](#future-enhancements)

---
## Key Features
- **Responsive Unified Layout**: A single layout builder handles any number of authors (1–4) gracefully without per-layout hacks.
- **Non-Obstructive Thumbnail Placement**: Thumbnail height and vertical shift adapt based on author count to reduce overlap.
- **Automatic Controller Profile Switching**: Applies the launcher profile on startup and game-specific profiles when launching, then restores the launcher profile afterwards.
- **Focus Preservation**: AntiMicroX is minimized shortly after profile application to keep keyboard/controller focus on the launcher.
- **High-Fidelity Gradient Text**: Titles rendered with a multi-stop diagonal gradient via a custom `GradientLabel` painter path for crisp edges.
- **Visual Depth**: Rounded author images, soft drop shadows, large arrow navigation icons, translucent framed text block, diagonal background gradient + radial vignette.
- **Smooth Transitions**: Horizontal slide animation plus opacity fade for content when navigating between games.
- **Config-Driven**: Games, profiles, executable paths, and images are all externalized in `config.json`.

---
## Screens & Flow
1. **Launcher Start**: Loads config, applies launcher controller profile, displays first game.
2. **Navigation**: Left/right bracket keys (`[ ]`), arrow keys, or on-screen arrow buttons animate to previous/next game.
3. **Launch Game**: Press `Enter`, `Space`, or `Return` to run the game executable. Launcher hides, game runs, then launcher returns full-screen and restores its controller profile.
4. **Exit**: Press `Esc` to quit.

---
## Requirements
| Component | Version / Notes |
|-----------|-----------------|
| Python    | 3.11+ (tested)  |
| PyQt6     | Latest stable   |
| AntiMicroX (optional for profiles) | Windows build installed / on PATH or absolute path configured |
| Game executables | Accessible paths (absolute recommended) |

Install PyQt6 (if not present):
```powershell
pip install PyQt6
```

---
## Quick Start
1. Place game thumbnails and author images into the `assets/` subfolders (`thumbs/` and `authors/`).
2. Create or edit `config.json` with game entries (see schema below).
3. (Optional) Create AntiMicroX profiles (`.amgp` files) for each game and one launcher profile.
4. Run the launcher:
```powershell
python launcher.py
```
5. Navigate and launch.

---
## Configuration (`config.json`)
The launcher expects a JSON file at the working directory root. Example:
```json
{
	"launcher_controller_profile": "profiles/launcher.joystick.amgp",
	"antimicrox_exe": "C:/Program Files/AntiMicroX/bin/antimicrox.exe",
	"programs": [
		{
			"title": "Sky Rift",
			"authors": ["Alice", "Bob"],
			"author_images": [
				"assets/authors/alice.png",
				"assets/authors/bob.png"
			],
			"thumbnail": "assets/thumbs/skyrift.png",
			"exe_path": "C:/Games/SkyRift/SkyRift.exe",
			"controller_profile": "profiles/skyrift.joystick.amgp"
		},
		{
			"title": "Crystal Field",
			"authors": ["Dana", "Eric", "Fiona"],
			"author_images": [
				"assets/authors/dana.png",
				"assets/authors/eric.png",
				"assets/authors/fiona.png"
			],
			"thumbnail": "assets/thumbs/crystalfield.png",
			"exe_path": "C:/Games/CrystalField/run_game.exe"
		}
	]
}
```
### Fields
- `launcher_controller_profile` (optional): Profile applied on launcher focus.
- `antimicrox_exe` (optional): Absolute path or name in PATH; defaults to `antimicrox`.
- `programs`: Array of game definitions.
	- `title`: Display name.
	- `authors`: Ordered list of author names (used for display formatting: `A & B` when exactly two).
	- `author_images`: Image paths for author photos (1–4). Order maps directly to placement across the screen.
	- `thumbnail`: Central game art shown beneath title block.
	- `exe_path`: Executable or script to run. Use absolute paths for reliability.
	- `controller_profile` (optional): AntiMicroX profile for the game.

All paths may be relative (recommended inside workspace) or absolute. Missing optional fields are safely ignored.

---
## Assets & Folder Structure
```
ArcadeLauncher/
├─ launcher.py
├─ config.json
├─ README.md
└─ assets/
	 ├─ authors/      # Author photos (PNG/JPG) – transparent backgrounds ideal
	 ├─ thumbs/       # Game thumbnails – square/near-square recommended
	 └─ noise.png     # Optional subtle texture overlay
```
### Image Guidelines
- Prefer PNG with transparency for author images; launcher rounds corners and adds shadows.
- Recommended min resolution: 600px height for clarity on large displays.
- Thumbnails are scaled proportionally; square or 4:5 aspect works best.
- Keep file sizes modest (<1MB) to reduce load time.

---
## Architecture Overview
| Component | Responsibility |
|-----------|----------------|
| `GradientLabel` | Custom text painting with multi-line manual wrapping and diagonal gradient fill for crisp pixel edges. |
| `ImagesRegion` | Dynamically lays out authors and central thumbnail, handling non-overlap height logic and single/multi-author adjustments. |
| `ArcadeLauncher` | Main window, animation coordination, controller profile lifecycle, event handling, and unified layout building. |

### High-Level Flow
1. `ArcadeLauncher.__init__` loads config and sets UI theme.
2. `update_game()` builds initial content via `build_game_layout()`.
3. Navigation triggers `slide_to_game()` which constructs a temporary dual-pane container, animates position + fade, then finalizes content.
4. Launching a game uses `subprocess.run()` and profile switching wrappers.

---
## Layout & Image Placement Logic
The `ImagesRegion.layout_images()` method performs these steps:
1. Load & scale the thumbnail first to determine vertical real estate (`thumb_h = region_height * THUMB_SCALE_RATIO`).
2. Decide whether to reserve non-overlapping space below the thumbnail using thresholds:
	 - `MIN_AUTHOR_HEIGHT_RATIO` ensures authors retain visual impact (≥55% of region height after reservation).
	 - If insufficient height remains, authors use full height and may overlap behind/around the thumbnail.
3. Author images are scaled to target height, clamped to 90% of their horizontal segment width to prevent crowding.
4. Single-author case reserves left space for thumbnail + gap, centering the author in remaining width.
5. Multi-author (≥3) shifts thumbnail downward (`MULTI_AUTHOR_THUMB_DOWN_SHIFT`) while keeping a bottom margin.
6. Drop shadows applied to both thumbnail and author images for depth; authors always drawn first, thumbnail raised above them.

This approach avoids brittle absolute coordinates and gracefully degrades when image dimensions vary.

---
## Controller Profile Integration
The launcher optionally interacts with **AntiMicroX**:
1. On startup: Applies `launcher_controller_profile` if present.
2. On game launch: Applies the game-specific `controller_profile` before running the executable.
3. On return: Re-applies the launcher profile.
4. Window handling: Launches AntiMicroX, then schedules two attempts (300ms & 900ms) to minimize its window via Win32 APIs and refocus the launcher.

### Executable Resolution
- Absolute path or PATH search (via `shutil.which`).
- Strips accidental surrounding quotes.
- Verifies execute permission (`os.access(..., os.X_OK)`).
- Previous instance of AntiMicroX launched by the launcher is terminated before starting a new one.

### Profile Files
AntiMicroX profiles (`.amgp`) must exist at the given paths; missing profiles are logged but do not crash the launcher.

---
## Input Controls
| Action | Keys |
|--------|------|
| Previous Game | `[` or Left Arrow |
| Next Game | `]` or Right Arrow |
| Launch Game | `Enter`, `Return`, `Space` |
| Exit Launcher | `Esc` |

Controller navigation depends on applied AntiMicroX mappings (e.g., mapping bumpers to left/right, A to launch).

---
## Animation & Visual Styling
| Element | Technique |
|---------|-----------|
| Title Text | `GradientLabel` painter path + multi-stop diagonal gradient |
| Background | Aggressive multi-stop diagonal linear gradient (blue → violet → pink) |
| Vignette | Radial gradient overlay for focal darkening edges |
| Author/Thumbnail Images | Rounded corners via masked pixmap + drop shadows |
| Navigation Buttons | Scaled PNG icon only, left/right positioned, press-scale animation sequence |
| Transition | `QParallelAnimationGroup`: position (`QPropertyAnimation` on container) + opacity fade for new content |

Timing constants (e.g., 520ms slide) tuned for perceived smoothness without sluggishness.

---
## Customization & Extension
### Adding a New Game
1. Place author and thumbnail images in `assets/authors/` and `assets/thumbs/`.
2. Append a new object to `programs` in `config.json`.
3. (Optional) Provide a `controller_profile` if unique mappings are required.

### Adjusting Appearance
- Change gradient colors: modify `LIGHT_TEXT_GRADIENT_COLORS` in `launcher.py`.
- Increase thumbnail prominence: raise `THUMB_SCALE_RATIO` (e.g., from `0.60` to `0.70`).
- Modify spacing under expo bubble: adjust `TITLE_VERTICAL_OFFSET` or padding logic in `dynamic_top_offset()`.
- Shadow intensity: tweak `AUTHOR_SHADOW_ALPHA` or blur radius constants.
- Frame styling: edit `BLOCK_BG_COLOR`, `BLOCK_BORDER_GRADIENT`, or `TITLE_BLOCK_RADIUS`.

### Supporting More Authors
Current logic supports 1–4; to extend beyond:
1. Increase horizontal segment calculation or provide row wrapping.
2. Consider reducing `THUMB_SCALE_RATIO` to reclaim vertical space.
3. Add adaptive scaling threshold per author count.

### Integrating Other Input Mappers
Replace AntiMicroX logic inside `apply_controller_profile()` with calls to alternative tools (e.g., reWASD CLI) while retaining process tracking & minimize/refocus steps.

---
## Troubleshooting
| Issue | Cause | Resolution |
|-------|-------|------------|
| "AntiMicroX executable not found" | Wrong path or not in PATH | Verify `antimicrox_exe` absolute path or add to PATH. |
| Profile not applied | Missing `.amgp` file | Check path in `config.json`; ensure file exists. |
| Thumbnail overlaps faces too much | Authors forced full height | Lower `THUMB_SCALE_RATIO` or raise `MIN_AUTHOR_HEIGHT_RATIO` (inside layout code). |
| Launcher loses focus after profile apply | Minimize timing too early | Adjust `QTimer.singleShot` delays (300 / 900 ms) in `apply_controller_profile()`. |
| Slow image load | Large image files | Downscale assets and/or convert to compressed PNG. |
| Jagged text edges | Font missing / fallback | Ensure retro font installed or bundle alternative. |

### Logging
Profile events appear in console with `[Controller]` prefix.

### Windows Dialog Warning
If you see `Unable to initialize Windows common controls`, it usually does not affect the launcher; occurs if Godot (or other game) initializes before some system libraries are fully loaded. Typically safe to ignore.

---
## Future Enhancements
- On-screen toast for profile switches.
- Optional in-launcher video previews.
- Asset preloading & asynchronous loading to reduce frame hitches.
- Config flag to disable AntiMicroX minimize behavior.
- DPI scaling adjustments for ultra-high-resolution displays.
- Theme packs (alternate gradient sets).

---
## Contributing
1. Keep changes focused; avoid broad refactors unless necessary.
2. Maintain existing constants naming for consistency.
3. Test navigation, launch, and profile switching after modifications.

---
## Running & Development Commands
Launch the application (PowerShell):
```powershell
python launcher.py
```
Run with a specific Python version:
```powershell
py -3.11 launcher.py
```

---
## Disclaimer
This launcher was tailored for an expo environment; some shortcuts (e.g., hard-coded animation durations) prioritize presentation impact over general-purpose flexibility.

