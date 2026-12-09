# MacTal Gear Builder 1.1

A unified native Apple Silicon macOS builder, based on the **MGS4 Native Builder v1.2** source from the repository's `mgs4-builder-v1.2` release tag.

## Games

- **Metal Gear Solid** — dedicated MGS1 Native builder, own `mgs1-iOS-Mac-native` source checkout, own game-file selectors and outputs.
- **Metal Gear Solid 2** — dedicated Master Collection builder, own `mgs2-iOS-Mac-native` checkout, required base/update/DLC NSP selection, and macOS/iOS/Both targets. Packs the Konami collection menu (program 0) together with the patched gameplay (program 1); version 2.1.0 (`v720896`) is required for the exact-build gameplay hooks.
- **Metal Gear Solid 4** — original MGS4 Native Builder v1.2 interface and building logic, including PC texture handling, CRC verification, optional ISO, reused dumps, target selection, and console. Uses `mgs4-iOs-Mac-native`.
- **Metal Gear Solid 3**, **Metal Gear Solid: Peace Walker** — show "Working in progress" then remain in the game selection screen.

The MGS2 builder requires the base and **2.1.0 update** NSPs, your own `prod.keys`, and one required DLC NSP. It creates a managed symlink-only NSP input folder under the MGS2 workspace, uses the registered program-0 profile (not `--provisional`), and outputs `MGS2.app`, `MGS2.ipa`, or both. Gameplay fixups are supplied by program 1, not by a new replacement game executable. The generated app keeps the original game menu before the gameplay. Other games retain their own separate checkouts, preferences, and build flows.

The MGS1 builder asks for your own `prod.keys`, a base-game NSP, and a required update NSP. It can build macOS, iOS/iPadOS, or both through `scripts/build_ipa_from_nsp.py` from the MGS1 branch. The input folder contains symlinks to only the selected NSPs, not arbitrary files from their source directory. The built game's own launcher controls **Original** versus **HD** resolution.

MGS4's game-specific `build_mgs4.sh` workflow remains unchanged from v1.2; its settings use the existing v1.2 preferences and do not overlap with MGS1's preferences.

## Build the builder application on macOS

Requirements: Apple Silicon Mac, macOS 14+, Xcode Command Line Tools (Xcode with the macOS SDK).

From the repository on branch `mactal-gear-builder-1.0` (existing branch name, release version 1.1):

```bash
bash tools/mactal-gear-builder/build.sh
open "tools/mactal-gear-builder/dist/MacTal Gear Builder.app"
```

The packaging script produces:

- `tools/mactal-gear-builder/dist/MacTal Gear Builder.app`
- `tools/mactal-gear-builder/dist/MacTal-Gear-Builder-v1.1-arm64.zip`

A GitHub Actions macOS workflow also builds an ARM64 ZIP artifact on pushes to this branch.

## Build a game

Select the game at launch. In the corresponding submenu choose its project folder. Existing checkouts must have the correct branch and no tracked changes; otherwise the builder stops rather than replacing your work.

For MGS1, the wizard checks out `mgs1-iOS-Mac-native` into `<project>/nxnative`, then asks for the game NSP and keys. Building creates `MGS1.app` and/or `MGS1.ipa` in the selected workspace. The build reuses `<project>/build`, and the game shader corrections come from the normal MGS1 build pipeline.

For MGS2, the wizard checks out `mgs2-iOS-Mac-native` into `<project>/nxnative-mgs2`. Select base and update v720896 NSPs and your keys, plus the required DLC NSP, then choose macOS, iOS/iPadOS, or Both. The original Konami menu and patched game are packed together. The underlying game source branch is not modified by the builder.

For MGS4, the v1.2 builder flow and output handling are intentionally kept as before.

**No game binaries, copyrighted assets, or production keys are bundled.**

## Verification status

This branch contains application source and an ARM64 packaging workflow. Actual macOS SwiftUI compilation, MGS1/MGS2/MGS4 end-to-end builds, iOS packaging, and UI operation must be verified on a Mac. Do not label the ZIP as tested until the macOS workflow succeeds.
