"""AO Tuner - separate ambient occlusion for every material (metals vs gems & glass)."""
import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from . import core, gem, help as helptext

CATS = (("METAL", "Metals", "Gold, silver, copper, any metallic material", "SHADING_RENDERED", 0),
        ("GEM", "Gems & Glass", "Crystals, diamonds, glass, anything transmissive", "SHADING_SOLID", 1),
        ("OTHER", "Other", "Everything else: plastic, cord, packaging", "MATERIAL", 2))
CAT_LABEL = {c[0]: c[1] for c in CATS}
CAT_ATTR = {"METAL": "metal", "GEM": "gem", "OTHER": "other"}


# --------------------------------------------------------------------- helpers
def settings(context):
    return context.scene.ao_tuner


def effective_cat(mat):
    c = mat.ao_tuner.category
    return core.classify(mat) if c == "AUTO" else c


def scene_tuned(scene, only_selected=False, context=None):
    """Tuned materials. Whole file (not just slots), so materials reached through collection
    instances or Geometry Nodes are always switched on/off with everything else."""
    if only_selected and context:
        return [m for m in core.materials_of(context.selected_objects) if core.is_tuned(m)]
    return [m for m in bpy.data.materials if m.users and core.is_tuned(m)]


def push(mat, cat):
    """Copy a category's values onto one material."""
    mat.ao_tuner["_pushing"] = True
    try:
        mat.ao_tuner.only_local = cat.only_local
    finally:
        del mat.ao_tuner["_pushing"]
    core.set_values(mat, cat.strength, cat.distance, cat.contrast, cat.tint, cat.only_local)
    core.set_metal_flag(mat, effective_cat(mat) == "METAL")


def push_category(scene, key):
    cat = getattr(scene.ao_tuner, CAT_ATTR[key])
    for m in scene_tuned(scene):
        if m.ao_tuner.follow and effective_cat(m) == key:
            push(m, cat)


def _sync(self, context):
    s = context.scene.ao_tuner
    core.sync_scene(context.scene, s.enabled, s.master, s.debug)


SCENE_AO_WHY = ("Cycles Fast GI adds the same AO to every material, which would fight "
                "per-material AO")


def notify(context, title, lines, icon="INFO"):
    """Non-blocking: message in the status bar for a few seconds, no click needed.
    The panel keeps a lasting explanation (e.g. the Scene AO box)."""
    text = f"{title}: " + "  ".join(lines)
    print("AO Tuner:", text)
    if bpy.app.background:
        return
    ws = getattr(context, "workspace", None)
    if ws is None:
        return
    try:
        ws.status_text_set(text)
    except Exception:
        return
    _notify_token[0] += 1
    token = _notify_token[0]

    def clear():
        if _notify_token[0] == token:          # a newer message keeps its own timer
            try:
                ws.status_text_set(None)
            except Exception:
                pass
        return None
    bpy.app.timers.register(clear, first_interval=6.0)


_notify_token = [0]


def scene_boosted(scene, only_selected=False, context=None):
    if only_selected and context:
        return [m for m in core.materials_of(context.selected_objects) if gem.is_boosted(m)]
    return [m for m in bpy.data.materials if m.users and gem.is_boosted(m)]


def length_str(context, v):
    us = context.scene.unit_settings
    try:
        return bpy.utils.units.to_string(us.system if us.system != "NONE" else "METRIC", "LENGTH",
                                         v * us.scale_length, precision=3)
    except Exception:
        return f"{v:.4g}"


def fit_to_model(context, mats):
    """Scale every distance to the model: works the same on real-scale jewelry, a model built in
    centimetres-as-metres, or an object scaled x100. Returns the part size or None."""
    ref = core.model_size(context, mats)
    if not ref:
        return None
    s = settings(context)
    s.metal.distance = ref * 0.16
    s.gem.distance = ref * 0.05
    s.other.distance = ref * 0.16
    s.boost.near_margin = ref * 0.08
    s.model_size = ref
    s.calibrated = True
    return ref


def auto_fit(context, mats):
    """First use in a file: fit distances to the model. Never overrides later tuning."""
    s = settings(context)
    if s.calibrated:
        return None
    if scene_tuned(context.scene) or scene_boosted(context.scene):
        s.calibrated = True                   # file already tuned by hand: leave it alone
        return None
    return fit_to_model(context, mats)


def apply_state(context):
    """Single place that makes the scene match the switches. AO Tuner off = everything
    (AO, Gem Boost, scene AO, render settings) exactly as before. Returns popup lines."""
    sc = context.scene
    s = sc.ao_tuner
    b = s.boost
    ao_mats, gem_mats = scene_tuned(sc), scene_boosted(sc)
    core.upgrade_groups()
    gem.upgrade_group()
    for m in ao_mats:
        core.set_metal_flag(m, effective_cat(m) == "METAL")
    core.set_muted(ao_mats, not s.enabled)
    gem.set_muted(gem_mats, not (s.enabled and b.enabled))
    core.sync_scene(sc, s.enabled, s.master, s.debug)
    lines = []
    if s.enabled and ao_mats:
        if core.take_over_scene_ao(sc):
            lines += ["Scene AO (Cycles Fast GI) turned OFF:", "  " + SCENE_AO_WHY + ".",
                      "  It comes back when AO Tuner is turned off or removed."]
    elif core.give_back_scene_ao(sc):
        lines += ["Scene AO (Cycles Fast GI) restored."]
    if s.enabled and b.enabled and b.render_boost and gem_mats:
        if gem.take_render(sc, b):
            lines += ["Gem render settings applied (more bounces, no indirect clamp).",
                      "  Your own values are saved and come back when Gem Boost is off."]
    elif gem.give_render(sc):
        lines += ["Render settings restored to your own values."]
    return lines


def _toggle(self, context):
    lines = apply_state(context)
    s = context.scene.ao_tuner
    if lines:
        title = "AO Tuner on" if s.enabled else "AO Tuner off: everything restored"
        notify(context, title, lines)


_overlay = None


def _draw_overlay():
    """Big banner in every 3D view while the AO mask replaces the materials."""
    ctx = bpy.context
    sc = getattr(ctx, "scene", None)
    if sc is None or not sc.ao_tuner.debug or not sc.ao_tuner.enabled:
        return
    import blf
    region = ctx.region
    font = 0
    size = int(16 * ctx.preferences.system.ui_scale)
    blf.size(font, size)
    text = "AO MASK VIEW ON  -  materials hidden  (AO Tuner panel)"
    w, _h = blf.dimensions(font, text)
    top, right = region.height, region.width
    for r in ctx.area.regions:                 # stay clear of overlapping header and sidebar
        if r.type in ("HEADER", "TOOL_HEADER") and r.alignment == "TOP":
            top -= r.height
        elif r.type == "UI" and r.width > 1 and r.x > region.x:
            right = min(right, r.x - region.x)
    if w > right - 40:                         # narrow view: short version
        text = "AO MASK VIEW ON"
        w, _h = blf.dimensions(font, text)
    # bottom centre: top-left carries the view name / stats text in narrow viewports
    blf.position(font, max(10, (right - w) / 2), size * 2.0, 0)
    blf.color(font, 1.0, 0.35, 0.2, 1.0)
    blf.enable(font, blf.SHADOW)
    blf.shadow(font, 3, 0, 0, 0, 1)
    blf.draw(font, text)
    blf.disable(font, blf.SHADOW)


def _redraw_3d(context):
    wm = getattr(context, "window_manager", None)
    for win in (wm.windows if wm else ()):
        for a in win.screen.areas:
            if a.type == "VIEW_3D":
                a.tag_redraw()


def _debug(self, context):
    _sync(self, context)
    _redraw_3d(context)


def _samples(self, context):
    core.set_samples(context.scene.ao_tuner.samples)


# --------------------------------------------------------------------- properties
def make_category(key, strength, distance, contrast, local):
    def upd(self, context):
        push_category(context.scene, key)
    ann = {
        "strength": FloatProperty(name="Strength", default=strength, min=0, max=2, soft_max=1, update=upd,
                                  description="How dark the occluded areas get (grooves, contact points). 0 = no AO, 1 = full. Typical: metals 0.6-1, gems 0.1-0.3"),
        "distance": FloatProperty(name="Distance", default=distance, min=0, soft_max=0.01, subtype="DISTANCE",
                                  precision=4, update=upd, description="How far another surface can be and still darken this one. Small = only tight crevices, large = soft wide shading. 0 = no AO"),
        "contrast": FloatProperty(name="Contrast", default=contrast, min=0.1, max=4, update=upd,
                                  description="1 = natural. Above 1 keeps AO tight in the deepest corners, below 1 spreads it wider and softer"),
        "tint": FloatVectorProperty(name="Tint", subtype="COLOR", size=3, min=0, max=1, default=(0, 0, 0),
                                    update=upd, description="Colour the occluded areas fade towards. Black = plain darkening; a warm brown can look richer on gold"),
        "only_local": BoolProperty(name="Only Local", default=local, update=upd,
                                   description="Only the object itself occludes it, not neighbours "
                                               "(Cycles only). Stops prongs and settings darkening stones"),
    }
    return type(f"AOTUNER_PG_cat_{key.lower()}", (bpy.types.PropertyGroup,), {"__annotations__": ann})


# jewelry at real-world scale: metals get contact AO in links/settings, stones barely any
CatMetal = make_category("METAL", 0.8, 0.001, 1.0, False)
CatGem = make_category("GEM", 0.15, 0.0003, 1.5, True)
CatOther = make_category("OTHER", 0.5, 0.001, 1.0, False)


def boost_vals(b):
    return {"Blend": b.blend, "IOR": b.ior, "Abbe": b.abbe, "Fire": b.fire, "Roughness": b.roughness,
            "Tint": b.tint, "Sparkle": b.sparkle, "Iridescence": b.iridescence}


def push_boost(scene):
    b = scene.ao_tuner.boost
    for m in scene_boosted(scene):
        if m.ao_tuner.gem_follow:
            gem.set_values(m, **boost_vals(b))


def _boost(self, context):
    push_boost(context.scene)


def _preset(self, context):
    if self.preset != "CUSTOM" and not self.get("_lock"):
        _, ior, abbe = gem.PRESETS[self.preset]
        self["_lock"] = True
        try:
            self.ior, self.abbe = ior, abbe
        finally:
            del self["_lock"]
    push_boost(context.scene)


def _optic(self, context):
    """Hand-edited IOR/Abbe -> preset becomes Custom."""
    if not self.get("_lock"):
        self["_lock"] = True
        try:
            self.preset = "CUSTOM"
        finally:
            del self["_lock"]
    push_boost(context.scene)


def _render(self, context):
    apply_state(context)


def _near_ao(self, context):
    for o in context.scene.objects:
        if o.get(gem.NEAR_TAG):
            gem.set_near(o, self.near_ao)


class AOTUNER_PG_boost(bpy.types.PropertyGroup):
    enabled: BoolProperty(name="Gem Boost", default=True, update=_toggle,
                          description="Off = gem materials and render settings exactly as before")
    preset: EnumProperty(name="Stone", default="DIAMOND", update=_preset,
                         items=tuple((k, v[0], f"IOR {v[1]}, Abbe {v[2]:g}") for k, v in gem.PRESETS.items())
                         + (("CUSTOM", "Custom", "Your own IOR / Abbe"),))
    ior: FloatProperty(name="IOR", default=2.42, min=1.0, max=3.0, update=_optic,
                       description="Refractive index. Higher = more internal reflection = more sparkle")
    abbe: FloatProperty(name="Abbe", default=55.0, min=5.0, max=100.0, update=_optic,
                        description="Abbe number of the stone. Lower = stronger colour split")
    fire: FloatProperty(name="Fire", default=1.5, min=0.0, max=4.0, update=_boost,
                        description="Rainbow fire. 0 = none, 1 = physically correct, above 1 = exaggerated")
    sparkle: FloatProperty(name="Sparkle", default=0.1, min=0.0, max=1.0, update=_boost,
                           description="Extra mirror highlights on the facets (artistic boost)")
    roughness: FloatProperty(name="Frost", default=0.0, min=0.0, max=0.5, update=_boost,
                             description="Surface roughness. Keep near 0 for crisp sparkle")
    iridescence: FloatProperty(name="AB Coating", default=0.0, min=0.0, max=1500.0, update=_boost,
                               description="Aurora Borealis coating: thin-film thickness in nm. "
                                           "0 = off, 250-600 = rainbow sheen")
    tint: FloatVectorProperty(name="Tint", subtype="COLOR", size=3, min=0, max=1, default=(1, 1, 1),
                              update=_boost, description="Stone colour. White = clear crystal")
    blend: FloatProperty(name="Blend", default=1.0, min=0.0, max=1.0, subtype="FACTOR", update=_boost,
                         description="1 = full Gem Boost look, 0 = your original gem shader")
    render_boost: BoolProperty(name="Gem Render Settings", default=True, update=_render,
                               description="Raise bounces and remove the clamps that kill sparkle. "
                                           "Your own values are saved and restored when off")
    glossy_bounces: IntProperty(name="Glossy Bounces", default=16, min=0, max=64, update=_render,
                                description="Reflections inside the stone. Too low = dark grey facets")
    transmission_bounces: IntProperty(name="Transmission Bounces", default=16, min=0, max=64, update=_render)
    clamp_indirect: FloatProperty(name="Clamp Indirect", default=0.0, min=0.0, max=1000.0, update=_render,
                                  description="0 = off. Clamping dims the bright paths that make sparkle")
    filter_glossy: FloatProperty(name="Filter Glossy", default=0.1, min=0.0, max=10.0, update=_render,
                                 description="Blurs tiny highlights to cut noise. Lower = crisper sparkle")
    caustics: BoolProperty(name="Caustics", default=True, update=_render,
                           description="Light focused through stones onto metal and each other")
    near_margin: FloatProperty(name="Touch Distance", default=0.0005, min=0.0, soft_max=0.005,
                               subtype="DISTANCE", precision=4,
                               description="Metal closer than this to a stone counts as touching it")
    near_ao: FloatProperty(name="AO on That Metal", default=0.25, min=0.0, max=1.0, subtype="FACTOR",
                           update=_near_ao,
                           description="AO multiplier for metal objects touching stones. "
                                       "Stones let light through, so they should barely darken metal")


class AOTUNER_PG_scene(bpy.types.PropertyGroup):
    enabled: BoolProperty(name="Enabled", default=True, update=_toggle,
                          description="Off = every material renders exactly as before and scene AO "
                                      "comes back. On = AO Tuner takes over again")
    master: FloatProperty(name="Master", default=1.0, min=0, max=3, soft_max=2, update=_sync,
                          description="Scales the AO of every material at once. 1 = as set, 0.5 = half, 2 = double")
    debug: BoolProperty(name="Show AO Mask", default=False, update=_debug,
                        description="Render only the AO mask (white = open, black = occluded) to tune it")
    samples: IntProperty(name="AO Samples", default=16, min=1, max=128, update=_samples,
                         description="AO rays per sample in Cycles. Raise to 32-64 if the AO looks grainy (slower)")
    calibrated: BoolProperty(default=False, options={"HIDDEN"})
    model_size: FloatProperty(name="Part Size", default=0.0, subtype="DISTANCE", precision=4,
                              description="Typical part size the distances were fitted to")
    selected_only: BoolProperty(name="Selected Only", default=False,
                                description="List only materials of selected objects")
    metal: PointerProperty(type=CatMetal)
    gem: PointerProperty(type=CatGem)
    other: PointerProperty(type=CatOther)
    boost: PointerProperty(type=AOTUNER_PG_boost)


def _mat_follow(self, context):
    mat = self.id_data
    core.set_metal_flag(mat, effective_cat(mat) == "METAL")
    if self.follow and core.is_tuned(mat):
        push(mat, getattr(context.scene.ao_tuner, CAT_ATTR[effective_cat(mat)]))


def _mat_local(self, context):
    if self.get("_pushing"):
        return
    core.set_values(self.id_data, local=self.only_local)


def _gem_follow(self, context):
    if self.gem_follow and gem.is_boosted(self.id_data):
        gem.set_values(self.id_data, **boost_vals(context.scene.ao_tuner.boost))


class AOTUNER_PG_material(bpy.types.PropertyGroup):
    category: EnumProperty(name="Category", update=_mat_follow,
                           items=(("AUTO", "Auto", "Detect from the shader (transmission = gem, metallic = metal)",
                                   "AUTO", 0),) + tuple((k, l, d, i, n + 1) for k, l, d, i, n in CATS))
    follow: BoolProperty(name="Follow Category", default=True, update=_mat_follow,
                         description="Linked: this material uses its category's sliders. Click to unlink and give it its own Strength, Distance, Contrast, Tint")
    only_local: BoolProperty(name="Only Local", default=False, update=_mat_local,
                             description="Only the object itself occludes it, not neighbours (Cycles only)")
    gem_follow: BoolProperty(name="Follow Gem Look", default=True, update=_gem_follow,
                             description="Use the Gem Boost look. Off = this stone keeps its own values")


def _get_obj(self):
    return 1.0 + float(self.get(core.OBJ_PROP, 0.0))


def _set_obj(self, v):
    if self.library is not None:                # linked objects are read-only
        return
    self[core.OBJ_PROP] = float(v) - 1.0
    self.update_tag()


# --------------------------------------------------------------------- operators
SCOPE = (("SELECTED", "Selected", "Materials of the selected objects"),
         ("SCENE", "Scene", "Every material in the scene"),
         ("MATERIAL", "Material", "One material by name"))


def _targets(context, scope, name):
    if scope == "MATERIAL":
        m = bpy.data.materials.get(name)
        return [m] if m else []
    return core.find_materials(context, scope == "SELECTED")


class AOTUNER_OT_apply(bpy.types.Operator):
    bl_idname = "aotuner.apply"
    bl_label = "Add AO"
    bl_description = "Add per-material AO. Each material starts with its category's settings"
    bl_options = {"REGISTER", "UNDO"}
    scope: EnumProperty(items=SCOPE, default="SELECTED")
    material: StringProperty()

    def why_nothing(self, context, targets):
        if self.scope == "SELECTED" and not context.selected_objects:
            return ("No objects selected. Select objects in the viewport, or use "
                    "'Active Material' to add AO to just one material")
        if not targets:
            return "No materials found"
        done = [m.name for m in targets if core.is_tuned(m)]
        if done and len(done) == len(targets):
            return f"Already has AO: {', '.join(done[:4])}{' ...' if len(done) > 4 else ''}"
        return "These materials can't be edited (linked from a library)"

    def execute(self, context):
        s = settings(context)
        core.group(False, s.samples); core.group(True, s.samples)
        counts, skipped = {"METAL": 0, "GEM": 0, "OTHER": 0}, 0
        targets = _targets(context, self.scope, self.material)
        fitted = auto_fit(context, targets)
        for m in targets:
            if core.is_tuned(m):
                continue
            if not core.editable(m):
                skipped += 1; continue
            key = effective_cat(m)
            cat = getattr(s, CAT_ATTR[key])
            if core.insert(m, cat.only_local, s.samples):
                push(m, cat); counts[key] += 1
                core.set_muted([m], not s.enabled)
        core.sync_scene(context.scene, s.enabled, s.master, s.debug)
        n = sum(counts.values())
        if not n:
            self.report({"WARNING"}, self.why_nothing(context, targets))
            return {"FINISHED"}
        msg = (f"AO added to {n} material(s): {counts['METAL']} metal, {counts['GEM']} gem/glass, "
               f"{counts['OTHER']} other")
        if skipped:
            msg += f" ({skipped} linked/no-node material(s) skipped)"
        if fitted:
            msg += f". Distances fitted to the model (part size {length_str(context, fitted)})"
        lines = apply_state(context)
        if lines:
            msg += ". " + " ".join(l.strip() for l in lines)
            notify(context, "AO Tuner", lines)
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class AOTUNER_OT_remove(bpy.types.Operator):
    bl_idname = "aotuner.remove"
    bl_label = "Remove AO"
    bl_description = "Remove AO Tuner and restore the materials exactly as they were"
    bl_options = {"REGISTER", "UNDO"}
    scope: EnumProperty(items=SCOPE, default="SELECTED")
    material: StringProperty()

    def execute(self, context):
        n = 0
        for m in _targets(context, self.scope, self.material):
            if core.remove(m):
                n += 1
        msg = f"AO removed from {n} material(s)"
        lines = apply_state(context)
        if lines:
            msg += ". " + " ".join(l.strip() for l in lines)
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class AOTUNER_OT_reset(bpy.types.Operator):
    bl_idname = "aotuner.reset"
    bl_label = "Use Category Settings"
    bl_description = "Make this material follow its category again"
    bl_options = {"REGISTER", "UNDO"}
    material: StringProperty()

    def execute(self, context):
        m = bpy.data.materials.get(self.material)
        if m:
            m.ao_tuner.follow = True
            push(m, getattr(settings(context), CAT_ATTR[effective_cat(m)]))
        return {"FINISHED"}


class AOTUNER_OT_copy_object(bpy.types.Operator):
    bl_idname = "aotuner.copy_object"
    bl_label = "Copy to Selected"
    bl_description = "Give every selected object the active object's AO multiplier"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.active_object is not None

    def execute(self, context):
        v = context.active_object.ao_tuner_mult
        for o in context.selected_objects:
            o.ao_tuner_mult = v
        return {"FINISHED"}


class AOTUNER_OT_fit(bpy.types.Operator):
    bl_idname = "aotuner.fit"
    bl_label = "Fit to Model"
    bl_description = ("Measure the model (selected objects, or the whole scene) and scale every AO "
                      "distance to it. Use after scaling the model or opening a model at another scale")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        sel = bool(context.selected_objects)
        ref = fit_to_model(context, core.find_materials(context, sel))
        if not ref:
            self.report({"WARNING"}, "No geometry with materials found to measure")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Distances fitted to part size {length_str(context, ref)} "
                              f"({'selection' if sel else 'scene'})")
        return {"FINISHED"}


class AOTUNER_OT_scene_ao_off(bpy.types.Operator):
    bl_idname = "aotuner.scene_ao_off"
    bl_label = "Turn Off Scene AO"
    bl_description = ("Cycles Fast GI applies one AO to every material, which fights per-material AO. "
                      "Turn it off so AO Tuner is the only AO")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        core.take_over_scene_ao(context.scene)
        self.report({"INFO"}, "Scene AO off. AO Tuner restores it when turned off or removed")
        return {"FINISHED"}


def _gem_targets(context, scope, name):
    if scope == "MATERIAL":
        return _targets(context, scope, name)
    return [m for m in _targets(context, scope, name) if effective_cat(m) == "GEM"]


class AOTUNER_OT_gem_apply(bpy.types.Operator):
    bl_idname = "aotuner.gem_apply"
    bl_label = "Boost Gems"
    bl_description = "Add Gem Boost to gem & glass materials (your shaders stay untouched)"
    bl_options = {"REGISTER", "UNDO"}
    scope: EnumProperty(items=SCOPE, default="SELECTED")
    material: StringProperty()

    def why_nothing(self, context):
        """Say exactly why nothing was boosted and what to do about it."""
        where = {"SELECTED": "the selected objects", "SCENE": "this scene"}.get(self.scope, self.material)
        if self.scope == "SELECTED" and not context.selected_objects:
            return ("No objects selected. Select the stones in the viewport, use Boost Scene, "
                    "or 'Active Material' to boost just one material")
        mats = _targets(context, self.scope, self.material)
        if not mats:
            return f"No materials on {where}"
        gems = [m for m in mats if effective_cat(m) == "GEM"]
        if gems and all(gem.is_boosted(m) for m in gems):
            return f"Already boosted: {', '.join(m.name for m in gems[:4])}. Tune them in Gem Look"
        if gems:
            return f"Can't edit {', '.join(m.name for m in gems[:4])} (linked or no nodes)"
        found = ", ".join(f"{m.name} = {CAT_LABEL[effective_cat(m)]}" for m in mats[:4])
        return (f"No Gems & Glass materials on {where} ({found}). If a stone material is listed as "
                f"something else, set its category to Gems & Glass in Properties > Material > AO Tuner")

    def execute(self, context):
        b = settings(context).boost
        gem.group()
        n = 0
        targets = _gem_targets(context, self.scope, self.material)
        auto_fit(context, _targets(context, self.scope, self.material))
        for m in targets:
            if gem.is_boosted(m) or not core.editable(m):
                continue
            if gem.insert(m):
                m.ao_tuner.gem_follow = True
                gem.set_values(m, **boost_vals(b)); n += 1
        if not n:
            self.report({"WARNING"}, self.why_nothing(context))
            return {"FINISHED"}
        lines = apply_state(context)
        msg = f"Gem Boost added to {n} material(s)"
        if lines:
            msg += ". " + " ".join(l.strip() for l in lines)
            notify(context, "Gem Boost", lines)
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class AOTUNER_OT_gem_remove(bpy.types.Operator):
    bl_idname = "aotuner.gem_remove"
    bl_label = "Remove Gem Boost"
    bl_description = "Remove Gem Boost and restore the gem materials exactly as they were"
    bl_options = {"REGISTER", "UNDO"}
    scope: EnumProperty(items=SCOPE, default="SELECTED")
    material: StringProperty()

    def execute(self, context):
        n = sum(1 for m in _targets(context, self.scope, self.material) if gem.remove(m))
        msg = f"Gem Boost removed from {n} material(s)"
        lines = apply_state(context)
        if lines:
            msg += ". " + " ".join(l.strip() for l in lines)
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class AOTUNER_OT_gem_reset(bpy.types.Operator):
    bl_idname = "aotuner.gem_reset"
    bl_label = "Use Gem Look"
    bl_description = "Make this stone follow the Gem Boost look again"
    bl_options = {"REGISTER", "UNDO"}
    material: StringProperty()

    def execute(self, context):
        m = bpy.data.materials.get(self.material)
        if m:
            m.ao_tuner.gem_follow = True
        return {"FINISHED"}


def _is_gem_obj(o):
    return any(sl.material and effective_cat(sl.material) == "GEM" for sl in getattr(o, "material_slots", ()))


def _is_metal_obj(o):
    return any(sl.material and effective_cat(sl.material) == "METAL" for sl in getattr(o, "material_slots", ()))


class AOTUNER_OT_gem_near(bpy.types.Operator):
    bl_idname = "aotuner.gem_near"
    bl_label = "Fix Metal Touching Stones"
    bl_description = ("Find metal (beads, prongs, settings) touching stones, including metal in the same "
                      "object as the stones, and lower the AO on the metal parts only")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        b = settings(context).boost
        for o in context.scene.objects:          # start clean so a re-run reflects the new distance
            if o.get(gem.NEAR_TAG):
                gem.set_near(o, None)
        near, npts = gem.metal_near_gems(context, b.near_margin, _is_gem_obj, _is_metal_obj)
        if not npts:
            self.report({"WARNING"}, "No stone geometry found (no Gems & Glass materials in the scene)")
            return {"CANCELLED"}
        apply_state(context)                     # make sure AO groups know which materials are metal
        near = [o for o in near if gem.set_near(o, b.near_ao)]
        names = ", ".join(o.name for o in near[:6]) + (" ..." if len(near) > 6 else "")
        self.report({"INFO"}, f"{len(near)} metal object(s) touch stones, AO x{b.near_ao:.2f}: {names}"
                    if near else "No metal objects touch stones at this distance")
        return {"FINISHED"}


class AOTUNER_OT_gem_near_clear(bpy.types.Operator):
    bl_idname = "aotuner.gem_near_clear"
    bl_label = "Clear"
    bl_description = "Put the AO of metal touching stones back to normal (x1)"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        n = 0
        for o in context.scene.objects:
            if o.get(gem.NEAR_TAG):
                gem.set_near(o, None)
                n += 1
        self.report({"INFO"}, f"Reset {n} object(s)")
        return {"FINISHED"}


class AOTUNER_OT_help(bpy.types.Operator):
    bl_idname = "aotuner.help"
    bl_label = "AO Tuner Help"
    bl_options = {"INTERNAL"}
    topic: StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        t = helptext.HELP.get(props.topic)
        return f"{t[0]}: click for an explanation" if t else "Help"

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=int(420 * context.preferences.system.ui_scale))

    def draw(self, context):
        title, ls = helptext.lines(self.topic)
        col = self.layout.column(align=True)
        col.label(text=title, icon="QUESTION")
        col.separator()
        for ln in ls:
            if ln:
                col.label(text=ln)
            else:
                col.separator(factor=0.6)

    def execute(self, context):
        return {"FINISHED"}


def help_btn(layout, topic):
    op = layout.operator("aotuner.help", text="", icon="QUESTION", emboss=False)
    op.topic = topic


def prow(layout, data, prop, topic, **kw):
    """A property with its ? button on the same line."""
    row = layout.row(align=True)
    row.prop(data, prop, **kw)
    help_btn(row, topic)
    return row


# --------------------------------------------------------------------- UI
def draw_values(layout, mat):
    n = core.first_node(mat)
    if n is None:
        return
    col = layout.column(align=True)
    for k in ("Strength", "Distance", "Contrast"):
        prow(col, n.inputs[k], "default_value", k.lower(), text=k)
    row = layout.row(align=True)
    row.prop(n.inputs["Tint"], "default_value", text="")
    row.prop(mat.ao_tuner, "only_local", toggle=True)
    help_btn(row, "only_local")


def draw_material(layout, mat, context, show_name=True):
    st = mat.ao_tuner
    key = effective_cat(mat)
    box = layout.box()
    row = box.row(align=True)
    if show_name:
        row.label(text=mat.name, icon="MATERIAL")
    row.prop(st, "category", text="")
    row.prop(st, "follow", text="", icon="LINKED" if st.follow else "UNLINKED")
    op = row.operator("aotuner.remove", text="", icon="X")
    op.scope, op.material = "MATERIAL", mat.name
    if st.follow:
        cat = getattr(settings(context), CAT_ATTR[key])
        box.label(text=f"Follows {CAT_LABEL[key]}  ·  {cat.strength:.2f} strength", icon="DECORATE_LINKED")
    else:
        draw_values(box, mat)
        op = box.operator("aotuner.reset", icon="LOOP_BACK")
        op.material = mat.name


class AOTUNER_PT_main(bpy.types.Panel):
    bl_label = "AO Tuner"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"

    def draw_header(self, context):
        self.layout.prop(settings(context), "enabled", text="")

    def draw_header_preset(self, context):
        help_btn(self.layout, "overview")

    def draw(self, context):
        s = settings(context)
        lay = self.layout
        lay.active = s.enabled
        prow(lay, s, "master", "master", slider=True)
        if s.debug:
            box = lay.box()
            box.alert = True
            box.label(text="AO MASK VIEW IS ON", icon="ERROR")
            box.label(text="AO materials show grey (white = open,")
            box.label(text="dark = occluded). Renders look like this too.")
            prow(box, s, "debug", "mask", text="Turn Off AO Mask", icon="HIDE_ON", toggle=True)
        else:
            prow(lay, s, "debug", "mask", icon="HIDE_OFF", toggle=True)
        col = lay.column(align=True)
        row = col.row(align=True)
        row.operator("aotuner.apply", text="Add to Selected", icon="ADD").scope = "SELECTED"
        row.operator("aotuner.apply", text="Add to Scene").scope = "SCENE"
        help_btn(row, "add")
        row = col.row(align=True)
        row.operator("aotuner.remove", text="Remove Selected", icon="REMOVE").scope = "SELECTED"
        row.operator("aotuner.remove", text="Remove All").scope = "SCENE"
        row.label(text="", icon="BLANK1")
        draw_active_material(lay, context)
        draw_scene_ao(lay.column(), context)


def draw_active_material(lay, context):
    """The material picked in the object's slot list: add / remove for just that one."""
    o = context.active_object
    m = o.active_material if o else None
    box = lay.box()
    row = box.row()
    row.label(text="Active Material", icon="MATERIAL")
    help_btn(row, "active")
    if m is None:
        box.label(text="Pick a material in the object's slot list")
        return
    box.label(text=f"{m.name}  ({CAT_LABEL[effective_cat(m)]})")
    if not core.editable(m):
        box.label(text="Linked from a library: read-only", icon="LIBRARY_DATA_DIRECT")
        return
    row = box.row(align=True)
    if core.is_tuned(m):
        op = row.operator("aotuner.remove", text="Remove AO", icon="REMOVE")
    else:
        op = row.operator("aotuner.apply", text="Add AO", icon="ADD")
    op.scope, op.material = "MATERIAL", m.name
    if effective_cat(m) == "GEM" or gem.is_boosted(m):
        if gem.is_boosted(m):
            op = row.operator("aotuner.gem_remove", text="Remove Boost", icon="REMOVE")
        else:
            op = row.operator("aotuner.gem_apply", text="Gem Boost", icon="SHADING_SOLID")
        op.scope, op.material = "MATERIAL", m.name
    if core.is_tuned(m):
        draw_material(box, m, context, show_name=False)


def draw_scene_ao(col, context):
    sc = context.scene
    saved = core.saved_scene_ao(sc)
    if core.scene_ao_on(sc) and sc.render.engine == "CYCLES" and scene_tuned(sc) and sc.ao_tuner.enabled:
        box = col.box()
        box.label(text="Cycles Fast GI is on again:", icon="ERROR")
        box.label(text="it adds one AO on top of every material")
        box.operator("aotuner.scene_ao_off", icon="CANCEL")
    elif saved is True:
        box = col.box()
        row = box.row()
        row.label(text="Scene AO turned off by AO Tuner", icon="INFO")
        help_btn(row, "scene_ao")
        box.label(text="One AO for all materials fights per-material AO.")
        box.label(text="Restored when AO Tuner is off or removed.")


class AOTUNER_PT_categories(bpy.types.Panel):
    bl_label = "Categories"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_main"

    def draw_header_preset(self, context):
        help_btn(self.layout, "categories")

    def draw(self, context):
        s = settings(context)
        tuned = scene_tuned(context.scene)
        row = self.layout.row(align=True)
        row.operator("aotuner.fit", icon="FULLSCREEN_ENTER")
        if s.model_size > 0:
            row.label(text=f"part {length_str(context, s.model_size)}")
        for key, label, _d, icon, _i in CATS:
            cat = getattr(s, CAT_ATTR[key])
            n = sum(1 for m in tuned if effective_cat(m) == key)
            box = self.layout.box()
            box.label(text=f"{label}  ({n})", icon=icon)
            col = box.column(align=True)
            prow(col, cat, "strength", "strength", slider=True)
            prow(col, cat, "distance", "distance")
            prow(col, cat, "contrast", "contrast")
            row = box.row(align=True)
            row.prop(cat, "tint", text="")
            help_btn(row, "tint")
            row.prop(cat, "only_local", toggle=True)
            help_btn(row, "only_local")


class AOTUNER_PT_materials(bpy.types.Panel):
    bl_label = "Materials"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_main"

    def draw_header_preset(self, context):
        help_btn(self.layout, "materials")

    def draw(self, context):
        s = settings(context)
        self.layout.prop(s, "selected_only")
        mats = scene_tuned(context.scene, s.selected_only, context)
        if not mats:
            self.layout.label(text="No materials with AO yet", icon="INFO")
        for m in sorted(mats, key=lambda m: (effective_cat(m), m.name)):
            draw_material(self.layout, m, context)


class AOTUNER_PT_object(bpy.types.Panel):
    bl_label = "Object"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_main"

    def draw_header_preset(self, context):
        help_btn(self.layout, "object")

    def draw(self, context):
        o = context.active_object
        if o is None:
            self.layout.label(text="No active object"); return
        self.layout.label(text=o.name, icon="OBJECT_DATA")
        row = self.layout.row(align=True)
        row.prop(o, "ao_tuner_mult", slider=True)
        row.operator("aotuner.copy_object", text="", icon="PASTEDOWN")
        help_btn(row, "object")


class AOTUNER_PT_render(bpy.types.Panel):
    bl_label = "Render"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header_preset(self, context):
        help_btn(self.layout, "render")

    def draw(self, context):
        sc = context.scene
        lay = self.layout
        lay.prop(settings(context), "samples")
        if sc.render.engine == "CYCLES":
            saved = core.saved_scene_ao(sc)
            if core.scene_ao_on(sc):
                lay.label(text="Scene AO (Fast GI) is on", icon="ERROR")
            elif saved is False:
                lay.label(text="Scene AO was already off", icon="CHECKMARK")
            else:
                lay.label(text="Scene AO off: AO Tuner is in control", icon="CHECKMARK")
        else:
            lay.label(text="EEVEE: AO is screen-space,", icon="INFO")
            lay.label(text="Only Local has no effect")


GEM_LABELS = {"Roughness": "Frost", "Iridescence": "AB Coating"}


def draw_gem_material(layout, mat, context, show_name=True):
    st = mat.ao_tuner
    box = layout.box()
    row = box.row(align=True)
    row.label(text=mat.name if show_name else "Gem Boost", icon="SHADING_SOLID")
    row.prop(st, "gem_follow", text="", icon="LINKED" if st.gem_follow else "UNLINKED")
    op = row.operator("aotuner.gem_remove", text="", icon="X")
    op.scope, op.material = "MATERIAL", mat.name
    if st.gem_follow:
        box.label(text="Follows the Gem Look", icon="DECORATE_LINKED")
        return
    n = gem.first_node(mat)
    col = box.column(align=True)
    for k in ("Fire", "Sparkle", "Iridescence", "IOR", "Abbe", "Roughness", "Blend"):
        col.prop(n.inputs[k], "default_value", text=GEM_LABELS.get(k, k))
    box.prop(n.inputs["Tint"], "default_value", text="Tint")
    box.operator("aotuner.gem_reset", icon="LOOP_BACK").material = mat.name


class AOTUNER_PT_gem(bpy.types.Panel):
    bl_label = "Gem Boost"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"

    def draw_header(self, context):
        self.layout.prop(settings(context).boost, "enabled", text="")

    def draw_header_preset(self, context):
        help_btn(self.layout, "gem")

    def draw(self, context):
        s = settings(context)
        lay = self.layout
        if not s.enabled:
            lay.label(text="AO Tuner is off, so Gem Boost is off too", icon="INFO")
        lay.active = s.enabled and s.boost.enabled
        n = len(scene_boosted(context.scene))
        lay.label(text=f"{n} gem material(s) boosted", icon="SHADING_SOLID")
        col = lay.column(align=True)
        row = col.row(align=True)
        row.operator("aotuner.gem_apply", text="Boost Selected", icon="ADD").scope = "SELECTED"
        row.operator("aotuner.gem_apply", text="Boost Scene").scope = "SCENE"
        row = col.row(align=True)
        row.operator("aotuner.gem_remove", text="Remove Selected", icon="REMOVE").scope = "SELECTED"
        row.operator("aotuner.gem_remove", text="Remove All").scope = "SCENE"


class AOTUNER_PT_gem_look(bpy.types.Panel):
    bl_label = "Gem Look"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_gem"

    def draw_header_preset(self, context):
        help_btn(self.layout, "gem_look")

    def draw(self, context):
        b = settings(context).boost
        lay = self.layout
        prow(lay, b, "preset", "gem_preset")
        col = lay.column(align=True)
        prow(col, b, "fire", "gem_fire", slider=True)
        prow(col, b, "sparkle", "gem_sparkle", slider=True)
        prow(col, b, "iridescence", "gem_ab")
        col = lay.column(align=True)
        prow(col, b, "ior", "gem_ior")
        prow(col, b, "abbe", "gem_ior")
        prow(col, b, "roughness", "gem_frost", slider=True)
        prow(lay, b, "tint", "gem_tint_blend")
        prow(lay, b, "blend", "gem_tint_blend", slider=True)


class AOTUNER_PT_gem_materials(bpy.types.Panel):
    bl_label = "Stones"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_gem"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header_preset(self, context):
        help_btn(self.layout, "gem_stones")

    def draw(self, context):
        mats = scene_boosted(context.scene)
        if not mats:
            self.layout.label(text="No boosted stones yet", icon="INFO")
        for m in sorted(mats, key=lambda m: m.name):
            draw_gem_material(self.layout, m, context)


class AOTUNER_PT_gem_render(bpy.types.Panel):
    bl_label = "Render Settings"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_gem"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(settings(context).boost, "render_boost", text="")

    def draw_header_preset(self, context):
        help_btn(self.layout, "gem_render")

    def draw(self, context):
        b = settings(context).boost
        lay = self.layout
        lay.active = b.render_boost
        col = lay.column(align=True)
        for k in ("glossy_bounces", "transmission_bounces", "clamp_indirect", "filter_glossy"):
            prow(col, b, k, "gem_render")
        prow(lay, b, "caustics", "gem_render")
        if context.scene.render.engine != "CYCLES":
            lay.label(text="These are Cycles settings. In EEVEE,", icon="INFO")
            lay.label(text="Fire and caustics don't render.")
        saved = context.scene.get(gem.RENDER_SAVE)
        if saved is not None:
            box = lay.box()
            box.label(text="Your own values are saved:", icon="INFO")
            box.label(text=f"glossy {int(saved['glossy_bounces'])}, transm. {int(saved['transmission_bounces'])}, "
                           f"clamp {saved['sample_clamp_indirect']:g}, filter {saved['blur_glossy']:g}")
            box.label(text="They come back when Gem Boost is off.")


class AOTUNER_PT_gem_near(bpy.types.Panel):
    bl_label = "Metal Touching Stones"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_gem"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header_preset(self, context):
        help_btn(self.layout, "gem_near")

    def draw(self, context):
        b = settings(context).boost
        lay = self.layout
        col = lay.column(align=True)
        col.label(text="Stones let light through, so beads and")
        col.label(text="settings touching them shouldn't go dark.")
        col.label(text="Only metal parts change, stones keep their AO.")
        prow(lay, b, "near_margin", "gem_near")
        prow(lay, b, "near_ao", "gem_near", slider=True)
        row = lay.row(align=True)
        row.operator("aotuner.gem_near", icon="VIEWZOOM")
        row.operator("aotuner.gem_near_clear", text="", icon="X")
        tagged = [o.name for o in context.scene.objects if o.get(gem.NEAR_TAG)]
        if tagged:
            lay.label(text=f"{len(tagged)} object(s) adjusted", icon="CHECKMARK")


class AOTUNER_PT_material_props(bpy.types.Panel):
    bl_label = "AO Tuner"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "material"

    def draw_header_preset(self, context):
        help_btn(self.layout, "overview")

    @classmethod
    def poll(cls, context):
        return context.material is not None

    def draw(self, context):
        m = context.material
        if core.is_tuned(m):
            draw_material(self.layout, m, context, show_name=False)
        else:
            row = self.layout.row(align=True)
            row.prop(m.ao_tuner, "category", text="")
            row.label(text=f"= {CAT_LABEL[effective_cat(m)]}")
            op = row.operator("aotuner.apply", text="Add AO", icon="ADD")
            op.scope, op.material = "MATERIAL", m.name
        if gem.is_boosted(m):
            draw_gem_material(self.layout, m, context, show_name=False)
        elif effective_cat(m) == "GEM":
            op = self.layout.operator("aotuner.gem_apply", text="Add Gem Boost", icon="SHADING_SOLID")
            op.scope, op.material = "MATERIAL", m.name


classes = (CatMetal, CatGem, CatOther, AOTUNER_PG_boost, AOTUNER_PG_scene, AOTUNER_PG_material,
           AOTUNER_OT_apply, AOTUNER_OT_remove, AOTUNER_OT_reset, AOTUNER_OT_copy_object,
           AOTUNER_OT_scene_ao_off, AOTUNER_OT_fit, AOTUNER_OT_help, AOTUNER_OT_gem_apply, AOTUNER_OT_gem_remove, AOTUNER_OT_gem_reset,
           AOTUNER_OT_gem_near, AOTUNER_OT_gem_near_clear,
           AOTUNER_PT_main, AOTUNER_PT_categories, AOTUNER_PT_materials, AOTUNER_PT_object,
           AOTUNER_PT_render, AOTUNER_PT_gem, AOTUNER_PT_gem_look, AOTUNER_PT_gem_materials,
           AOTUNER_PT_gem_render, AOTUNER_PT_gem_near, AOTUNER_PT_material_props)


@bpy.app.handlers.persistent
def _on_load(_dummy):
    """Files saved with an older AO Tuner get their node groups upgraded on open,
    keeping every material's values and wiring."""
    try:
        core.upgrade_groups()
        gem.upgrade_group()
        for sc in bpy.data.scenes:             # the AO mask is a tuning aid: never open a file in it
            if getattr(sc, "ao_tuner", None) and sc.ao_tuner.debug:
                sc.ao_tuner["debug"] = False
                core.sync_scene(sc, sc.ao_tuner.enabled, sc.ao_tuner.master, False)
    except Exception as e:                     # never block opening a file
        print("AO Tuner: upgrade on load skipped:", e)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    global _overlay
    if not bpy.app.background:
        _overlay = bpy.types.SpaceView3D.draw_handler_add(_draw_overlay, (), "WINDOW", "POST_PIXEL")
    bpy.types.Scene.ao_tuner = PointerProperty(type=AOTUNER_PG_scene)
    bpy.types.Material.ao_tuner = PointerProperty(type=AOTUNER_PG_material)
    bpy.types.Object.ao_tuner_mult = FloatProperty(
        name="AO Multiplier", min=0, max=5, soft_max=2, get=_get_obj, set=_set_obj,
        description="Scales AO on this object only, even when it shares materials. 0 = no AO, 1 = normal")


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    global _overlay
    if _overlay is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_overlay, "WINDOW")
        _overlay = None
    del bpy.types.Object.ao_tuner_mult
    del bpy.types.Material.ao_tuner
    del bpy.types.Scene.ao_tuner
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
