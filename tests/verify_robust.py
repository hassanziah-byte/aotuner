"""Robustness: AO Tuner + Gem Boost on awkward models and setups.
Scale x100, collection instances, Geometry Nodes Set Material, glass inside a node group,
user groups with our names, two Material Outputs, linked library materials, no-node materials,
save/reopen (with and without the add-on), old-version upgrade on load, EEVEE.
Run: BLENDER_EXE=... ./run_blender.sh tests/verify_robust.py"""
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

tmp = tempfile.mkdtemp()
def mat(name, **inp):
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    for k, v in inp.items(): p.inputs[k].default_value = v
    return m
def render(tag):
    sc = bpy.context.scene
    p = os.path.join(tmp, tag + ".png"); sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(p); px = list(img.pixels); bpy.data.images.remove(img)
    return [sum(px[i:i + 3]) / 3 for i in range(0, len(px), 4)]
def diff(a, b): return sum(abs(x - y) for x, y in zip(a, b)) / len(a)
def setup_render(sc, scale=1.0):
    bpy.ops.object.camera_add(location=(0, -0.045 * scale, 0.035 * scale), rotation=(0.92, 0, 0))
    sc.camera = bpy.context.active_object; sc.camera.data.clip_start = 0.001 * scale
    bpy.ops.object.light_add(type="AREA", location=(0, 0, 0.06 * scale))
    bpy.context.active_object.data.energy = 5 * scale * scale; bpy.context.active_object.data.size = 0.02 * scale
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (.3, .3, .3, 1)
    sc.render.engine = "CYCLES"; sc.cycles.samples = 8; sc.cycles.device = "CPU"
    sc.cycles.use_denoising = False; sc.cycles.seed = 2
    sc.render.resolution_x = sc.render.resolution_y = 40; sc.render.resolution_percentage = 100

# ======================================================== 1. scale: real vs x100
def ring_scene(scale):
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    gold = mat("Gold", **{"Metallic": 1.0, "Base Color": (1, .7, .3, 1)})
    bpy.ops.mesh.primitive_torus_add(major_radius=0.01 * scale, minor_radius=0.003 * scale)
    bpy.context.active_object.data.materials.append(gold)
    bpy.ops.mesh.primitive_plane_add(size=0.2 * scale, location=(0, 0, -0.003 * scale))
    bpy.context.active_object.data.materials.append(gold)
    setup_render(sc, scale)
    bpy.ops.aotuner.apply(scope="SCENE")
    sc.ao_tuner.debug = True
    return sc, render(f"scale{scale}")
sc1, real = ring_scene(1.0)
d_real = sc1.ao_tuner.metal.distance
sc100, big = ring_scene(100.0)
d_big = sc100.ao_tuner.metal.distance
check(abs(d_big / d_real - 100) < 1.0, f"auto-fit scales distance with the model ({d_real:.5f} -> {d_big:.4f})")
check(max(real) - min(real) > 0.03, f"AO mask actually shows occlusion ({min(real):.2f}..{max(real):.2f})")
check(diff(real, big) < 0.01, f"x100 model gets the same AO look as real scale ({diff(real, big):.4f})")

# ======================================================== 2-6. awkward material setups
bpy.ops.wm.read_homefile(use_empty=True)
sc = bpy.context.scene
# 2. material only inside an instanced collection (collection not in the scene)
inst_mat = mat("InstancedGold", Metallic=1.0)
col = bpy.data.collections.new("Hidden Parts")
me = bpy.data.meshes.new("cube");
import bmesh
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=0.004); bm.to_mesh(me); bm.free()
me.materials.append(inst_mat)
part = bpy.data.objects.new("Part", me); col.objects.link(part)
empty = bpy.data.objects.new("Instance", None); empty.instance_type = "COLLECTION"; empty.instance_collection = col
sc.collection.objects.link(empty)
# 3. Geometry Nodes Set Material (material not in any slot)
gn_mat = mat("GN Glass", **{"Transmission Weight": 1.0})
bpy.ops.mesh.primitive_ico_sphere_add(radius=0.003, location=(0.01, 0, 0)); gno = bpy.context.active_object
ng = bpy.data.node_groups.new("SetMat", "GeometryNodeTree")
ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
gi_, go_ = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
sm = ng.nodes.new("GeometryNodeSetMaterial"); sm.inputs["Material"].default_value = gn_mat
ng.links.new(gi_.outputs[0], sm.inputs[0]); ng.links.new(sm.outputs[0], go_.inputs[0])
gno.modifiers.new("GN", "NODES").node_group = ng
# 4. glass wrapped in a custom node group
wrapped = bpy.data.materials.new("Wrapped Crystal"); wrapped.use_nodes = True
wnt = wrapped.node_tree; wnt.nodes.remove(wnt.nodes["Principled BSDF"])
ug = bpy.data.node_groups.new("My Gem Shader", "ShaderNodeTree")
ug.interface.new_socket("BSDF", in_out="OUTPUT", socket_type="NodeSocketShader")
glass = ug.nodes.new("ShaderNodeBsdfGlass"); ugo = ug.nodes.new("NodeGroupOutput"); ug.links.new(glass.outputs[0], ugo.inputs[0])
gnode = wnt.nodes.new("ShaderNodeGroup"); gnode.node_tree = ug
wnt.links.new(gnode.outputs[0], wnt.nodes["Material Output"].inputs["Surface"])
bpy.ops.mesh.primitive_cube_add(size=0.004, location=(-0.01, 0, 0)); bpy.context.active_object.data.materials.append(wrapped)
# 5. user's own groups that happen to use our names
for nm in ("AO Tuner", "Gem Boost"):
    g = bpy.data.node_groups.new(nm, "ShaderNodeTree"); g.nodes.new("ShaderNodeRGB").name = "USER NODE"
# 6. two Material Outputs (Cycles + EEVEE targets)
two = mat("Two Outputs", Metallic=1.0)
o2 = two.node_tree.nodes.new("ShaderNodeOutputMaterial"); o2.target = "EEVEE"
two.node_tree.nodes["Material Output"].target = "CYCLES"
em = two.node_tree.nodes.new("ShaderNodeEmission"); two.node_tree.links.new(em.outputs[0], o2.inputs["Surface"])
bpy.ops.mesh.primitive_cube_add(size=0.004, location=(0, 0.01, 0)); bpy.context.active_object.data.materials.append(two)
# 7. no-node material and empty slot
nonode = bpy.data.materials.new("No Nodes"); nonode.use_nodes = False
bpy.ops.mesh.primitive_cube_add(size=0.004, location=(0, -0.01, 0)); o7 = bpy.context.active_object
o7.data.materials.append(nonode); o7.data.materials.append(None)
# 8. linked library material
libpath = os.path.join(tmp, "lib.blend")
libm = mat("LibGold", Metallic=1.0); libm.use_fake_user = True
bpy.data.libraries.write(libpath, {libm}); bpy.data.materials.remove(libm)
with bpy.data.libraries.load(libpath, link=True) as (src, dst):
    dst.materials = ["LibGold"]
linked = dst.materials[0]
bpy.ops.mesh.primitive_cube_add(size=0.004, location=(0.02, 0.02, 0)); bpy.context.active_object.data.materials.append(linked)

check(core.classify(wrapped) == "GEM", "glass inside a node group detected as gem")
names = {m.name for m in core.find_materials(bpy.context, False)}
check("InstancedGold" in names, "finds materials inside collection instances")
check("GN Glass" in names, "finds Geometry Nodes Set Material materials")
setup_render(sc)
try:
    bpy.ops.aotuner.apply(scope="SCENE")
    ok = True
except Exception as e:
    ok = False; print(e)
check(ok, "Add to Scene runs without errors on awkward setup")
check(core.is_tuned(inst_mat) and core.is_tuned(gn_mat) and core.is_tuned(wrapped), "instanced / GN / wrapped materials tuned")
check(len(core.tuned_nodes(two)) == 2, "both Material Outputs get AO")
check(not core.is_tuned(linked), "linked library material skipped (read-only)")
for nm in ("AO Tuner", "Gem Boost"):
    check("USER NODE" in bpy.data.node_groups[nm].nodes, f"user's own '{nm}' group untouched")
check(core.first_node(inst_mat).node_tree.name != "AO Tuner", "ours got another name")
bpy.ops.aotuner.gem_apply(scope="SCENE")
check(gem.is_boosted(gn_mat) and gem.is_boosted(wrapped) and not gem.is_boosted(inst_mat), "Gem Boost on GN + wrapped glass")
check(core.classify(wrapped) == "GEM" and core.classify(inst_mat) == "METAL", "our groups don't confuse detection")
lo = [o for o in sc.objects if o.material_slots and o.material_slots[0].material == linked][0]
bpy.ops.aotuner.gem_near()
check(True, "metal-touching-stones runs with linked materials present")

# ======================================================== 9. save / reopen / without add-on / upgrade
on = render("robust_on")
path = os.path.join(tmp, "robust.blend")
bpy.ops.wm.save_as_mainfile(filepath=path)
bpy.ops.wm.open_mainfile(filepath=path)
sc = bpy.context.scene
check(core.is_tuned(bpy.data.materials["InstancedGold"]) and gem.is_boosted(bpy.data.materials["GN Glass"]),
      "tuning survives save and reopen")
again = render("robust_reopen")
check(diff(on, again) < 0.0005, f"reopened file renders the same ({diff(on, again):.5f})")
at.unregister()
bpy.ops.wm.open_mainfile(filepath=path)
noaddon = render("robust_noaddon")
check(diff(on, noaddon) < 0.0005, f"renders the same with the add-on uninstalled ({diff(on, noaddon):.5f})")
at.register()
# simulate a file from an older version: mark groups as version 1, save, reopen
gold_node = core.first_node(bpy.data.materials["InstancedGold"])
gold_node.inputs["Strength"].default_value = 0.42
for g in bpy.data.node_groups:
    if g.get(core.KIND) in ("ao", "ao_local"):
        g[core.TAG] = 1
bpy.context.scene.ao_tuner.debug = True
bpy.ops.wm.save_as_mainfile(filepath=path)
bpy.ops.wm.open_mainfile(filepath=path)
check(not bpy.context.scene.ao_tuner.debug and bpy.context.scene.get(core.DEBUG_PROP) == 0.0,
      "AO mask view is switched off when a file opens")
m = bpy.data.materials["InstancedGold"]; n = core.first_node(m)
check(n.node_tree.get(core.TAG) == core.GROUP_VERSION, "old groups upgraded on file open")
check(abs(n.inputs["Strength"].default_value - 0.42) < 1e-6 and n.inputs[0].is_linked and n.outputs[0].is_linked,
      "upgrade keeps values and wiring")

# ======================================================== 10. EEVEE
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
try:
    render("robust_eevee"); ok = True
except Exception as e:
    ok = False; print("EEVEE render error:", e)
check(ok, "EEVEE renders with AO Tuner + Gem Boost")
sc.ao_tuner.enabled = False
check(all(nd.mute for mm in bpy.data.materials for nd in core.tuned_nodes(mm) + gem.gem_nodes(mm)),
      "off still mutes everything in EEVEE")

at.unregister()
print("RESULT", "OK" if not fails else f"{len(fails)} FAIL")
