"""AO Tuner - separate ambient occlusion for every material (metals vs gems & glass)."""
import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from . import core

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
    objs = context.selected_objects if (only_selected and context) else scene.objects
    return [m for m in core.materials_of(objs) if core.is_tuned(m)]


def push(mat, cat):
    """Copy a category's values onto one material."""
    mat.ao_tuner["_pushing"] = True
    try:
        mat.ao_tuner.only_local = cat.only_local
    finally:
        del mat.ao_tuner["_pushing"]
    core.set_values(mat, cat.strength, cat.distance, cat.contrast, cat.tint, cat.only_local)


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
    """Popup that stays readable (reports from property updates are invisible)."""
    def draw(menu, _context):
        for ln in lines:
            menu.layout.label(text=ln)
    if not bpy.app.background and getattr(context, "window", None) is not None:
        try:
            context.window_manager.popup_menu(draw, title=title, icon=icon)
        except Exception:
            pass
    print(f"AO Tuner: {title}: " + " ".join(lines))


def _enabled(self, context):
    """Off = every tuned material renders exactly as before and scene AO comes back."""
    sc = context.scene
    s = sc.ao_tuner
    mats = scene_tuned(sc)
    core.set_muted(mats, not s.enabled)
    _sync(self, context)
    if not mats:
        return
    if s.enabled:
        if core.take_over_scene_ao(sc):
            notify(context, "AO Tuner on: scene AO turned off",
                   [SCENE_AO_WHY + ".", "It comes back when you turn AO Tuner off or remove it."])
    else:
        if core.give_back_scene_ao(sc):
            notify(context, "AO Tuner off: everything restored",
                   ["Materials render exactly as before.", "Scene AO (Cycles Fast GI) is back on."])


def release_scene_if_unused(context):
    if not scene_tuned(context.scene):
        return core.give_back_scene_ao(context.scene)
    return False


def _samples(self, context):
    core.set_samples(context.scene.ao_tuner.samples)


# --------------------------------------------------------------------- properties
def make_category(key, strength, distance, contrast, local):
    def upd(self, context):
        push_category(context.scene, key)
    ann = {
        "strength": FloatProperty(name="Strength", default=strength, min=0, max=2, soft_max=1, update=upd,
                                  description="How dark occluded areas get. 0 = no AO"),
        "distance": FloatProperty(name="Distance", default=distance, min=0, soft_max=0.01, subtype="DISTANCE",
                                  precision=4, update=upd, description="How far away geometry still occludes"),
        "contrast": FloatProperty(name="Contrast", default=contrast, min=0.1, max=4, update=upd,
                                  description="Above 1 keeps AO tight in the deepest crevices, below 1 spreads it"),
        "tint": FloatVectorProperty(name="Tint", subtype="COLOR", size=3, min=0, max=1, default=(0, 0, 0),
                                    update=upd, description="Colour of the occlusion. Black = plain darkening"),
        "only_local": BoolProperty(name="Only Local", default=local, update=upd,
                                   description="Only the object itself occludes it, not neighbours "
                                               "(Cycles only). Stops prongs and settings darkening stones"),
    }
    return type(f"AOTUNER_PG_cat_{key.lower()}", (bpy.types.PropertyGroup,), {"__annotations__": ann})


# jewelry at real-world scale: metals get contact AO in links/settings, stones barely any
CatMetal = make_category("METAL", 0.8, 0.001, 1.0, False)
CatGem = make_category("GEM", 0.15, 0.0003, 1.5, True)
CatOther = make_category("OTHER", 0.5, 0.001, 1.0, False)


class AOTUNER_PG_scene(bpy.types.PropertyGroup):
    enabled: BoolProperty(name="Enabled", default=True, update=_enabled,
                          description="Off = every material renders exactly as before and scene AO "
                                      "comes back. On = AO Tuner takes over again")
    master: FloatProperty(name="Master", default=1.0, min=0, max=3, soft_max=2, update=_sync,
                          description="Multiplies every material's AO strength")
    debug: BoolProperty(name="Show AO Mask", default=False, update=_sync,
                        description="Render only the AO mask (white = open, black = occluded) to tune it")
    samples: IntProperty(name="AO Samples", default=16, min=1, max=128, update=_samples,
                         description="AO rays per shading sample in Cycles. Higher = less noise, slower")
    selected_only: BoolProperty(name="Selected Only", default=False,
                                description="List only materials of selected objects")
    metal: PointerProperty(type=CatMetal)
    gem: PointerProperty(type=CatGem)
    other: PointerProperty(type=CatOther)


def _mat_follow(self, context):
    mat = self.id_data
    if self.follow and core.is_tuned(mat):
        push(mat, getattr(context.scene.ao_tuner, CAT_ATTR[effective_cat(mat)]))


def _mat_local(self, context):
    if self.get("_pushing"):
        return
    core.set_values(self.id_data, local=self.only_local)


class AOTUNER_PG_material(bpy.types.PropertyGroup):
    category: EnumProperty(name="Category", update=_mat_follow,
                           items=(("AUTO", "Auto", "Detect from the shader (transmission = gem, metallic = metal)",
                                   "AUTO", 0),) + tuple((k, l, d, i, n + 1) for k, l, d, i, n in CATS))
    follow: BoolProperty(name="Follow Category", default=True, update=_mat_follow,
                         description="Use the category's settings. Off = this material keeps its own values")
    only_local: BoolProperty(name="Only Local", default=False, update=_mat_local,
                             description="Only the object itself occludes it, not neighbours (Cycles only)")


def _get_obj(self):
    return 1.0 + float(self.get(core.OBJ_PROP, 0.0))


def _set_obj(self, v):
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
    objs = context.selected_objects if scope == "SELECTED" else context.scene.objects
    return core.materials_of(objs)


class AOTUNER_OT_apply(bpy.types.Operator):
    bl_idname = "aotuner.apply"
    bl_label = "Add AO"
    bl_description = "Add per-material AO. Each material starts with its category's settings"
    bl_options = {"REGISTER", "UNDO"}
    scope: EnumProperty(items=SCOPE, default="SELECTED")
    material: StringProperty()

    def execute(self, context):
        s = settings(context)
        core.group(False, s.samples); core.group(True, s.samples)
        counts, skipped = {"METAL": 0, "GEM": 0, "OTHER": 0}, 0
        for m in _targets(context, self.scope, self.material):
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
            self.report({"WARNING"}, "Nothing new to add AO to")
            return {"FINISHED"}
        msg = (f"AO added to {n} material(s): {counts['METAL']} metal, {counts['GEM']} gem/glass, "
               f"{counts['OTHER']} other")
        if skipped:
            msg += f" ({skipped} linked/no-node material(s) skipped)"
        if s.enabled and core.take_over_scene_ao(context.scene):
            msg += (". Scene AO (Cycles Fast GI) turned OFF so it can't add one AO to every material."
                    " It comes back when AO Tuner is turned off or removed")
            notify(context, "Scene AO turned off",
                   [SCENE_AO_WHY + ".", "AO Tuner now controls AO per material.",
                    "It comes back when you turn AO Tuner off or remove it."])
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
        if release_scene_if_unused(context):
            msg += ". Scene AO (Cycles Fast GI) is back on"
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


# --------------------------------------------------------------------- UI
def draw_values(layout, mat):
    n = core.first_node(mat)
    if n is None:
        return
    col = layout.column(align=True)
    col.prop(n.inputs["Strength"], "default_value", text="Strength")
    col.prop(n.inputs["Distance"], "default_value", text="Distance")
    col.prop(n.inputs["Contrast"], "default_value", text="Contrast")
    row = layout.row(align=True)
    row.prop(n.inputs["Tint"], "default_value", text="")
    row.prop(mat.ao_tuner, "only_local", toggle=True)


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

    def draw(self, context):
        s = settings(context)
        lay = self.layout
        lay.active = s.enabled
        lay.prop(s, "master", slider=True)
        lay.prop(s, "debug", icon="HIDE_OFF", toggle=True)
        col = lay.column(align=True)
        row = col.row(align=True)
        row.operator("aotuner.apply", text="Add to Selected", icon="ADD").scope = "SELECTED"
        row.operator("aotuner.apply", text="Add to Scene").scope = "SCENE"
        row = col.row(align=True)
        row.operator("aotuner.remove", text="Remove Selected", icon="REMOVE").scope = "SELECTED"
        row.operator("aotuner.remove", text="Remove All").scope = "SCENE"
        draw_scene_ao(lay.column(), context)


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
        box.label(text="Scene AO turned off by AO Tuner", icon="INFO")
        box.label(text="One AO for all materials fights per-material AO.")
        box.label(text="Restored when AO Tuner is off or removed.")


class AOTUNER_PT_categories(bpy.types.Panel):
    bl_label = "Categories"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_main"

    def draw(self, context):
        s = settings(context)
        tuned = scene_tuned(context.scene)
        for key, label, _d, icon, _i in CATS:
            cat = getattr(s, CAT_ATTR[key])
            n = sum(1 for m in tuned if effective_cat(m) == key)
            box = self.layout.box()
            box.label(text=f"{label}  ({n})", icon=icon)
            col = box.column(align=True)
            col.prop(cat, "strength", slider=True)
            col.prop(cat, "distance")
            col.prop(cat, "contrast")
            row = box.row(align=True)
            row.prop(cat, "tint", text="")
            row.prop(cat, "only_local", toggle=True)


class AOTUNER_PT_materials(bpy.types.Panel):
    bl_label = "Materials"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_main"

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

    def draw(self, context):
        o = context.active_object
        if o is None:
            self.layout.label(text="No active object"); return
        self.layout.label(text=o.name, icon="OBJECT_DATA")
        row = self.layout.row(align=True)
        row.prop(o, "ao_tuner_mult", slider=True)
        row.operator("aotuner.copy_object", text="", icon="PASTEDOWN")


class AOTUNER_PT_render(bpy.types.Panel):
    bl_label = "Render"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AO Tuner"
    bl_parent_id = "AOTUNER_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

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


class AOTUNER_PT_material_props(bpy.types.Panel):
    bl_label = "AO Tuner"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "material"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return context.material is not None

    def draw(self, context):
        m = context.material
        if core.is_tuned(m):
            draw_material(self.layout, m, context, show_name=False)
        else:
            row = self.layout.row()
            row.label(text=f"Detected: {CAT_LABEL[effective_cat(m)]}")
            op = row.operator("aotuner.apply", text="Add AO", icon="ADD")
            op.scope, op.material = "MATERIAL", m.name


classes = (CatMetal, CatGem, CatOther, AOTUNER_PG_scene, AOTUNER_PG_material,
           AOTUNER_OT_apply, AOTUNER_OT_remove, AOTUNER_OT_reset, AOTUNER_OT_copy_object,
           AOTUNER_OT_scene_ao_off,
           AOTUNER_PT_main, AOTUNER_PT_categories, AOTUNER_PT_materials, AOTUNER_PT_object,
           AOTUNER_PT_render, AOTUNER_PT_material_props)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.ao_tuner = PointerProperty(type=AOTUNER_PG_scene)
    bpy.types.Material.ao_tuner = PointerProperty(type=AOTUNER_PG_material)
    bpy.types.Object.ao_tuner_mult = FloatProperty(
        name="AO Multiplier", min=0, max=5, soft_max=2, get=_get_obj, set=_set_obj,
        description="Scales AO on this object only, even when it shares materials. 0 = no AO, 1 = normal")


def unregister():
    del bpy.types.Object.ao_tuner_mult
    del bpy.types.Material.ao_tuner
    del bpy.types.Scene.ao_tuner
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
