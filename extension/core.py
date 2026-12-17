"""AO Tuner core: one shared node group per AO mode, inserted between a material's
shader and its Material Output. Everything the add-on adds is tagged so Remove puts
the material back exactly as it was. Nothing inside the user's shader is touched."""
import bpy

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


# --------------------------------------------------------------------- node group
def _build(name, local, samples):
    g = bpy.data.node_groups.get(name)
    if g is None:
        g = bpy.data.node_groups.new(name, "ShaderNodeTree")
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
    name = GROUP_LOCAL if local else GROUP
    g = bpy.data.node_groups.get(name)
    if g is None or g.get(TAG) != GROUP_VERSION:
        # rebuilding recreates the sockets: keep every material's values across the upgrade
        keep = []
        if g is not None:
            for m in bpy.data.materials:
                if m.node_tree:
                    for n in m.node_tree.nodes:
                        if n.bl_idname == "ShaderNodeGroup" and n.node_tree == g:
                            vals = {i.name: tuple(i.default_value) if i.name == "Tint" else i.default_value
                                    for i in n.inputs if hasattr(i, "default_value")}
                            ins = {i.name: i.links[0].from_socket for i in n.inputs if i.is_linked}
                            outs = [l.to_socket for o in n.outputs for l in o.links]
                            keep.append((m.node_tree, n, vals, ins, outs))
        g = _build(name, local, samples)
        for nt, n, vals, ins, outs in keep:      # sockets were recreated: restore values and wiring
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


def upgrade_groups():
    for name, local in ((GROUP, False), (GROUP_LOCAL, True)):
        if bpy.data.node_groups.get(name) is not None:
            group(local)


def set_metal_flag(mat, is_metal):
    for n in tuned_nodes(mat):
        if "Metal" in n.inputs:
            n.inputs["Metal"].default_value = 1.0 if is_metal else 0.0


def set_samples(samples):
    for name in (GROUP, GROUP_LOCAL):
        g = bpy.data.node_groups.get(name)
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
            want = GROUP_LOCAL if local else GROUP
            if n.node_tree is None or n.node_tree.name != want:
                n.node_tree = group(local)
        for name, v in (("Strength", strength), ("Distance", distance), ("Contrast", contrast)):
            if v is not None:
                n.inputs[name].default_value = v
        if tint is not None:
            n.inputs["Tint"].default_value = (*tint[:3], 1.0)


def node_is_local(n):
    return n.node_tree is not None and n.node_tree.name == GROUP_LOCAL


def classify(mat):
    """METAL / GEM / OTHER from the material's shader nodes. Gems win over metal."""
    if not editable(mat):
        return "OTHER"
    metal = False
    for n in mat.node_tree.nodes:
        t = n.bl_idname
        if t in ("ShaderNodeBsdfGlass", "ShaderNodeBsdfRefraction"):
            return "GEM"
        if t == "ShaderNodeBsdfPrincipled":
            tr = n.inputs["Transmission Weight"]
            if tr.is_linked or tr.default_value >= 0.5:
                return "GEM"
            me = n.inputs["Metallic"]
            if me.is_linked or me.default_value >= 0.5:
                metal = True
        elif t == "ShaderNodeBsdfMetallic":
            metal = True
    return "METAL" if metal else "OTHER"


def materials_of(objects):
    seen, out = set(), []
    for o in objects:
        for sl in getattr(o, "material_slots", ()):
            m = sl.material
            if m is not None and m.name not in seen:
                seen.add(m.name); out.append(m)
    return out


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
