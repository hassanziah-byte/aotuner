"""Headless check: ring (metal) + stone (glass) -> categories, node insertion, follow/override,
per-object & master multipliers actually reach the render, Remove restores the materials.
Run: BLENDER_EXE=... ./run_blender.sh tests/verify_aotuner.py"""
import os, sys, tempfile, importlib.util, bpy
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "extension")
spec = importlib.util.spec_from_file_location("aotuner", os.path.join(root, "__init__.py"),
                                              submodule_search_locations=[root])
at = importlib.util.module_from_spec(spec); sys.modules["aotuner"] = at; spec.loader.exec_module(at)
at.register()
from aotuner import core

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
gold = mat("Gold", **{"Metallic": 1.0, "Base Color": (1, .7, .3, 1), "Roughness": .3})
glass = mat("Crystal", **{"Transmission Weight": 1.0, "Roughness": 0.0})
floor = mat("Floor", **{"Base Color": (.8, .8, .8, 1)})
bpy.ops.mesh.primitive_torus_add(major_radius=0.01, minor_radius=0.002); ring = bpy.context.active_object
ring.data.materials.append(gold)
bpy.ops.mesh.primitive_ico_sphere_add(radius=0.004, subdivisions=3, location=(0.01, 0, 0.003)); stone = bpy.context.active_object
stone.data.materials.append(glass)
bpy.ops.mesh.primitive_plane_add(size=0.1, location=(0, 0, -0.002)); fl = bpy.context.active_object
fl.data.materials.append(floor)
bpy.ops.object.camera_add(location=(0, -0.045, 0.035), rotation=(0.92, 0, 0)); sc.camera = bpy.context.active_object; sc.camera.data.clip_start = 0.001
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (.5, .5, .5, 1)
bpy.ops.object.light_add(type="AREA", location=(0, 0, 0.06)); bpy.context.active_object.data.energy = 5
sc.render.engine = "CYCLES"; sc.cycles.samples = 16; sc.cycles.device = "CPU"
sc.render.resolution_x = sc.render.resolution_y = 64; sc.render.resolution_percentage = 100
sc.cycles.use_denoising = False; sc.cycles.seed = 1

check(core.classify(gold) == "METAL" and core.classify(glass) == "GEM" and core.classify(floor) == "OTHER",
      "classification metal / gem / other")

orig_src = {m.name: m.node_tree.nodes["Material Output"].inputs["Surface"].links[0].from_socket.identifier
            for m in (gold, glass, floor)}
n_nodes = {m.name: len(m.node_tree.nodes) for m in (gold, glass, floor)}

# ---- render checks (debug mask makes AO directly measurable)
tmp = os.environ.get("AOT_OUT") or tempfile.mkdtemp()
def render(tag):
    p = os.path.join(tmp, tag + ".png"); sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(p); px = list(img.pixels); bpy.data.images.remove(img)
    return [sum(px[i:i + 3]) / 3 for i in range(0, len(px), 4)]
def diff(a, b): return sum(abs(x - y) for x, y in zip(a, b)) / len(a)

sc.cycles.use_fast_gi = True          # scene AO on before AO Tuner arrives
orig = render("orig")

for o in bpy.context.view_layer.objects: o.select_set(False)
op_ = at.AOTUNER_OT_apply
class F_: scope, material = "SELECTED", ""
check("No objects selected" in op_.why_nothing(F_(), bpy.context, []), "no-selection warning explains itself")
bpy.ops.aotuner.apply(scope="MATERIAL", material="Floor")
check(core.is_tuned(floor) and not core.is_tuned(gold), "single material via Active Material path")

bpy.ops.aotuner.remove(scope="MATERIAL", material="Floor")
check(not core.is_tuned(floor), "single material removed")
for o in bpy.context.view_layer.objects: o.select_set(o in (ring, stone))
bpy.ops.aotuner.apply(scope="SELECTED")
check(not sc.cycles.use_fast_gi and core.saved_scene_ao(sc) is True, "Add turns scene AO off and remembers it")
check(core.is_tuned(gold) and core.is_tuned(glass) and not core.is_tuned(floor), "added to selected only")
s = sc.ao_tuner
ng, nc = core.first_node(gold), core.first_node(glass)
check(abs(ng.inputs["Strength"].default_value - s.metal.strength) < 1e-6, "gold took metal strength")
check(abs(nc.inputs["Strength"].default_value - s.gem.strength) < 1e-6, "crystal took gem strength")
check(core.node_is_local(nc) and not core.node_is_local(ng), "gem defaults to Only Local, metal not")

s.metal.strength = 1.3
check(abs(ng.inputs["Strength"].default_value - 1.3) < 1e-6, "category slider pushes to followers")
check(abs(nc.inputs["Strength"].default_value - s.gem.strength) < 1e-6, "other category untouched")
glass.ao_tuner.follow = False
s.gem.strength = 0.9
check(abs(nc.inputs["Strength"].default_value - 0.15) < 1e-6, "override material ignores category")
glass.ao_tuner.only_local = False
check(not core.node_is_local(nc), "per-material Only Local swaps group")
bpy.ops.aotuner.reset(material=glass.name)
check(abs(nc.inputs["Strength"].default_value - 0.9) < 1e-6 and core.node_is_local(nc), "reset to category")

s.metal.strength = 1.0; s.metal.distance = 0.003
s.debug = True
mask = render("mask")
s.debug = False
base = render("on")
check(diff(mask, base) > 0.003, f"debug mask differs from the beauty render ({diff(mask, base):.4f})")
s.enabled = False
check(all(n.mute for m in (gold, glass) for n in core.tuned_nodes(m)), "off mutes every AO node")
check(sc.cycles.use_fast_gi and core.saved_scene_ao(sc) is None, "off restores scene AO")
off = render("off")
check(diff(base, off) > 0.002, f"disabling changes the render ({diff(base, off):.4f})")
check(diff(orig, off) < 0.0005, f"off render == original render ({diff(orig, off):.5f})")
s.enabled = True
check(not any(n.mute for m in (gold, glass) for n in core.tuned_nodes(m)), "on unmutes")
check(not sc.cycles.use_fast_gi and core.saved_scene_ao(sc) is True, "on takes scene AO over again")
ring.ao_tuner_mult = 0.0
check(abs(ring.get(core.OBJ_PROP) + 1.0) < 1e-6, "object multiplier stored as offset")
ring0 = render("ring0")
check(diff(base, ring0) > 0.001, f"object multiplier reaches the render ({diff(base, ring0):.4f})")
ring.ao_tuner_mult = 1.0

# ---- remove restores
bpy.ops.aotuner.remove(scope="SCENE")
for m in (gold, glass, floor):
    out = m.node_tree.nodes["Material Output"].inputs["Surface"].links[0].from_socket
    check(not core.is_tuned(m) and out.identifier == orig_src[m.name] and out.node.bl_idname == "ShaderNodeBsdfPrincipled"
          and len(m.node_tree.nodes) == n_nodes[m.name], f"{m.name} restored")
check(sc.cycles.use_fast_gi and core.saved_scene_ao(sc) is None, "Remove All restores scene AO")
restored = render("restored")
check(diff(orig, restored) < 0.0005, f"render after Remove == original render ({diff(orig, restored):.5f})")

# scene AO that was already off stays off
sc.cycles.use_fast_gi = False
bpy.ops.aotuner.apply(scope="SELECTED")
check(core.saved_scene_ao(sc) is False, "already-off scene AO remembered as off")
s.enabled = False; s.enabled = True
bpy.ops.aotuner.remove(scope="SCENE")
check(not sc.cycles.use_fast_gi and core.saved_scene_ao(sc) is None, "already-off scene AO stays off")

at.unregister()
print("RESULT", "OK" if not fails else f"{len(fails)} FAIL")
