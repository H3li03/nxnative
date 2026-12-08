# METAL GEAR SOLID 2: Sons of Liberty - Master Collection Version

## Programs and status

This profile is the collection menu, program 0. Version 2.1.0 (v720896)
uses main build `b1dd4840edfdceac71d6676aa5f8a238` and launches
[program 1](../0100A4301AA0C001/README.md), which contains MGS2 itself.
The supplied Mac log and user report cover the menu-to-game transition.
This change has no new device playtest.

Keep the existing `programs` mapping, common save identity and DLC handling.
Fixed-address gameplay patches belong to program 1's main build and must never
be installed in the collection menu or in another game.

## Launcher graphics settings

The combined launcher reads the capabilities of the gameplay program that is
actually packed. It offers the same MGS2 graphics settings as a standalone
program-1 build; they remain in the environment when the menu launches MGS2.
An absent gameplay program or a build without its graphics stubs does not expose
the experimental resolution selector.

See [the gameplay note](../0100A4301AA0C001/README.md) for the patch sites,
limits and validation, and [player settings](../../../docs/settings.md#metal-gear-solid-2)
for the choices.

## Build

Use the existing NSP build flow with the base game, its update and your own keys.
On an Apple-silicon Mac with this repository's supported Xcode toolchain:

```bash
python3 scripts/build_ipa_from_nsp.py "/path/to/MGS2" -k "/path/to/prod.keys" --platform mac-app
```

Use `--platform ios` for an unsigned iPhone/iPad IPA. Program 0 is the default
and packs the declared gameplay program too. For a standalone gameplay app,
add `--program 1`. Rebuild the app after updating this branch: the new executable
stubs and launcher capability metadata are generated while packing. An old app
does not gain them from a new environment file alone.
