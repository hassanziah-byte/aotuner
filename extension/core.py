"""AO Tuner core: one shared node group per AO mode, inserted between a material's
shader and its Material Output. Everything the add-on adds is tagged so Remove puts
the material back exactly as it was. Nothing inside the user's shader is touched."""
import bpy
from mathutils import Vector

TAG = "aotuner"                      # ID-prop tag on every node we add
GROUP = "AO Tuner"                   # regular AO (sees all objects)
GROUP_LOCAL = "AO Tuner · Local"     # Only Local: object only occludes itself
GROUP_VERSION = 2

# Custom properties the shader reads through Attribute nodes. Each one stores
# (value - 1) so a missing property (Attribute node returns 0) means "x1".
OBJ_PROP = "aotuner_obj"         # on objects: per-object multiplier - 1
MASTER_PROP = "aotuner_master"   # on scene: global multiplier - 1 (0 when disabled -> -1)
DEBUG_PROP = "aotuner_debug"     # on scene: 1 = show AO mask instead of the material
NEAR_PROP = "aotuner_near"       # on objects: metal-next-to-stones multiplier - 1 (metal faces only)

INPUTS = ("Strength", "Distance", "Contrast", "Tint")
KIND = "aotuner_kind"            # on our node groups: "ao" / "ao_local" / "gem". Found by tag, never by
                                 # name, so a user's own group called "AO Tuner" is never overwritten.


def find_group(kind, legacy_name):
    for g in bpy.data.node_groups:
        if g.get(KIND) == kind and g.library is None:
            return g
    g = bpy.data.node_groups.get(legacy_name)          # groups made before kinds existed
    if g is not None and g.library is None and KIND not in g and (g.get(TAG) is not None or g.get("aotuner_gem") is not None):
        g[KIND] = kind
        return g
    return None


def rebuild_keep(g, build):
    """Rebuild group g with build(g) while keeping every material's values and wiring
    (recreating sockets would otherwise drop both)."""
    keep = []
    if g is not None:
        for m in bpy.data.materials:
            if m.node_tree and m.library is None:
                for n in m.node_tree.nodes:
                    if n.bl_idname == "ShaderNodeGroup" and n.node_tree == g:
                        vals = {i.name: tuple(i.default_value) if i.type == "RGBA" else i.default_value
                                for i in n.inputs if hasattr(i, "default_value")}
                        ins = {i.name: i.links[0].from_socket for i in n.inputs if i.is_linked}
                        outs = [l.to_socket for o in n.outputs for l in o.links]
                        keep.append((m.node_tree, n, vals, ins, outs))
    g = build(g)
    for nt, n, vals, ins, outs in keep:
        for k, v in vals.items():
            if k in n.inputs:
                n.inputs[k].default_value = v
        for k, src in ins.items():
            if k in n.inputs and not n.inputs[k].is_linked:
                nt.links.new(src, n.inputs[k])
        for dst in outs:
            if not dst.is_linked:
                nt.links.new(n.outputs[0], dst)
    return g


# --------------------------------------------------------------------- node group
def _build(g, name, local, samples):
    if g is None:
        g = bpy.data.node_groups.new(name, "ShaderNodeTree")   # auto-renamed if the name is taken
    g[KIND] = "ao_local" if local else "ao"
    g.interface.clear()
    g.nodes.clear()
    it = g.interface
    it.new_socket("Shader", in_out="INPUT", socket_type="NodeSocketShader")
    s = it.new_socket("Strength", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value = 0.5, 0.0, 2.0
    s.description = "How dark occluded areas get. 0 = no AO on this material"
    s = it.new_socket("Distance", in_out="INPUT", socket_type="NodeSocketFloat")
    s.subtype = "DISTANCE"
    s.default_value, s.min_value, s.max_value = 0.001, 0.0, 10.0
    s.description = "How far away geometry still occludes (real-world size)"
    s = it.new_socket("Contrast", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value = 1.0, 0.1, 4.0
    s.description = "Above 1 keeps AO tight in the deepest crevices, below 1 spreads it"
    s = it.new_socket("Tint", in_out="INPUT", socket_type="NodeSocketColor")
    s.default_value = (0.0, 0.0, 0.0, 1.0)
    s.description = "Colour of the occlusion. Black = plain darkening"
    s = it.new_socket("Metal", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value = 0.0, 0.0, 1.0
    s.hide_value = True
    s.description = "Set by AO Tuner: 1 on metal materials, so 'metal touching stones' only affects metal"
    it.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")

    N, L = g.nodes, g.links

    def node(t, x, y, **kw):
        n = N.new(t); n.location = (x, y)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def math(op, x, y, a=None, b=None, clamp=False):
        n = node("ShaderNodeMath", x, y, operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if isinstance(v, bpy.types.NodeSocket):
                L.new(v, n.inputs[i])
            elif v is not None:
                n.inputs[i].default_value = v
        return n.outputs[0]

    def attr(kind, name, x, y):
        return node("ShaderNodeAttribute", x, y, attribute_type=kind, attribute_name=name).outputs["Fac"]

    gi = node("NodeGroupInput", -900, 0)
    go = node("NodeGroupOutput", 700, 0)
    ao = node("ShaderNodeAmbientOcclusion", -650, 150, only_local=local, samples=samples)
    L.new(gi.outputs["Distance"], ao.inputs["Distance"])

    occ = math("SUBTRACT", -450, 150, 1.0, ao.outputs["AO"])               # 1 = fully occluded
    occ = math("POWER", -280, 150, occ, gi.outputs["Contrast"])
    occ = math("MULTIPLY", -110, 150, occ, gi.outputs["Strength"])
    objm = math("ADD", -280, -100, attr("OBJECT", OBJ_PROP, -480, -100), 1.0)
    occ = math("MULTIPLY", 60, 150, occ, objm)
    near = math("MULTIPLY", -280, -420, attr("OBJECT", NEAR_PROP, -480, -420), gi.outputs["Metal"])
    occ = math("MULTIPLY", 140, 0, occ, math("ADD", -110, -420, near, 1.0))
    mast = math("ADD", -280, -260, attr("VIEW_LAYER", MASTER_PROP, -480, -260), 1.0)
    fac = math("MULTIPLY", 230, 150, occ, mast, clamp=True)

    dif = node("ShaderNodeBsdfDiffuse", 230, -60)
    L.new(gi.outputs["Tint"], dif.inputs["Color"])
    mix = node("ShaderNodeMixShader", 400, 100)
    L.new(fac, mix.inputs[0]); L.new(gi.outputs[0], mix.inputs[1]); L.new(dif.outputs[0], mix.inputs[2])

    # debug: show the AO mask (white = open, black = occluded) as emission
    em = node("ShaderNodeEmission", 400, -150)
    L.new(math("SUBTRACT", 230, -200, 1.0, fac), em.inputs["Color"])
    dbg = node("ShaderNodeMixShader", 560, 0)
    L.new(attr("VIEW_LAYER", DEBUG_PROP, 230, -340), dbg.inputs[0])
    L.new(mix.outputs[0], dbg.inputs[1]); L.new(em.outputs[0], dbg.inputs[2])
    L.new(dbg.outputs[0], go.inputs[0])

    g[TAG] = GROUP_VERSION
    return g


def group(local, samples=16):
    kind, name = ("ao_local", GROUP_LOCAL) if local else ("ao", GROUP)
    g = find_group(kind, name)
    if g is None or g.get(TAG) != GROUP_VERSION:
        g = rebuild_keep(g, lambda g: _build(g, name, local, samples))
    return g


def upgrade_groups():
    for kind, name, local in (("ao", GROUP, False), ("ao_local", GROUP_LOCAL, True)):
        if find_group(kind, name) is not None:
            group(local)


def set_metal_flag(mat, is_metal):
    for n in tuned_nodes(mat):
        if "Metal" in n.inputs:
            n.inputs["Metal"].default_value = 1.0 if is_metal else 0.0


def set_samples(samples):
    for kind, name in (("ao", GROUP), ("ao_local", GROUP_LOCAL)):
        g = find_group(kind, name)
        if g:
            for n in g.nodes:
                if n.bl_idname == "ShaderNodeAmbientOcclusion":
                    n.samples = samples


# --------------------------------------------------------------------- materials
def editable(mat):
    return mat is not None and mat.library is None and mat.use_nodes and mat.node_tree is not None


def tuned_nodes(mat):
    if not editable(mat):
        return []
    return [n for n in mat.node_tree.nodes if n.get(TAG) and n.bl_idname == "ShaderNodeGroup"]


def is_tuned(mat):
    return bool(tuned_nodes(mat))


def first_node(mat):
    ns = tuned_nodes(mat)
    return ns[0] if ns else None


def insert(mat, local=False, samples=16):
    """Put an AO Tuner node in front of every Material Output's Surface. Returns nodes added."""
    if not editable(mat):
        return 0
    nt = mat.node_tree
    added = 0
    for out in [n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial"]:
        sock = out.inputs["Surface"]
        if not sock.is_linked:
            continue
        link = sock.links[0]
        if link.from_node.get(TAG):
            continue
        src = link.from_socket
        n = nt.nodes.new("ShaderNodeGroup")
        n.node_tree = group(local, samples)
        n.name = n.label = "AO Tuner"
        n[TAG] = 1
        n.width = 180
        n.location = (out.location.x, out.location.y + 260)
        nt.links.remove(link)
        nt.links.new(src, n.inputs[0])
        nt.links.new(n.outputs[0], sock)
        added += 1
    return added


def remove(mat):
    """Strip every AO Tuner node and reconnect what fed it. Returns nodes removed."""
    nodes = tuned_nodes(mat)
    nt = mat.node_tree if nodes else None
    for n in nodes:
        src = n.inputs[0].links[0].from_socket if n.inputs[0].is_linked else None
        dests = [l.to_socket for l in n.outputs[0].links]
        nt.nodes.remove(n)
        if src is not None:
            for d in dests:
                nt.links.new(src, d)
    return len(nodes)


def set_values(mat, strength=None, distance=None, contrast=None, tint=None, local=None):
    for n in tuned_nodes(mat):
        if local is not None:
            if n.node_tree is None or node_is_local(n) != bool(local):
                n.node_tree = group(local)
        for name, v in (("Strength", strength), ("Distance", distance), ("Contrast", contrast)):
            if v is not None:
                n.inputs[name].default_value = v
        if tint is not None:
            n.inputs["Tint"].default_value = (*tint[:3], 1.0)


def node_is_local(n):
    g = n.node_tree
    return g is not None and (g.get(KIND) == "ao_local" or (KIND not in g and g.name == GROUP_LOCAL))


def classify(mat):
    """METAL / GEM / OTHER from the material's shader nodes, looking inside node groups too.
    Gems win over metal. Our own groups are ignored."""
    if not editable(mat):
        return "OTHER"
    found = set()

    def walk(tree, seen):
        for n in tree.nodes:
            t = n.bl_idname
            if t in ("ShaderNodeBsdfGlass", "ShaderNodeBsdfRefraction"):
                found.add("GEM")
            elif t == "ShaderNodeBsdfPrincipled":
                tr = n.inputs["Transmission Weight"]
                if tr.is_linked or tr.default_value >= 0.5:
                    found.add("GEM")
                me = n.inputs["Metallic"]
                if me.is_linked or me.default_value >= 0.5:
                    found.add("METAL")
            elif t == "ShaderNodeBsdfMetallic":
                found.add("METAL")
            elif t == "ShaderNodeGroup" and n.node_tree is not None and KIND not in n.node_tree \
                    and not n.get(TAG) and n.node_tree.name not in seen:
                walk(n.node_tree, seen | {n.node_tree.name})

    walk(mat.node_tree, set())
    return "GEM" if "GEM" in found else ("METAL" if "METAL" in found else "OTHER")


def materials_of(objects):
    seen, out = set(), []
    for o in objects:
        for sl in getattr(o, "material_slots", ()):
            m = sl.material
            if m is not None and m.name_full not in seen:
                seen.add(m.name_full); out.append(m)
    return out


def _eval_materials(ob):
    ms = [sl.material for sl in getattr(ob, "material_slots", ()) if sl.material]
    data = getattr(ob, "data", None)
    if data is not None and hasattr(data, "materials"):
        ms += [m for m in data.materials if m]
    return [m.original for m in ms]


def find_materials(context, selected_only):
    """Every material that actually renders: material slots, plus materials reached through
    collection instances, Geometry Nodes (Set Material, instances) and arrays of instances."""
    scene = context.scene
    objs = list(context.selected_objects) if selected_only else list(scene.objects)
    out = materials_of(objs)
    seen = {m.name_full for m in out}
    sel = {o.name_full for o in objs}
    dg = context.evaluated_depsgraph_get()
    done = set()
    for inst in dg.object_instances:
        ob = inst.object
        owner = (inst.parent if inst.is_instance and inst.parent else ob).original
        if selected_only and owner.name_full not in sel and ob.original.name_full not in sel:
            continue
        key = (ob.name_full, inst.is_instance)
        if key in done:
            continue
        done.add(key)
        for m in _eval_materials(ob):
            if m.name_full not in seen:
                seen.add(m.name_full); out.append(m)
    return out


def model_size(context, mats):
    """Typical part size (bead, link, stone) of the geometry using `mats`, in scene units:
    the median of each part's thickness (smallest non-flat bounding-box side)."""
    names = {m.name_full for m in mats}
    dg = context.evaluated_depsgraph_get()
    sizes, flat, done = [], [], set()
    for inst in dg.object_instances:
        ob = inst.object
        if ob.type not in ("MESH", "CURVE", "SURFACE", "FONT", "META") or len(sizes) > 4000:
            continue
        if not any(m.name_full in names for m in _eval_materials(ob)):
            continue
        mw = inst.matrix_world
        key = (ob.name_full, tuple(round(v, 6) for v in mw.col[0]))   # same part, same scale -> once
        if key in done:
            continue
        done.add(key)
        pts = [mw @ Vector(c) for c in ob.bound_box]
        d = sorted(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))
        if d[2] <= 0:
            continue
        if d[0] > 0.02 * d[2]:
            sizes.append(d[0])
        else:
            flat.append(d[1])          # floors, backdrops, plates: only used if nothing else exists
    sizes = sorted(x for x in (sizes or flat) if x > 0)
    return sizes[(len(sizes) - 1) // 2] if sizes else None


# --------------------------------------------------------------------- on / off
def set_muted(mats, muted):
    """Muted group nodes pass the original shader straight through: the material renders
    exactly as before and the AO rays cost nothing."""
    for m in mats:
        for n in tuned_nodes(m):
            n.mute = muted


SCENE_SAVE = "aotuner_scene_ao"   # scene ID-prop: scene AO state from before AO Tuner took over


def scene_ao_on(scene):
    return bool(getattr(scene.cycles, "use_fast_gi", False))


def take_over_scene_ao(scene):
    """Remember the scene AO state once, then switch Cycles Fast GI off.
    Returns True if it was on and got switched off now."""
    if SCENE_SAVE not in scene:
        scene[SCENE_SAVE] = {"use_fast_gi": int(scene_ao_on(scene))}
    if scene_ao_on(scene):
        scene.cycles.use_fast_gi = False
        return True
    return False


def give_back_scene_ao(scene):
    """Put scene AO back to how it was before AO Tuner. Returns True if it was switched back on."""
    saved = scene.get(SCENE_SAVE)
    if saved is None:
        return False
    was_on = bool(saved.get("use_fast_gi", 0))
    scene.cycles.use_fast_gi = was_on
    del scene[SCENE_SAVE]
    return was_on


def saved_scene_ao(scene):
    """None = AO Tuner has not touched scene AO; True/False = Fast GI state it saved."""
    saved = scene.get(SCENE_SAVE)
    return None if saved is None else bool(saved.get("use_fast_gi", 0))


# --------------------------------------------------------------------- scene state
def sync_scene(scene, enabled, master, debug):
    scene[MASTER_PROP] = (float(master) if enabled else 0.0) - 1.0
    scene[DEBUG_PROP] = 1.0 if debug else 0.0
    scene.update_tag()
