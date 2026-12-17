"""Gem Boost: a tagged 'Gem Boost' node in front of a gem material's output that renders the
stone as real dispersive glass (fire on every bounce), with sparkle, AB coating and tint.
Plus gem render settings that are saved and restored, and a fix for metal that sits next to
stones. Like AO Tuner: nothing inside the user's shader is changed, and off = exactly as before."""
import bpy
from mathutils import kdtree
from . import core

TAG = "aotuner_gem"
GROUP = "Gem Boost"
GROUP_VERSION = 1
RENDER_SAVE = "aotuner_gem_render"
NEAR_TAG = "aotuner_near_gem"     # object tag: set by "metal touching stones"


def set_near(o, value):
    """value = AO multiplier for the METAL faces of this object (1 = normal). None clears."""
    if o.library is not None:                  # linked objects are read-only
        return False
    if value is None:
        o.pop(core.NEAR_PROP, None); o.pop(NEAR_TAG, None)
    else:
        o[core.NEAR_PROP] = float(value) - 1.0
        o[NEAR_TAG] = 1
    o.update_tag()
    return True

# (label, IOR, Abbe number). Abbe from common gem references: lower = more fire.
PRESETS = {
    "DIAMOND": ("Diamond", 2.42, 55.0),
    "CZ": ("Cubic Zirconia", 2.17, 33.0),
    "CRYSTAL": ("Crystal Glass", 1.56, 32.0),
    "SAPPHIRE": ("Sapphire / Ruby", 1.77, 72.0),
    "QUARTZ": ("Quartz", 1.54, 69.0),
    "GLASS": ("Plain Glass", 1.50, 58.0),
}

RENDER_KEYS = ("max_bounces", "glossy_bounces", "transmission_bounces", "sample_clamp_indirect",
               "blur_glossy", "caustics_reflective", "caustics_refractive")


# --------------------------------------------------------------------- node group
def _build(g):
    if g is None:
        g = bpy.data.node_groups.new(GROUP, "ShaderNodeTree")   # auto-renamed if the name is taken
    g[core.KIND] = "gem"
    g.interface.clear(); g.nodes.clear()
    it = g.interface

    def sock(name, typ, default, lo=None, hi=None, desc="", subtype=None):
        s = it.new_socket(name, in_out="INPUT", socket_type=typ)
        if subtype:
            s.subtype = subtype
        s.default_value = default
        if lo is not None:
            s.min_value, s.max_value = lo, hi
        s.description = desc

    it.new_socket("Shader", in_out="INPUT", socket_type="NodeSocketShader")
    sock("Blend", "NodeSocketFloat", 1.0, 0, 1, "1 = full Gem Boost look, 0 = your original shader", "FACTOR")
    sock("IOR", "NodeSocketFloat", 2.42, 1.0, 3.0, "Refractive index. Higher = more internal reflection and sparkle")
    sock("Abbe", "NodeSocketFloat", 55.0, 5.0, 100.0, "Abbe number of the stone. Lower = more colour split")
    sock("Fire", "NodeSocketFloat", 1.5, 0.0, 4.0, "Rainbow fire. 1 = physically correct, above 1 = exaggerated")
    sock("Roughness", "NodeSocketFloat", 0.0, 0.0, 0.5, "Frosting. Keep near 0 for sharp sparkle", "FACTOR")
    sock("Tint", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0), desc="Stone colour. White = clear crystal")
    sock("Sparkle", "NodeSocketFloat", 0.1, 0.0, 1.0, "Extra mirror highlights on the facets (artistic boost)")
    sock("Iridescence", "NodeSocketFloat", 0.0, 0.0, 1500.0,
         "AB / aurora coating: thin-film thickness in nanometres. 0 = off, 250-600 = rainbow sheen")
    it.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")

    N, L = g.nodes, g.links

    def node(t, x, y):
        n = N.new(t); n.location = (x, y); return n

    def math(op, x, y, a, b, clamp=False):
        n = node("ShaderNodeMath", x, y); n.operation = op; n.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if isinstance(v, bpy.types.NodeSocket):
                L.new(v, n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return n.outputs[0]

    gi = node("NodeGroupInput", -800, 0)
    go = node("NodeGroupOutput", 700, 0)
    p = node("ShaderNodeBsdfPrincipled", 0, 200)
    p.inputs["Transmission Weight"].default_value = 1.0
    p.inputs["Metallic"].default_value = 0.0
    L.new(gi.outputs["Tint"], p.inputs["Base Color"])
    L.new(gi.outputs["Roughness"], p.inputs["Roughness"])
    L.new(gi.outputs["IOR"], p.inputs["IOR"])
    L.new(gi.outputs["Iridescence"], p.inputs["Thin Film Thickness"])
    # Fire up to 1 scales dispersion to physical; above 1 lowers the Abbe number (more split)
    L.new(math("MINIMUM", -400, 100, gi.outputs["Fire"], 1.0), p.inputs["Transmission Dispersion Scale"])
    L.new(math("DIVIDE", -250, -20, gi.outputs["Abbe"], math("MAXIMUM", -400, -60, gi.outputs["Fire"], 1.0)),
          p.inputs["Transmission Dispersion Abbe Number"])

    gl = node("ShaderNodeBsdfGlossy", 0, -250)
    L.new(gi.outputs["Roughness"], gl.inputs["Roughness"])
    L.new(gi.outputs["Sparkle"], gl.inputs["Color"])
    add = node("ShaderNodeAddShader", 300, 0)
    L.new(p.outputs[0], add.inputs[0]); L.new(gl.outputs[0], add.inputs[1])
    mix = node("ShaderNodeMixShader", 500, 0)
    L.new(gi.outputs["Blend"], mix.inputs[0]); L.new(gi.outputs[0], mix.inputs[1]); L.new(add.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], go.inputs[0])
    g[TAG] = GROUP_VERSION
    return g


def group():
    g = core.find_group("gem", GROUP)
    if g is None or g.get(TAG) != GROUP_VERSION:
        g = core.rebuild_keep(g, _build)
    return g


def upgrade_group():
    if core.find_group("gem", GROUP) is not None:
        group()


# --------------------------------------------------------------------- materials
INPUTS = ("Blend", "IOR", "Abbe", "Fire", "Roughness", "Tint", "Sparkle", "Iridescence")


def gem_nodes(mat):
    if not core.editable(mat):
        return []
    return [n for n in mat.node_tree.nodes if n.get(TAG) and n.bl_idname == "ShaderNodeGroup"]


def is_boosted(mat):
    return bool(gem_nodes(mat))


def first_node(mat):
    ns = gem_nodes(mat)
    return ns[0] if ns else None


def insert(mat):
    """Put a Gem Boost node right after the user's shader: before AO Tuner if present."""
    if not core.editable(mat):
        return 0
    nt = mat.node_tree
    added = 0
    for out in [n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial"]:
        sock = out.inputs["Surface"]
        if not sock.is_linked:
            continue
        frm = sock.links[0].from_node
        if frm.get(core.TAG):                     # AO Tuner node sits there: go one step up
            sock = frm.inputs[0]
            if not sock.is_linked:
                continue
            frm = sock.links[0].from_node
        if frm.get(TAG):
            continue
        link = sock.links[0]
        src = link.from_socket
        n = nt.nodes.new("ShaderNodeGroup")
        n.node_tree = group()
        n.name = n.label = "Gem Boost"
        n[TAG] = 1
        n.width = 180
        n.location = (out.location.x - 220, out.location.y + 300)
        nt.links.remove(link)
        nt.links.new(src, n.inputs[0])
        nt.links.new(n.outputs[0], sock)
        added += 1
    return added


def remove(mat):
    nodes = gem_nodes(mat)
    nt = mat.node_tree if nodes else None
    for n in nodes:
        src = n.inputs[0].links[0].from_socket if n.inputs[0].is_linked else None
        dests = [l.to_socket for l in n.outputs[0].links]
        nt.nodes.remove(n)
        if src is not None:
            for d in dests:
                nt.links.new(src, d)
    return len(nodes)


def set_values(mat, **vals):
    for n in gem_nodes(mat):
        for k, v in vals.items():
            if v is None:
                continue
            if k == "Tint":
                v = (*v[:3], 1.0)
            n.inputs[k].default_value = v


def set_muted(mats, muted):
    for m in mats:
        for n in gem_nodes(m):
            n.mute = muted


# --------------------------------------------------------------------- render settings
def render_values(b, base_max):
    gl, tr = b.glossy_bounces, b.transmission_bounces
    return {"glossy_bounces": gl, "transmission_bounces": tr, "max_bounces": max(base_max, gl, tr),
            "sample_clamp_indirect": b.clamp_indirect, "blur_glossy": b.filter_glossy,
            "caustics_reflective": b.caustics, "caustics_refractive": b.caustics}


def take_render(scene, b):
    """Save the scene's own render values once, then write the gem ones. True = first takeover."""
    cy = scene.cycles
    first = RENDER_SAVE not in scene
    if first:
        scene[RENDER_SAVE] = {k: (float(getattr(cy, k)) if isinstance(getattr(cy, k), float) else int(getattr(cy, k)))
                              for k in RENDER_KEYS}
    for k, v in render_values(b, int(scene[RENDER_SAVE]["max_bounces"])).items():
        setattr(cy, k, v)
    return first


def give_render(scene):
    saved = scene.get(RENDER_SAVE)
    if saved is None:
        return False
    cy = scene.cycles
    for k in RENDER_KEYS:
        if k in saved:
            cur = getattr(cy, k)
            v = saved[k]
            setattr(cy, k, bool(v) if isinstance(cur, bool) else (float(v) if isinstance(cur, float) else int(v)))
    del scene[RENDER_SAVE]
    return True


# --------------------------------------------------------------------- metal next to stones
def _world_points(ob_eval, matrix, limit):
    try:
        me = ob_eval.to_mesh()
    except RuntimeError:
        return []
    if me is None:
        return []
    vs = me.vertices
    step = max(1, len(vs) // limit)
    pts = [matrix @ vs[i].co for i in range(0, len(vs), step)]
    ob_eval.to_mesh_clear()
    return pts


def metal_near_gems(context, margin, is_gem_obj, is_metal_obj):
    """Metal objects with geometry within `margin` of any stone, plus objects that hold
    stones and metal together.
    Stone geometry includes instances (arrays, geometry nodes)."""
    dg = context.evaluated_depsgraph_get()
    gem_pts = []
    for inst in dg.object_instances:
        src = (inst.parent if inst.is_instance and inst.parent else inst.object).original
        ob = inst.object
        if ob.type != "MESH":
            continue
        if is_gem_obj(ob.original) or is_gem_obj(src):
            gem_pts += _world_points(ob, inst.matrix_world.copy(), 20000)
    if not gem_pts:
        return [], 0
    kd = kdtree.KDTree(len(gem_pts))
    for i, p in enumerate(gem_pts):
        kd.insert(p, i)
    kd.balance()
    near = []
    for o in context.scene.objects:
        if o.type != "MESH" or not is_metal_obj(o) or not o.visible_get():
            continue
        if is_gem_obj(o):            # stones and metal in one object (settings, beads): always touching
            near.append(o); continue
        oe = o.evaluated_get(dg)
        for p in _world_points(oe, o.matrix_world.copy(), 4000):
            if kd.find(p)[2] <= margin:
                near.append(o); break
    return near, len(gem_pts)
