"""Beginner help shown by the ? buttons. Each topic: (title, paragraphs).
Plain language, what it does, when to use it, a typical value."""
import textwrap

HELP = {
    # ------------------------------------------------------------------ AO Tuner
    "overview": ("AO Tuner: what it does", [
        "AO (ambient occlusion) is the soft darkening where surfaces meet: in grooves, between links, "
        "where a stone sits in its setting. It makes jewelry look solid and detailed.",
        "Blender normally gives every material the same AO. Metals need strong contact AO, but the same "
        "AO makes crystals look grey and dirty. AO Tuner gives every material its own AO.",
        "Quick start: select your model, click Add to Scene, then adjust the Metals and Gems & Glass "
        "sliders under Categories.",
        "Nothing inside your materials is changed. Turning AO Tuner off (checkbox in the panel header) "
        "puts everything back exactly as it was.",
    ]),
    "master": ("Master and on/off", [
        "Checkbox in the panel header: turns AO Tuner off or on. Off = every material, scene AO and render "
        "setting renders exactly as before you added it. Use it for quick before/after comparisons.",
        "Master: multiplies the AO strength of every material at once. 1 = as set, 0.5 = half, 2 = double.",
    ]),
    "mask": ("Show AO Mask", [
        "Shows only the AO as a black-and-white image: white = open, dark = occluded. Your materials are "
        "hidden while it is on, and renders look like this too.",
        "Use it to see exactly where AO lands while you move the sliders, then turn it off. A red banner "
        "appears in the viewport as a reminder, and it is always off when a file opens.",
    ]),
    "add": ("Adding and removing AO", [
        "Add to Selected: every material on the selected objects. Add to Scene: every material in the scene, "
        "including ones inside collection instances and Geometry Nodes.",
        "Remove Selected / Remove All: take AO off and restore the materials exactly as they were.",
        "For just one material, use the Active Material box (below) or Properties > Material > AO Tuner.",
    ]),
    "active": ("Active Material", [
        "The material picked in the object's material slot list (Properties > Material). Add or remove AO, "
        "or Gem Boost, for just that one material.",
        "To work on another material: click the object, pick the material in the slot list, and this box "
        "follows.",
    ]),
    "scene_ao": ("Scene AO turned off", [
        "Cycles Fast GI adds one AO to every material. That would fight per-material AO, so AO Tuner turns "
        "it off while it is active.",
        "Your setting is saved and comes back when AO Tuner is turned off or removed.",
    ]),
    "categories": ("Categories", [
        "Every material is sorted into one of three groups, and each group has its own AO settings:",
        "Metals: gold, silver, copper, anything metallic. Gems & Glass: crystals, diamonds, glass, anything "
        "transparent. Other: everything else, such as cord, leather, plastic and packaging.",
        "Moving a slider here changes every material in that group, except materials you have unlinked in "
        "the Materials list. The number in brackets is how many materials are in the group.",
        "Fit to Model: measures your model and sets every Distance to suit its size. It runs by itself the "
        "first time; use it again after scaling the model.",
    ]),
    "strength": ("Strength", [
        "How dark the occluded areas get. 0 = no AO on this material, 1 = full, up to 2 for extra depth.",
        "Typical: metals 0.6 to 1.0, gems 0.1 to 0.3, other 0.3 to 0.6.",
    ]),
    "distance": ("Distance", [
        "How far away another surface can be and still darken this one. Real-world size.",
        "Small (0.2 to 0.5 mm): AO only in tight crevices and contact points. Large (1 to 3 mm): soft, wide "
        "shading. 0 = no AO at all.",
        "For jewelry at real scale, about 1/6 of a bead or link size works well. Fit to Model sets this for you.",
    ]),
    "contrast": ("Contrast", [
        "Shapes the AO falloff. 1 = natural. Above 1 keeps the darkening tight in the deepest corners and "
        "leaves the rest clean. Below 1 spreads it wider and softer.",
        "Gems look best around 1.5 to 4, metals around 1.",
    ]),
    "tint": ("Tint (colour box)", [
        "The colour the occluded areas fade towards. Black = plain darkening (usual).",
        "A warm brown on gold or a cool grey on silver can look richer than pure black.",
    ]),
    "only_local": ("Only Local", [
        "Decides which objects may darken this material.",
        "Off: any nearby object can, for example the setting darkens a stone, or the bracelet darkens the floor.",
        "On: only the object itself, through its own grooves and holes. Neighbours are ignored.",
        "Gems use it by default so metal settings don't make crystals look dirty. Cycles only.",
        "Note: 'itself' means the whole object. If stones and metal are in one object, use Gem Boost > "
        "Metal Touching Stones for the metal.",
    ]),
    "materials": ("Materials list", [
        "Every material that has AO. The dropdown shows its category; change it if a material was sorted "
        "wrong (Auto = detected from the shader).",
        "Chain icon: linked = the material uses its category's sliders. Click to unlink and give this one "
        "material its own Strength, Distance, Contrast, Tint and Only Local.",
        "Use Category Settings links it back. X removes AO from that material.",
    ]),
    "object": ("Object AO Multiplier", [
        "Scales AO on the active object only, even when it shares materials with other objects.",
        "0 = no AO on this object, 1 = normal, 2 = double. Example: keep the clasp clean while the links keep "
        "full AO, even though both use the same gold.",
        "The paste button copies the value to every selected object.",
    ]),
    "render": ("Render", [
        "AO Samples: how many AO rays Cycles traces per sample. Raise it (32 to 64) if the AO looks grainy; "
        "higher is slower.",
        "Also shows whether scene AO (Cycles Fast GI) is off. In EEVEE the AO is screen-space and Only Local "
        "has no effect.",
    ]),
    # ------------------------------------------------------------------ Gem Boost
    "gem": ("Gem Boost: what it does", [
        "Makes crystals and diamonds sparkle: rainbow fire on every internal bounce, extra facet highlights, "
        "an optional AB rainbow coating, and render settings that stop sparkle being cut off.",
        "Boost Selected / Boost Scene: adds it to Gems & Glass materials. Your own gem shader is kept; Blend "
        "mixes between it and the Gem Boost look.",
        "The checkbox in the header turns Gem Boost off and restores the stones and render settings exactly.",
    ]),
    "gem_look": ("Gem Look", [
        "Stone: preset that sets the real IOR and Abbe for diamond, cubic zirconia, crystal glass, sapphire, "
        "quartz or plain glass. Editing IOR or Abbe switches it to Custom.",
        "Fire: rainbow colour split. 0 = none, 1 = physically correct, 2 to 3 = extra punch.",
        "Sparkle: extra mirror highlights on the facets. 0.1 to 0.3 adds life; too high looks fake.",
        "AB Coating: rainbow oil-slick sheen like Aurora Borealis crystals. 0 = off, try 300 to 500.",
        "IOR: how strongly light bends. Higher = more internal reflection and brilliance (diamond 2.42, "
        "glass 1.5). Abbe: lower = stronger colour split.",
        "Frost: surface roughness. Keep near 0 for crisp sparkle; raise it for frosted or milky stones.",
        "Tint: stone colour (white = clear). Blend: 1 = full Gem Boost look, 0 = your original gem shader.",
    ]),
    "gem_fire": ("Fire", [
        "The rainbow flashes inside a cut stone. 0 = none, 1 = physically correct for the stone type, "
        "2 to 3 = exaggerated for product shots. Cycles only.",
    ]),
    "gem_ab": ("AB Coating", [
        "A thin rainbow film on the surface, like Aurora Borealis coated crystals. Value is the film "
        "thickness in nanometres: 0 = off, 250 to 600 = visible rainbow sheen, colours shift as you change it.",
    ]),
    "gem_preset": ("Stone preset", [
        "Sets the real optical values of the stone: Diamond (IOR 2.42), Cubic Zirconia (2.17), Crystal "
        "Glass (1.56), Sapphire / Ruby (1.77), Quartz (1.54), Plain Glass (1.50).",
        "Pick the closest match, then fine-tune Fire and Sparkle by eye. Editing IOR or Abbe switches to Custom.",
    ]),
    "gem_sparkle": ("Sparkle", [
        "Adds extra mirror highlights on the facets, on top of the real reflections. An artistic boost for "
        "product shots.",
        "0 = off, 0.1 to 0.3 = livelier stones. Too high makes stones look like chrome.",
    ]),
    "gem_ior": ("IOR and Abbe", [
        "IOR (index of refraction): how strongly the stone bends light. Higher = more light trapped and "
        "reflected inside = more brilliance. Diamond 2.42, crystal glass 1.56, glass 1.5.",
        "Abbe number: how much the stone splits light into colours. Lower = stronger rainbow fire. "
        "Diamond 55, cubic zirconia 33.",
    ]),
    "gem_frost": ("Frost", [
        "Surface roughness of the stone. 0 = perfectly polished, crisp sparkle. Raise it for frosted, "
        "milky or sandblasted stones.",
    ]),
    "gem_tint_blend": ("Tint and Blend", [
        "Tint: the stone's colour. White = clear crystal; pick a colour for coloured stones.",
        "Blend: 1 = full Gem Boost look, 0 = your original gem shader, in between mixes the two. Useful if "
        "your shader has textures or colours you want to keep.",
    ]),
    "gem_stones": ("Stones", [
        "Every boosted gem material. Linked (chain icon) = uses the Gem Look sliders. Unlink one to give it "
        "its own Fire, Sparkle, colour and so on, for example a blue stone among clear ones.",
        "X removes Gem Boost from that material.",
    ]),
    "gem_render": ("Gem Render Settings", [
        "Cycles settings that decide how much sparkle survives. Your own values are saved and come back "
        "when Gem Boost is off.",
        "Glossy Bounces: reflections inside the stone. Too low and inner facets go dark grey. 16 or more.",
        "Transmission Bounces: light passing through stones. 16 or more.",
        "Clamp Indirect: limits bright light paths. Sparkle is made of bright paths, so 0 (off) is best; "
        "raise it only to fight fireflies.",
        "Filter Glossy: blurs tiny highlights to cut noise. Lower = crisper sparkle, more noise. 0 to 0.2.",
        "Caustics: light focused through stones onto metal and each other. Keep on for jewelry.",
        "Sparkle means more noise: use more samples or the denoiser.",
    ]),
    "gem_near": ("Metal Touching Stones", [
        "Stones let light through, so beads, prongs and settings touching them should not get dark AO "
        "from them the way they would from solid metal.",
        "Fix Metal Touching Stones finds metal within Touch Distance of any stone, including metal inside "
        "the same object as the stones, and lowers AO on the metal parts only. Stones keep their own AO.",
        "AO on That Metal: 0 = no AO on that metal, 1 = normal. Changes apply live. X resets it.",
    ]),
}


def lines(topic, width=62):
    title, paras = HELP[topic]
    out = []
    for i, p in enumerate(paras):
        if i:
            out.append("")
        out += textwrap.wrap(p, width)
    return title, out
