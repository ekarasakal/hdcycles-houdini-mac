"""Generate the Cycles Render Settings LOP HDA from Cycles' integrator sockets.

Run with hython:  build_hda.py <src/cycles> <output.hda>
"""
import json, os, re, sys
import hou

SRC, OUT = sys.argv[1], sys.argv[2]
text = open(os.path.join(SRC, "src/scene/integrator.cpp")).read()
body = text[text.index("NODE_DEFINE(Integrator)"):]
body = body[:body.index("return type;")]

SKIP = {
    "aa_samples": "set by cycles:samples",
    "use_sample_subset": "set by cycles:sample_offset",
    "sample_subset_offset": "set by cycles:sample_offset",
    "sample_subset_length": "set by cycles:sample_offset",
    "use_pixel_jitter": "internal",
    "use_custom_pixel_jitter_sample": "internal",
    "custom_pixel_jitter_sample": "internal",
}
CONSTS = {  # C++ defaults that are not literals
    "DENOISER_PASS_ALBEDO | DENOISER_PASS_NORMAL": 5,
    "FLT_MAX": 0.0,  # shown as 0 = unlimited
    "MAX_SAMPLES": 1 << 24,
}

enums = {}
for m in re.finditer(r'(\w+_enum)\.insert\(\s*"(\w+)",\s*(\w+)\)', body):
    enums.setdefault(m.group(1), []).append((m.group(2), m.group(3)))

PAT = re.compile(r'SOCKET_(INT|FLOAT|BOOLEAN|ENUM|FLOAT_ARRAY)\(\s*(\w+),\s*"([^"]*)",\s*(.*?)\);', re.S)
sockets = []
for m in PAT.finditer(body):
    kind, name, label, rest = m.groups()
    rest = " ".join(rest.split())
    if name in SKIP:
        continue
    item = {"name": name, "label": label, "kind": kind}
    if kind == "ENUM":
        enum_name, default = [x.strip() for x in rest.split(",")]
        item["menu"] = [tok for tok, _ in enums[enum_name]]
        item["default"] = next(tok for tok, const in enums[enum_name] if const == default)
    elif kind == "BOOLEAN":
        item["default"] = rest == "true"
    else:
        if rest in CONSTS:
            item["default"] = CONSTS[rest]
        else:
            item["default"] = int(rest) if kind == "INT" else float(rest.rstrip("f"))
    sockets.append(item)
S = {s["name"]: s for s in sockets}
S["denoiser_type"]["menu"] = [t for t in S["denoiser_type"]["menu"] if t in ("none", "openimagedenoise")]

TABS = {
    "Rendering": ["seed", "use_adaptive_sampling", "adaptive_threshold", "adaptive_min_samples",
                  "use_light_tree", "light_sampling_threshold", "sample_clamp_direct",
                  "sample_clamp_indirect", "filter_glossy", "caustics_reflective",
                  "caustics_refractive"],
    "Light Paths": ["min_bounce", "max_bounce", "max_diffuse_bounce", "max_glossy_bounce",
                    "max_transmission_bounce", "max_volume_bounce", "transparent_min_bounce",
                    "transparent_max_bounce", "direct_light_sampling_type", "ao_bounces",
                    "ao_factor", "ao_distance", "ao_additive_factor", "use_direct_light",
                    "use_indirect_light", "use_diffuse", "use_glossy", "use_transmission",
                    "use_emission"],
    "Volumes": ["volume_ray_marching", "volume_max_steps", "volume_step_rate"],
    "Path Guiding": [n for n in S if "guiding" in n],
    "Denoise": [n for n in S if n.startswith("denois") or n == "use_denoise"],
    "Advanced": ["sampling_pattern", "scrambling_distance"],
    "Motion Blur": ["motion_blur"],
}
placed = {n for names in TABS.values() for n in names}
TABS["Advanced"] += [n for n in S if n not in placed]  # anything new upstream lands here
missing = placed - set(S)
if missing:
    raise SystemExit("sockets gone upstream: %s" % sorted(missing))

DISABLE = {}
for n in ("adaptive_threshold", "adaptive_min_samples"):
    DISABLE[n] = "{ i_use_adaptive_sampling == 0 }"
for n in TABS["Denoise"]:
    if n != "use_denoise":
        DISABLE[n] = "{ i_use_denoise == 0 }"
for n in TABS["Path Guiding"]:
    if n != "use_guiding":
        DISABLE[n] = "{ i_use_guiding == 0 }"

specs = []


def parm(s):
    name = "i_" + s["name"]
    key = "cycles:integrator:" + s["name"]
    specs.append({"parm": name, "key": key, "kind": s["kind"], "default": s["default"],
                  "unlimited": s["name"] == "ao_distance"})
    if s["kind"] == "BOOLEAN":
        t = hou.ToggleParmTemplate(name, s["label"], s["default"])
    elif s["kind"] == "ENUM":
        t = hou.StringParmTemplate(name, s["label"], 1, (s["default"],), menu_items=s["menu"],
                                   menu_labels=[x.replace("_", " ").title() for x in s["menu"]])
    elif s["name"] == "denoiser_passes":
        # Stored as the parameter value: ordinals 0..7 match Albedo=1, Specular albedo=2, Normal=4.
        t = hou.MenuParmTemplate(name, s["label"], [str(i) for i in range(6)],
                                 ["None", "Albedo", "Specular Albedo", "Albedo + Specular Albedo",
                                  "Normal", "Albedo + Normal"], default_value=s["default"])
    elif s["kind"] == "INT":
        t = hou.IntParmTemplate(name, s["label"], 1, (s["default"],), min=0,
                                max=max(16, s["default"] * 2))
    else:
        t = hou.FloatParmTemplate(name, s["label"], 1, (s["default"],), min=0.0,
                                  max=max(1.0, s["default"] * 2), naming_scheme=hou.parmNamingScheme.Base1)
        if s["name"] == "ao_distance":
            t.setHelp("0 means unlimited")
    t.setHelp((t.help() + " " if t.help() else "") + key)
    if s["name"] in DISABLE:
        t.setConditional(hou.parmCondType.DisableWhen, DISABLE[s["name"]])
    return t


def special(t, key, kind, default):
    specs.append({"parm": t.name(), "key": key, "kind": kind, "default": default, "unlimited": False})
    t.setHelp(key)
    return t


group = hou.ParmTemplateGroup()
main = hou.FolderParmTemplate("folder_main", "Main", folder_type=hou.folderType.Simple)
main.addParmTemplate(hou.StringParmTemplate("primpath", "Render Settings Prim", 1, ("/Render/rendersettings",)))
device = special(hou.StringParmTemplate("device", "Device", 1, ("METAL",),
                                        menu_items=["CPU", "METAL", "default"],
                                        menu_labels=["CPU", "GPU (Metal)",
                                                     "Package default (env CYCLES_DEVICE)"]),
                 "cycles:device", "DEVICE", "METAL")
device.setHelp("cycles:device. Changing it restarts the render in the viewport.")
main.addParmTemplate(device)
main.addParmTemplate(hou.StringParmTemplate("camera", "Camera", 1, ("/cameras/camera1",)))
main.addParmTemplate(hou.IntParmTemplate("resolution", "Resolution", 2, (1280, 720), min=1))
main.addParmTemplate(hou.FloatParmTemplate("pixelaspect", "Pixel Aspect Ratio", 1, (1.0,), min=0.01, max=2.0))
main.addParmTemplate(hou.ToggleParmTemplate("setdefault", "Use as Stage Render Settings", True))
main.addParmTemplate(hou.ToggleParmTemplate("authorall", "Author All Settings", False))
group.append(main)

counts = {}


def film(kind, name, label, default, lo=0.0, hi=1.0, menu=None, when=None, text=""):
    key = "cycles:film:" + name
    if kind == "ENUM":
        t = hou.StringParmTemplate("f_" + name, label, 1, (default,), menu_items=[m[0] for m in menu],
                                   menu_labels=[m[1] for m in menu])
    elif kind == "BOOLEAN":
        t = hou.ToggleParmTemplate("f_" + name, label, default)
    else:
        t = hou.FloatParmTemplate("f_" + name, label, 1, (default,), min=lo, max=hi)
    special(t, key, kind, default)
    if text:
        t.setHelp(text + " " + key)
    if when:
        t.setConditional(hou.parmCondType.DisableWhen, when)
    return t


film_text = open(os.path.join(SRC, "src/scene/film.cpp")).read()
film_default = {m.group(1): m.group(2).strip() for m in re.finditer(
    r'SOCKET_FLOAT\((\w+), "[^"]*", ([-\d.]+)f\)', film_text)}
fd = lambda n: float(film_default[n])
if "filter_enum, FILTER_BOX)" not in film_text:
    raise SystemExit("default pixel filter changed upstream")
FILM = [
    film("FLOAT", "exposure", "Exposure", fd("exposure"), 0.0, 10.0,
         text="Multiplies the beauty and the light AOVs."),
    film("ENUM", "filter_type", "Pixel Filter", "box", menu=[
        ("box", "Box"), ("gaussian", "Gaussian"), ("blackman_harris", "Blackman-Harris")]),
    film("FLOAT", "filter_width", "Filter Width (pixels)", fd("filter_width"), 0.01, 10.0,
         text="Blender uses Blackman-Harris with 1.5."),
    film("BOOLEAN", "transparent", "Transparent Background", False,
         text="Dome lights are invisible and have zero alpha."),
    film("BOOLEAN", "transparent_glass", "Transparent Glass", False,
         text="Glass shows the transparent background.", when="{ f_transparent == 0 }"),
    film("FLOAT", "transparent_roughness_threshold", "Transparent Roughness Threshold", 0.0,
         when="{ f_transparent_glass == 0 }"),
    film("FLOAT", "mist_start", "Mist Start", fd("mist_start"), 0.0, 100.0),
    film("FLOAT", "mist_depth", "Mist Depth", fd("mist_depth"), 0.0, 1000.0),
    film("FLOAT", "mist_falloff", "Mist Falloff", fd("mist_falloff"), 0.0, 4.0,
         text="Exponent: 1 linear, 2 quadratic, 0.5 inverse quadratic."),
    film("FLOAT", "pass_alpha_threshold", "Data AOV Alpha Threshold", fd("pass_alpha_threshold"),
         text="Surfaces more transparent than this are left out of depth, normal and other data AOVs."),
]


def folder(name, extra=()):
    f = hou.FolderParmTemplate("folder_" + name.lower().replace(" ", "_").replace("/", "_"), name,
                               folder_type=hou.folderType.Tabs)
    for t in extra:
        f.addParmTemplate(t)
    for n in TABS.get(name, []):
        f.addParmTemplate(parm(S[n]))
    group.append(f)
    counts[name] = len(f.parmTemplates())


folder("Rendering", [
    special(hou.IntParmTemplate("samples", "Samples", 1, (1024,), min=1, max=4096), "cycles:samples", "INT", 1024),
    special(hou.FloatParmTemplate("time_limit", "Time Limit (seconds)", 1, (0.0,), min=0.0, max=600.0),
            "cycles:time_limit", "DOUBLE", 0.0),
])
folder("Light Paths")
folder("Film", FILM)
folder("Volumes")
folder("Path Guiding", [hou.LabelParmTemplate("guiding_note", "", column_labels=(
    "Path guiding is not compiled into this build; these settings have no effect.",))])
folder("Denoise")
steps_parm = special(hou.IntParmTemplate("motion_steps", "Motion Steps", 1, (3,), min=3, max=17),
                     "cycles:motion_steps", "INT", 3)
steps_parm.setHelp("cycles:motion_steps. Odd number of samples across the shutter.")
deform_parm = special(hou.ToggleParmTemplate("deformation_blur", "Deformation Blur", True),
                      "cycles:deformation_blur", "BOOLEAN", True)
for t in (steps_parm, deform_parm):
    t.setConditional(hou.parmCondType.DisableWhen, "{ i_motion_blur == 0 }")
folder("Motion Blur", [hou.LabelParmTemplate("shutter_note", "", column_labels=(
    "The shutter is set on the camera (shutter:open and shutter:close).",))])
fm = group.find("folder_motion_blur")
for t in (steps_parm, deform_parm):
    fm.addParmTemplate(t)
group.replace("folder_motion_blur", fm)
out = [hou.StringParmTemplate("picture", "Output Picture", 1, ("$HIP/render/$HIPNAME.$F4.exr",),
                              string_type=hou.stringParmType.FileReference)]
C3, F1, N3 = ("color3f", "float3"), ("float", "float"), ("vector3f", "float3")
GROUPS = [
    ("Beauty", [("color", "Beauty", "color4f", "color4f")]),
    ("Diffuse", [("diffuse_direct", "Direct", *C3), ("diffuse_indirect", "Indirect", *C3),
                 ("diffuse_color", "Color", *C3)]),
    ("Glossy", [("glossy_direct", "Direct", *C3), ("glossy_indirect", "Indirect", *C3),
                ("glossy_color", "Color", *C3)]),
    ("Transmission", [("transmission_direct", "Direct", *C3),
                      ("transmission_indirect", "Indirect", *C3),
                      ("transmission_color", "Color", *C3)]),
    ("Volume", [("volume_direct", "Direct", *C3), ("volume_indirect", "Indirect", *C3)]),
    ("Other Light", [("emission", "Emission", *C3), ("background", "Background", *C3),
                     ("ao", "Ambient Occlusion", *C3), ("shadow_catcher", "Shadow Catcher", *C3)]),
    ("Surface", [("albedo", "Albedo", *C3), ("normal", "Normal", "normal3f", "float3"),
                 ("denoising_normal", "Denoising Normal", "normal3f", "float3"),
                 ("roughness", "Roughness", *F1), ("uv", "UV", *N3)]),
    ("Depth and Motion", [("depth", "Depth", *F1), ("position", "Position", "point3f", "float3"),
                          ("mist", "Mist", *F1), ("motion", "Motion", "float4", "float4")]),
    ("Cryptomatte", [("CryptoObject", "Object", "color4f", "float4"),
                     ("CryptoMaterial", "Material", "color4f", "float4"),
                     ("CryptoAsset", "Asset", "color4f", "float4")]),
    ("IDs", [("primId", "Prim ID", "int", "int"), ("instanceId", "Instance ID", "int", "int")]),
]
AOVS = [a for _, aovs in GROUPS for a in aovs]
PRESETS = {
    "Beauty": ["color"],
    "Light": [a[0] for g, aovs in GROUPS for a in aovs
              if g in ("Beauty", "Diffuse", "Glossy", "Transmission", "Volume", "Other Light")
              and a[0] not in ("ao", "shadow_catcher")],
    "Data": ["color", "albedo", "normal", "depth", "position", "uv", "mist", "primId"],
    "All": [a[0] for a in AOVS if a[0] != "shadow_catcher" and not a[0].startswith("Crypto")],
    "None": [],
}
for preset, names in PRESETS.items():
    out.append(hou.ButtonParmTemplate(
        "preset_" + preset.lower(), preset, join_with_next=preset != "None",
        script_callback="hou.phm().preset(kwargs['node'], %r)" % preset,
        script_callback_language=hou.scriptLanguage.Python))
for gname, aovs in GROUPS:
    f = hou.FolderParmTemplate("aovs_" + gname.lower().replace(" ", "_"), gname,
                               folder_type=hou.folderType.Simple)
    for i, (name, label, dtype, fmt) in enumerate(aovs):
        t = hou.ToggleParmTemplate("aov_" + name, label, name == "color")
        t.setHelp("RenderVar sourceName: " + name)
        t.setJoinWithNext(i < len(aovs) - 1)
        f.addParmTemplate(t)
    out.append(f)
t = hou.StringParmTemplate("lightgroups", "Light Groups", 1, ("",))
t.setHelp("Space separated names. Each writes RenderVar lightgroup:<name>. Set the string attribute "
          "inputs:cycles:lightgroup on the lights.")
out.append(t)
t = special(hou.IntParmTemplate("cryptomatte_levels", "Cryptomatte Levels", 1, (6,), min=2, max=16),
            "cycles:film:cryptomatte_levels", "INT", 6)
t.setHelp("Number of ids per pixel. cycles:film:cryptomatte_levels")
out.append(t)
t = special(hou.ToggleParmTemplate("cryptomatte_instances", "Cryptomatte Per Instance", False),
            "cycles:cryptomatte_instances", "BOOLEAN", False)
t.setHelp("cycles:cryptomatte_instances. Each instance of a point instancer gets its own name in "
          "CryptoObject: the prototype's path and the instance index, /World/inst/proto[42] (the "
          "index of the instanceId AOV). Off: all instances of a prototype share its path. "
          "Restarts the viewport render.")
out.append(t)
folder("AOVs/Output", out)
viewport = [
    special(hou.IntParmTemplate("viewport_pixel_size", "Pixel Size", 1, (1,), menu_items=["0", "1", "2", "4"],
                                menu_labels=["Auto (2 on Retina)", "1", "2", "4"]),
            "cycles:viewport:pixel_size", "VPIXEL", 1),
    special(hou.ToggleParmTemplate("viewport_low_res_start", "Start at Low Resolution", True),
            "cycles:viewport:low_res_start", "BOOLEAN", True),
    special(hou.IntParmTemplate("viewport_samples", "Viewport Samples (0 = Samples)", 1, (0,), min=0, max=4096),
            "cycles:viewport:samples", "INT", 0),
    special(hou.IntParmTemplate("viewport_denoise", "Viewport Denoise", 1, (0,), menu_items=["0", "1", "2"],
                                menu_labels=["Same as Denoise tab", "Off", "On"]),
            "cycles:viewport:denoise", "INT", 0),
]
viewport[0].setHelp("cycles:viewport:pixel_size. Renders the viewport with pixels this many screen pixels "
                    "wide. Auto is 2 on Retina displays. Restarts the viewport render.")
viewport[1].setHelp("cycles:viewport:low_res_start. After each camera or scene change, show a coarse "
                    "image first. Restarts the viewport render.")
viewport[2].setHelp("cycles:viewport:samples. Samples in the viewport; 0 uses Samples.")
viewport[3].setHelp("cycles:viewport:denoise")
folder("Viewport", [hou.LabelParmTemplate("viewport_note", "", column_labels=(
    "Only the Solaris viewport uses these; husk renders ignore them.",))] + viewport)
curve_shape = special(hou.StringParmTemplate("curve_shape", "Curve Shape", 1, ("thick",),
                                             menu_items=["thick", "ribbon"],
                                             menu_labels=["Round Tubes (as Karma)", "Flat Ribbons"]),
                      "cycles:curve_shape", "ENUM", "thick")
curve_shape.setHelp("cycles:curve_shape. Shape of cubic curves: round tubes, or flat ribbons facing the "
                    "camera, which are cheaper for hair and fur. The constant primvar cycles:curve_shape "
                    "(thick or ribbon) overrides it for one object. Restarts the viewport render.")
overflow = special(hou.StringParmTemplate("light_linking_overflow", "Light Linking Overflow", 1, ("error",),
                                          menu_items=["error", "warn"],
                                          menu_labels=["Error (stop husk)", "Warn and render"]),
                   "cycles:light_linking_overflow", "ENUM", "error")
overflow.setHelp("cycles:light_linking_overflow. Cycles has 63 different combinations of light (and of "
                 "shadow) links. Beyond that, objects are lit by every light. Error: husk prints "
                 "'hdCycles ERROR' and exits with code 1 before rendering, so the farm fails the frame. "
                 "Warn: it prints the error and renders. The viewport always renders.")
folder("Advanced", [
    curve_shape,
    overflow,
    special(hou.IntParmTemplate("threads", "CPU Threads (0 = all)", 1, (0,), min=0, max=64), "cycles:threads", "INT", 0),
    special(hou.IntParmTemplate("sample_offset", "Sample Offset", 1, (0,), min=0, max=1024),
            "cycles:sample_offset", "INT", 0),
])

MODULE = '''
import json
import hou
from pxr import Gf, Sdf, Tf, Usd, UsdGeom, UsdRender

SPECS = json.loads(r"""%s""")
AOVS = json.loads(r"""%s""")
PRESETS = json.loads(r"""%s""")
TYPES = {"INT": Sdf.ValueTypeNames.Int, "FLOAT": Sdf.ValueTypeNames.Float,
         "BOOLEAN": Sdf.ValueTypeNames.Bool, "ENUM": Sdf.ValueTypeNames.Token,
         "DEVICE": Sdf.ValueTypeNames.Token, "DOUBLE": Sdf.ValueTypeNames.Double,
         "VPIXEL": Sdf.ValueTypeNames.Int}


def value(node, s):
    p = node.parm(s["parm"])
    k = s["kind"]
    if k in ("ENUM", "DEVICE"):
        return p.evalAsString()
    if k == "BOOLEAN":
        return bool(p.evalAsInt())
    if k == "VPIXEL":
        v = p.evalAsInt()
        if v == 0:  # Auto: the display's pixel ratio, 1 without a UI
            v = 1
            try:
                if hou.isUIAvailable():
                    v = 2 if hou.qt.mainWindow().devicePixelRatioF() >= 1.5 else 1
            except Exception:
                pass
        return v
    return p.evalAsInt() if k == "INT" else p.evalAsFloat()


def when(node, name):
    """Time to author an animated parameter at, so that frames stitched into one file keep their value."""
    parms = node.parmTuple(name)
    if parms is not None and any(p.isTimeDependent() for p in parms):
        return Usd.TimeCode(hou.frame())
    return Usd.TimeCode.Default()


def preset(node, name):
    for a in AOVS:
        node.parm("aov_" + a[0]).set(a[0] in PRESETS[name])


def cook(node, stage, layer=None):
    path = node.evalParm("primpath")
    settings = UsdRender.Settings.Define(stage, path)
    prim = settings.GetPrim()
    camera = node.evalParm("camera")
    if camera:
        settings.CreateCameraRel().SetTargets([camera])
    res = node.evalParmTuple("resolution")
    settings.CreateResolutionAttr(Gf.Vec2i(*res))
    settings.CreatePixelAspectRatioAttr(node.evalParm("pixelaspect"))
    every = node.evalParm("authorall")
    for s in SPECS:
        v = value(node, s)
        if s["kind"] == "DEVICE" and v == "default":
            continue
        if s["unlimited"] and v == 0.0:
            if not every:
                continue
            v = 3.4028234663852886e38
        if not every and s["kind"] != "DEVICE" and when(node, s["parm"]).IsDefault() and (v == s["default"] if not isinstance(v, float)
                          else abs(v - s["default"]) < 1e-7):
            continue
        prim.CreateAttribute(s["key"], TYPES[s["kind"]], True).Set(v, when(node, s["parm"]))

    base = path.rsplit("/", 1)[0] or ""
    enabled = [a for a in AOVS if node.evalParm("aov_" + a[0])]
    for group in dict.fromkeys(node.evalParm("lightgroups").split()):
        enabled.append(["lightgroup:" + group, group, "color3f", "float3"])
    product = UsdRender.Product.Define(stage, base + "/Products/cycles")
    product.CreateProductTypeAttr("raster")
    product.CreateProductNameAttr().Set(node.evalParm("picture"), when(node, "picture"))
    product.CreateResolutionAttr(Gf.Vec2i(*res))
    if camera:
        product.CreateCameraRel().SetTargets([camera])
    targets = []
    for name, label, dtype, fmt in enabled:
        var = UsdRender.Var.Define(stage, base + "/Products/Vars/" + Tf.MakeValidIdentifier(name))
        var.CreateDataTypeAttr(dtype)
        var.CreateSourceNameAttr(name)
        var.CreateSourceTypeAttr("raw")
        p = var.GetPrim()
        for attr in ("driver:parameters:aov:name", "driver:parameters:aov:husk:name"):
            p.CreateAttribute(attr, Sdf.ValueTypeNames.String, True).Set(name.replace(":", "_"))
        p.CreateAttribute("driver:parameters:aov:format", Sdf.ValueTypeNames.Token, True).Set(fmt)
        targets.append(var.GetPath())
    product.CreateOrderedVarsRel().SetTargets(targets)
    settings.CreateProductsRel().SetTargets([product.GetPath()])
''' % (json.dumps(specs), json.dumps(AOVS), json.dumps(PRESETS))

obj = hou.node("/stage")
sub = obj.createNode("subnet", "cycles_rendersettings")
py = sub.createNode("pythonscript", "author")
py.parm("python").set("node = hou.pwd()\nnode.parent().hdaModule().cook(node.parent(), node.editableStage())\n")
py.setInput(0, sub.indirectInputs()[0])
out_node = sub.node("output0") or sub.createNode("output", "output0")
cfg = sub.createNode("configurelayer", "stage_settings")
cfg.setInput(0, py)
cfg.parm("setrendersettings").setExpression('ch("../setdefault")')
cfg.parm("rendersettings").setExpression('chs("../primpath")')
out_node.setInput(0, cfg)
for c in sub.children():
    if c.type().name() == "output" and c != out_node:
        c.destroy()
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
hda = sub.createDigitalAsset("cycles_rendersettings", OUT, "Cycles Render Settings",
                             min_num_inputs=0, max_num_inputs=1)
d = hda.type().definition()
d.addSection("PythonModule", MODULE)
d.setExtraFileOption("PythonModule/IsPython", True)
d.setParmTemplateGroup(group)
d.addSection("Tools.shelf", '''<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument><tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
<toolMenuContext name="viewer"><contextNetType>LOP</contextNetType></toolMenuContext>
<toolMenuContext name="network"><contextOpType>$HDA_TABLE_AND_NAME</contextOpType></toolMenuContext>
<toolSubmenu>Cycles</toolSubmenu>
<script scriptType="python"><![CDATA[import loptoolutils
loptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script></tool></shelfDocument>''')
d.setMinNumInputs(0)
d.save(OUT, template_node=hda)
print("saved", OUT)
print("tabs", counts, "total settings", len(specs))
print("skipped", SKIP)
