"""Headless check for Gem Boost: insertion order with AO Tuner, look controls, presets,
per-stone override, render settings saved/restored, off = pixel-identical, metal-touching-stones.
Run: BLENDER_EXE=... ./run_blender.sh tests/verify_gem.py"""
import os, sys, tempfile, importlib.util, bpy
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "extension")
spec = importlib.util.spec_from_file_location("aotuner", os.path.join(root, "__init__.py"),
                                              submodule_search_locations=[root])
at = importlib.util.module_from_spec(spec); sys.modules["aotuner"] = at; spec.loader.exec_module(at)
at.register()
from aotuner import core, gem

fails = []
def check(c, msg):
    print(("PASS " if c else "FAIL ") + msg)
    if not c: fails.append(msg)

bpy.ops.wm.read_homefile(use_empty=True)
sc = bpy.context.scene
def mat(name, **inp):
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    for k, v in inp.items(): p.inputs[k].default_value = v
    return m
gold = mat("Gold", **{"Metallic": 1.0, "Base Color": (1, .7, .3, 1), "Roughness": .2})
crystal = mat("Crystal", **{"Transmission Weight": 1.0, "Roughness": 0.0, "IOR": 1.45})
floor = mat("Floor", **{"Base Color": (.8, .8, .8, 1)})

def add(prim, m, **kw):
    getattr(bpy.ops.mesh, prim)(**kw); o = bpy.context.active_object; o.data.materials.append(m); return o
stone = add("primitive_ico_sphere_add", crystal, radius=0.004, subdivisions=2, location=(0, 0, 0.004))
bead = add("primitive_uv_sphere_add", gold, radius=0.002, location=(0.0059, 0, 0.004))     # touches the stone
far = add("primitive_uv_sphere_add", gold, radius=0.002, location=(-0.03, 0, 0.004))
mixed = add("primitive_cube_add", crystal, size=0.003, location=(0.02, 0.02, 0.0015))   # stone + metal in one object
mixed.data.materials.append(gold)
for p_ in mixed.data.polygons: p_.material_index = 1 if p_.index < 3 else 0
fl = add("primitive_plane_add", floor, size=0.2)
bpy.ops.object.camera_add(location=(0, -0.04, 0.03), rotation=(0.93, 0, 0))
sc.camera = bpy.context.active_object; sc.camera.data.clip_start = 0.001
bpy.ops.object.light_add(type="AREA", location=(0.01, -0.01, 0.05)); bpy.context.active_object.data.energy = 4
bpy.context.active_object.data.size = 0.005
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (.3, .3, .3, 1)
sc.render.engine = "CYCLES"; cy = sc.cycles
cy.samples = 16; cy.device = "CPU"; cy.use_denoising = False; cy.seed = 3
sc.render.resolution_x = sc.render.resolution_y = 48; sc.render.resolution_percentage = 100
# "user" render settings like the real crystal file
cy.max_bounces, cy.glossy_bounces, cy.transmission_bounces = 12, 4, 12
cy.sample_clamp_indirect, cy.blur_glossy = 10.0, 1.0
cy.caustics_reflective = cy.caustics_refractive = False
cy.use_fast_gi = True
USER = {k: getattr(cy, k) for k in gem.RENDER_KEYS}

tmp = tempfile.mkdtemp()
def render(tag):
    p = os.path.join(tmp, tag + ".png"); sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(p); px = list(img.pixels); bpy.data.images.remove(img)
    return [sum(px[i:i + 3]) / 3 for i in range(0, len(px), 4)]
def diff(a, b): return sum(abs(x - y) for x, y in zip(a, b)) / len(a)
def user_render_settings(): return all(getattr(cy, k) == v for k, v in USER.items())
def out_src(m): return m.node_tree.nodes["Material Output"].inputs["Surface"].links[0].from_node
n_nodes = {m.name: len(m.node_tree.nodes) for m in (gold, crystal, floor)}

orig = render("orig")
s = sc.ao_tuner; b = s.boost

# clear warnings when nothing can be boosted
op = at.AOTUNER_OT_gem_apply
class Fake: pass
f = Fake(); f.scope, f.material = "SELECTED", ""
for o in sc.objects: o.select_set(o == far)
msg = op.why_nothing(f, bpy.context)
check("Gold = Metals" in msg and "category" in msg, f"no-gem warning names the materials ({msg})")
for o in sc.objects: o.select_set(False)
check("No objects selected" in op.why_nothing(f, bpy.context), "nothing-selected warning")

# AO first, then Gem Boost -> Gem Boost must sit before AO
for o in sc.objects: o.select_set(o.type == "MESH")
bpy.ops.aotuner.apply(scope="SELECTED")
bpy.ops.aotuner.gem_apply(scope="SCENE")
check(gem.is_boosted(crystal) and not gem.is_boosted(gold) and not gem.is_boosted(floor), "only gem material boosted")
f.scope = "SCENE"
check("Already boosted: Crystal" in op.why_nothing(f, bpy.context), "already-boosted warning")
ao_node = out_src(crystal)
check(ao_node.get(core.TAG) and ao_node.inputs[0].links[0].from_node.get(gem.TAG), "order: shader > Gem Boost > AO > Output")
gn = gem.first_node(crystal)
check(abs(gn.inputs["IOR"].default_value - 2.42) < 1e-4 and abs(gn.inputs["Fire"].default_value - 1.5) < 1e-6,
      "defaults: diamond IOR, fire 1.5")
check(cy.glossy_bounces == 16 and cy.transmission_bounces == 16 and cy.max_bounces == 16
      and cy.sample_clamp_indirect == 0 and abs(cy.blur_glossy - 0.1) < 1e-6 and cy.caustics_refractive,
      "gem render settings applied")
check(sc.get(gem.RENDER_SAVE)["glossy_bounces"] == 4, "user render values saved")

# look controls
b.preset = "CRYSTAL"
check(abs(gn.inputs["IOR"].default_value - 1.56) < 1e-4 and abs(gn.inputs["Abbe"].default_value - 32) < 1e-4, "preset sets IOR/Abbe")
b.ior = 1.6
check(b.preset == "CUSTOM" and abs(gn.inputs["IOR"].default_value - 1.6) < 1e-4, "hand IOR -> Custom preset")
b.fire = 2.5; b.sparkle = 0.3; b.iridescence = 400; b.tint = (0.8, 0.9, 1.0)
check(abs(gn.inputs["Fire"].default_value - 2.5) < 1e-6 and abs(gn.inputs["Iridescence"].default_value - 400) < 1e-3
      and abs(gn.inputs["Tint"].default_value[0] - 0.8) < 1e-6, "look sliders push to stones")
crystal.ao_tuner.gem_follow = False
b.fire = 0.5
check(abs(gn.inputs["Fire"].default_value - 2.5) < 1e-6, "overridden stone keeps its own values")
bpy.ops.aotuner.gem_reset(material=crystal.name)
check(abs(gn.inputs["Fire"].default_value - 0.5) < 1e-6, "reset to gem look")
b.fire = 2.0; b.iridescence = 0

b.glossy_bounces = 24
check(cy.glossy_bounces == 24 and cy.max_bounces == 24, "render controls write live")

boosted = render("boosted")
check(diff(orig, boosted) > 0.002, f"Gem Boost changes the render ({diff(orig, boosted):.4f})")

# Gem Boost off -> gem node muted, render settings back, AO stays
b.enabled = False
check(gn.mute and not ao_node.mute, "Gem Boost off mutes only the gem node")
check(user_render_settings() and gem.RENDER_SAVE not in sc, "Gem Boost off restores render settings")
b.enabled = True
check(not gn.mute and cy.glossy_bounces == 24, "Gem Boost on re-applies")

# master off -> everything as before, pixel-identical
s.enabled = False
check(gn.mute and ao_node.mute, "AO Tuner off mutes AO and Gem Boost")
check(user_render_settings() and cy.use_fast_gi, "AO Tuner off restores render settings + scene AO")
off = render("off")
check(diff(orig, off) < 0.0005, f"AO Tuner off render == original ({diff(orig, off):.5f})")
s.enabled = True

# metal touching stones (only the METAL faces get less AO, also inside stone+metal objects)
check(core.first_node(gold).inputs["Metal"].default_value == 1.0 and core.first_node(crystal).inputs["Metal"].default_value == 0.0,
      "AO groups know which materials are metal")
s.metal.strength = 1.0; s.metal.distance = 0.003
s.debug = True                      # AO mask makes the change measurable on a tiny bead
before = render("near_before")
b.near_margin = 0.0005; b.near_ao = 0.0
bpy.ops.aotuner.gem_near()
check(abs(bead.get(core.NEAR_PROP, 9) + 1.0) < 1e-6 and bead.get(gem.NEAR_TAG), "bead touching the stone flagged")
check(mixed.get(gem.NEAR_TAG) is not None, "stone+metal object flagged")
check(not far.get(gem.NEAR_TAG) and not stone.get(gem.NEAR_TAG), "far gold and pure stone untouched")
after = render("near_after")
gem.set_near(bead, None); gem.set_near(mixed, None); bead.ao_tuner_mult = 0.0; mixed.ao_tuner_mult = 0.0
viaobj = render("near_viaobj")        # whole-object AO x0 must equal metal-faces x0 here (bead is all metal)
bead.ao_tuner_mult = 1.0; mixed.ao_tuner_mult = 1.0; gem.set_near(bead, 0.0); gem.set_near(mixed, 0.0)
s.debug = False
check(diff(before, after) > 0.0001, f"metal-touching-stones changes the AO mask ({diff(before, after):.5f})")
check(diff(after, viaobj) < 1e-6, f"metal-face AO matches object AO x0 on all-metal bead ({diff(after, viaobj):.6f})")
b.near_ao = 0.5
check(abs(bead.get(core.NEAR_PROP) + 0.5) < 1e-6, "slider updates flagged objects live")
bpy.ops.aotuner.gem_near_clear()
check(core.NEAR_PROP not in bead and not bead.get(gem.NEAR_TAG) and core.NEAR_PROP not in mixed, "clear resets")

# group upgrade keeps per-material values
core.first_node(gold).inputs["Strength"].default_value = 0.37
bpy.data.node_groups[core.GROUP][core.TAG] = 1
core.group(False)
check(abs(core.first_node(gold).inputs["Strength"].default_value - 0.37) < 1e-6, "group upgrade keeps material values")
check(out_src(gold).get(core.TAG) and core.first_node(gold).inputs[0].is_linked, "group upgrade keeps wiring")

# Gem Boost first on a fresh material, AO added after -> AO goes after Gem Boost
bpy.ops.aotuner.remove(scope="SCENE")
check(gem.is_boosted(crystal) and out_src(crystal).get(gem.TAG), "AO removal leaves Gem Boost wired to output")
bpy.ops.aotuner.apply(scope="SCENE")
check(out_src(crystal).get(core.TAG) and out_src(crystal).inputs[0].links[0].from_node.get(gem.TAG),
      "AO added after Gem Boost keeps order")

# remove everything
bpy.ops.aotuner.gem_remove(scope="SCENE")
bpy.ops.aotuner.remove(scope="SCENE")
for m in (gold, crystal, floor):
    check(out_src(m).bl_idname == "ShaderNodeBsdfPrincipled" and len(m.node_tree.nodes) == n_nodes[m.name],
          f"{m.name} graph restored")
check(user_render_settings() and cy.use_fast_gi and gem.RENDER_SAVE not in sc and core.SCENE_SAVE not in sc,
      "all scene settings restored")
restored = render("restored")
check(diff(orig, restored) < 0.0005, f"render after removing all == original ({diff(orig, restored):.5f})")

at.unregister()
print("RESULT", "OK" if not fails else f"{len(fails)} FAIL")
