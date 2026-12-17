# AO Tuner

Separate ambient occlusion for every material in Blender. Built for jewelry, where the AO that looks right on gold and silver makes crystals, diamonds and glass look dirty.

Requires Blender 5.3+.

## Install
**Drag this link into any Blender 5.3+ window:**

[![Drag into Blender to install](https://img.shields.io/badge/Drag%20into%20Blender-Install%20AO%20Tuner%201.1.1-E87D0D?style=for-the-badge&logo=blender&logoColor=white)](https://github.com/hassanziah-byte/aotuner/releases/download/v1.1.1/aotuner-1.1.1.zip?repository=https%3A%2F%2Fgithub.com%2Fhassanziah-byte%2Faotuner%2Freleases%2Flatest%2Fdownload%2Findex.json&blender_version_min=5.3.0)

> **First install: drag & drop twice.** The first drop asks to add the AO Tuner repository (and to allow online access if it's off); accept it. Drag the link in again and click **Install**. After that, Blender shows updates for AO Tuner like any other extension.

Or download `aotuner-<version>.zip` from
[Releases](https://github.com/hassanziah-byte/aotuner/releases) and use
*Edit › Preferences › Get Extensions › Install from Disk*.

New to it? Every panel and slider has a ❔ button with a plain-language explanation.

## Scope

**Problem:** scene-level AO (Cycles Fast GI, or one shared AO setup) applies the same occlusion to every material. Metals need strong contact AO in links, prongs and settings. Gems and glass need very little, or the stones go grey and murky.

**What it does**
- Adds one `AO Tuner` node to each material, between its shader and the Material Output. Nothing inside your shader changes.
- **Categories:** materials are auto-sorted into **Metals**, **Gems & Glass** and **Other** (transmission = gem, metallic = metal). One slider per category sets all of its materials at once.
- **Per-material override:** unlink a material from its category to give it its own Strength, Distance, Contrast, Tint and Only Local.
- **Per-object multiplier:** objects that share a material can still get different AO (0 = none, 1 = normal, 2 = double).
- **Only Local** (Cycles): only the object itself casts the occlusion. Gems use it by default, so metal prongs don't darken the stones.
- **Master** strength and on/off, plus **Show AO Mask** to see exactly where AO lands while tuning.
- **Remove** puts every material back exactly as it was.

**Gem Boost** (own panel, own on/off)
- **Gem Look:** stone preset (Diamond, Cubic Zirconia, Crystal Glass, Sapphire/Ruby, Quartz, Glass), **Fire** (rainbow dispersion on every bounce; 1 = physical, higher = exaggerated), **Sparkle** (extra facet highlights), **AB Coating** (thin-film rainbow sheen), IOR, Abbe, Frost, Tint, and Blend with your own shader. Per-stone override, like the AO side.
- **Render Settings:** glossy/transmission bounces, Clamp Indirect, Filter Glossy, Caustics. Your own values are saved and come back when Gem Boost is off.
- **Metal Touching Stones:** finds beads, prongs and settings touching stones, including metal in the same object as the stones, and lowers AO on the metal parts only.

**Off means off:** turning AO Tuner off mutes every added node (renders pixel-identical to before) and restores scene AO and render settings. Turning Gem Boost off does the same for the gem side.

**Works on any model / setup** (covered by `tests/verify_robust.py`)
- **Any scale:** on first use, distances are fitted to the model's typical part size, so a real-scale ring, a model built 100x too big, or a scaled object all get the same look. **Fit to Model** re-measures any time.
- **Any structure:** finds materials through collection instances, Geometry Nodes (Set Material, instances), arrays and linked duplicates; detects glass/metal inside custom node groups; handles multiple Material Outputs.
- **Safe:** never overwrites a user's own node group with the same name; skips linked (library) materials and objects; files saved with an older version are upgraded on open, keeping every value.
- **Portable:** a tuned file renders identically on a machine without the add-on.
- **Cycles and EEVEE:** AO works in both; Fire, caustics and Only Local are Cycles-only.

**Not yet:** baking AO into textures for GLB/FBX exports (planned to go through AutoBake).

## Use
N-panel → **AO Tuner** → *Add to Selected* or *Add to Scene*. Then tune **Categories**. Single materials can also be tuned in Properties → Material → AO Tuner.

Settings are real-world sizes. Defaults assume jewelry at true scale: metals 0.8 strength / 1 mm distance, gems 0.15 / 0.3 mm with Only Local.

Works in Cycles and EEVEE. In EEVEE the AO is screen-space and Only Local has no effect. If Cycles Fast GI is on, the Render sub-panel offers to turn it off, because it would add a second, uniform AO on top.

## Develop
```
BLENDER_EXE=".../blender.exe" ./run_blender.sh tests/verify_aotuner.py   # isolated profile, prints RESULT OK
BLENDER_EXE=".../blender.exe" ./run_blender.sh tests/verify_gem.py
BLENDER_EXE=".../blender.exe" ./run_blender.sh tests/verify_robust.py
BLENDER_EXE=".../blender.exe" ./release.sh                                # dist/aotuner-<ver>.zip + index.json
```

License: GPL-3.0-or-later
