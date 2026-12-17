"""Every ? button points at a help topic that exists and renders. Run: ./run_blender.sh tests/verify_help.py"""
import os, re, sys, importlib.util, bpy
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "extension")
spec = importlib.util.spec_from_file_location("aotuner", os.path.join(root, "__init__.py"),
                                              submodule_search_locations=[root])
at = importlib.util.module_from_spec(spec); sys.modules["aotuner"] = at; spec.loader.exec_module(at)
at.register()
from aotuner import help as h
src = open(os.path.join(root, "__init__.py"), encoding="utf-8").read()
used = set(re.findall(r'help_btn\([^,]+, "(\w+)"\)', src))
used |= set(re.findall(r'prow\([^,]+, [^,]+, (?:"\w+"|k), "(\w+)"', src))
used |= {k.lower() for k in ("Strength", "Distance", "Contrast")}
fails = [t for t in used if t not in h.HELP]
for t in h.HELP:
    title, ls = h.lines(t)
    if not title or not ls or max(len(l) for l in ls) > 62:
        fails.append("bad " + t)
panels = [c for c in at.classes if issubclass(c, bpy.types.Panel)]
no_help = [c.__name__ for c in panels if not hasattr(c, "draw_header_preset")]
print("topics used:", len(used), "defined:", len(h.HELP))
print("panels without ?:", no_help)
print("missing/bad:", fails)
print("description:", at.AOTUNER_OT_help.description(bpy.context, type("P", (), {"topic": "only_local"})()))
at.unregister()
print("RESULT", "OK" if not fails and not no_help else "FAIL")
