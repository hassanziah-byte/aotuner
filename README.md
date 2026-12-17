# AO Tuner

Separate ambient occlusion for every material in Blender. Built for jewelry, where the AO that looks right on gold and silver makes crystals, diamonds and glass look dirty.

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

**Not in v0.1:** baking AO into textures for GLB/FBX exports (planned to go through AutoBake), and presets.

## Use
N-panel → **AO Tuner** → *Add to Selected* or *Add to Scene*. Then tune **Categories**. Single materials can also be tuned in Properties → Material → AO Tuner.

Settings are real-world sizes. Defaults assume jewelry at true scale: metals 0.8 strength / 1 mm distance, gems 0.15 / 0.3 mm with Only Local.

Works in Cycles and EEVEE. In EEVEE the AO is screen-space and Only Local has no effect. If Cycles Fast GI is on, the Render sub-panel offers to turn it off, because it would add a second, uniform AO on top.

## Develop
```
BLENDER_EXE=".../blender.exe" ./run_blender.sh tests/verify_aotuner.py   # isolated profile, prints RESULT OK
BLENDER_EXE=".../blender.exe" ./release.sh                                # dist/aotuner-<ver>.zip + index.json
```

License: GPL-3.0-or-later
