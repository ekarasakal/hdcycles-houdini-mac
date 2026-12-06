"""Generate the Cycles Material, Object Properties and Light Properties LOPs.

Run with hython:  build_lops_hda.py <output.hda>
"""
import json, os, sys
import hou

OUT = sys.argv[1]

SHELF = '''<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument><tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
<toolMenuContext name="viewer"><contextNetType>LOP</contextNetType></toolMenuContext>
<toolMenuContext name="network"><contextOpType>$HDA_TABLE_AND_NAME</contextOpType></toolMenuContext>
<toolSubmenu>Cycles</toolSubmenu>
<script scriptType="python"><![CDATA[import loptoolutils
loptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script></tool></shelfDocument>'''


def template(kind, name, label, default, when=None, **kw):
    """kind: f float, c color, v vector, i int, t toggle, s string, file"""
    if kind == "f":
        p = hou.FloatParmTemplate(name, label, 1, (default,), min=kw.get("min", 0.0),
                                  max=kw.get("max", 1.0), min_is_strict=kw.get("strict", False))
    elif kind in "cv":
        p = hou.FloatParmTemplate(
            name, label, 3, default, min=0.0, max=1.0,
            look=hou.parmLook.ColorSquare if kind == "c" else hou.parmLook.Regular,
            naming_scheme=hou.parmNamingScheme.RGBA if kind == "c" else
            hou.parmNamingScheme.XYZW)
    elif kind == "i":
        p = hou.IntParmTemplate(name, label, 1, (default,), min=kw.get("min", 0), max=kw.get("max", 10))
    elif kind == "t":
        p = hou.ToggleParmTemplate(name, label, default)
    else:
        p = hou.StringParmTemplate(
            name, label, 1, (default,),
            string_type=hou.stringParmType.FileReference if kind == "file" else
            hou.stringParmType.Regular,
            file_type=hou.fileType.Image if kind == "file" else hou.fileType.Any)
        if "menu" in kw:
            p.setMenuItems(kw["menu"][0])
            p.setMenuLabels(kw["menu"][1])
            p.setMenuType(hou.menuType.Normal)
        if "tags" in kw:
            p.setTags(kw["tags"])
    if when:
        p.setConditional(hou.parmCondType.HideWhen, when)
    if "help" in kw:
        p.setHelp(kw["help"])
    return p


def build(name, label, templates, module, inputs):
    sub = hou.node("/stage").createNode("subnet", name)
    py = sub.createNode("pythonscript", "author")
    py.parm("python").set(
        "node = hou.pwd()\nnode.parent().hdaModule().cook(node.parent(), node.editableStage())\n")
    py.setInput(0, sub.indirectInputs()[0])
    out = sub.node("output0") or sub.createNode("output", "output0")
    out.setInput(0, py)
    for c in sub.children():
        if c.type().name() == "output" and c != out:
            c.destroy()
    hda = sub.createDigitalAsset(name, OUT, label, min_num_inputs=inputs, max_num_inputs=1)
    d = hda.type().definition()
    d.addSection("PythonModule", module)
    d.setExtraFileOption("PythonModule/IsPython", True)
    group = hou.ParmTemplateGroup()
    for t in templates:
        group.append(t)
    d.setParmTemplateGroup(group)
    d.addSection("Tools.shelf", SHELF)
    d.setMinNumInputs(inputs)
    d.save(OUT, template_node=hda)
    print("saved", name)


# ---------------------------------------------------------------- Cycles Material

# parm, label, kind, default, options
MATERIALS = {
    "principled": ("Principled BSDF", "principled_bsdf", "surface", "BSDF", [
        ("base_color", "Base Color", "c", (0.8, 0.8, 0.8), {}),
        ("metallic", "Metallic", "f", 0.0, {}),
        ("roughness", "Roughness", "f", 0.5, {}),
        ("ior", "IOR", "f", 1.5, {"min": 1.0, "max": 3.0}),
        ("alpha", "Alpha", "f", 1.0, {}),
        ("specular_ior_level", "Specular Level", "f", 0.5, {}),
        ("anisotropic", "Anisotropic", "f", 0.0, {}),
        ("transmission_weight", "Transmission", "f", 0.0, {}),
        ("subsurface_weight", "Subsurface", "f", 0.0, {}),
        ("subsurface_radius", "Subsurface Radius", "v", (1.0, 0.2, 0.1), {}),
        ("subsurface_scale", "Subsurface Scale", "f", 0.05, {}),
        ("coat_weight", "Coat", "f", 0.0, {}),
        ("coat_roughness", "Coat Roughness", "f", 0.03, {}),
        ("sheen_weight", "Sheen", "f", 0.0, {}),
        ("sheen_roughness", "Sheen Roughness", "f", 0.5, {}),
        ("thin_film_thickness", "Thin Film (nm)", "f", 0.0, {"max": 1000.0}),
        ("emission_color", "Emission Color", "c", (1.0, 1.0, 1.0), {}),
        ("emission_strength", "Emission Strength", "f", 0.0, {"max": 10.0}),
    ]),
    "glass": ("Glass BSDF", "glass_bsdf", "surface", "BSDF", [
        ("color", "Color", "c", (1.0, 1.0, 1.0), {}),
        ("roughness", "Roughness", "f", 0.0, {}),
        ("IOR", "IOR", "f", 1.5, {"min": 1.0, "max": 3.0}),
    ]),
    "emission": ("Emission", "emission", "surface", "Emission", [
        ("color", "Color", "c", (1.0, 1.0, 1.0), {}),
        ("strength", "Strength", "f", 1.0, {"max": 10.0}),
    ]),
    "volume": ("Principled Volume", "principled_volume", "volume", "Volume", [
        ("color", "Color", "c", (0.5, 0.5, 0.5), {}),
        ("density", "Density", "f", 1.0, {"max": 10.0}),
        ("density_attribute", "Density Field", "s", "density", {}),
        ("anisotropy", "Anisotropy", "f", 0.0, {"min": -1.0}),
        ("absorption_color", "Absorption Color", "c", (0.0, 0.0, 0.0), {}),
        ("emission_color", "Emission Color", "c", (1.0, 1.0, 1.0), {}),
        ("emission_strength", "Emission Strength", "f", 0.0, {"max": 10.0}),
        ("blackbody_intensity", "Blackbody Intensity", "f", 0.0, {}),
        ("blackbody_tint", "Blackbody Tint", "c", (1.0, 1.0, 1.0), {}),
        ("temperature", "Temperature Scale (K)", "f", 1000.0, {"max": 6500.0}),
        ("temperature_attribute", "Temperature Field", "s", "temperature", {}),
    ]),
}

keys = list(MATERIALS)
parms = [
    template("s", "primpath", "Material Path", "/materials/$OS"),
    template("s", "assign", "Assign To", "", tags={"script_action": "import loputils\nloputils.selectPrimsInParm(kwargs, True)",
                                                    "script_action_icon": "BUTTONS_reselect", "sidefx::usdpathtype": "primlist"},
             help="Primitives to bind the material to, optional."),
    template("s", "type", "Type", keys[0], menu=(keys, [MATERIALS[k][0] for k in keys])),
]
for key in keys:
    for pname, plabel, kind, default, opts in MATERIALS[key][4]:
        parms.append(template(kind, key[0:2] + "_" + pname.lower(), plabel, default,
                              "{ type != %s }" % key, **opts))
TEXTURES = [("tex_base_color", "Base Color Texture"), ("tex_roughness", "Roughness Texture"),
            ("tex_metallic", "Metallic Texture"), ("tex_normal", "Normal Map"),
            ("tex_alpha", "Alpha Texture")]
for pname, plabel in TEXTURES:
    parms.append(template("file", pname, plabel, "", "{ type != principled }",
                          help="Uses st, UDIM as <UDIM>."))
parms.append(template("s", "vo_flame", "Emission Field", "", "{ type != volume }",
                      help="Field that multiplies the emission strength, for example flame."))

MODULE = '''
import hou
from pxr import Sdf, UsdShade, Gf

MATERIALS = %s
TYPES = {"f": Sdf.ValueTypeNames.Float, "c": Sdf.ValueTypeNames.Color3f,
         "v": Sdf.ValueTypeNames.Vector3f, "s": Sdf.ValueTypeNames.String}


def cook(node, stage):
    path = node.evalParm("primpath")
    key = node.evalParm("type")
    label, cycles_type, terminal, output, parms = MATERIALS[key]
    material = UsdShade.Material.Define(stage, path)

    def shader(name, kind):
        s = UsdShade.Shader.Define(stage, path + "/" + name)
        s.CreateIdAttr("cycles_" + kind)
        return s

    main = shader(key, cycles_type)
    for name, plabel, kind, default, opts in parms:
        parm = key[0:2] + "_" + name.lower()
        v = node.evalParm(parm) if kind in "fs" else Gf.Vec3f(*node.evalParmTuple(parm))
        main.CreateInput(name, TYPES[kind]).Set(v)
    out = main.CreateOutput(output, Sdf.ValueTypeNames.Token)
    if terminal == "surface":
        material.CreateSurfaceOutput("cycles").ConnectToSource(out)
    else:
        material.CreateVolumeOutput("cycles").ConnectToSource(out)

    if key == "principled":
        def texture(parm, space):
            name = node.evalParm(parm)
            if not name:
                return None
            t = shader(parm, "image_texture")
            t.CreateInput("filename", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(name))
            t.GetInput("filename").GetAttr().SetColorSpace(space)
            return t
        for name, space in (("base_color", "sRGB"), ("roughness", "raw"), ("metallic", "raw"),
                            ("alpha", "raw")):
            t = texture("tex_" + name, space)
            if t:
                kind = Sdf.ValueTypeNames.Color3f if name == "base_color" else Sdf.ValueTypeNames.Float
                main.CreateInput(name, kind).ConnectToSource(
                    t.CreateOutput("color", Sdf.ValueTypeNames.Color3f))
        t = texture("tex_normal", "raw")
        if t:
            n = shader("normal_map", "normal_map")
            n.CreateInput("color", Sdf.ValueTypeNames.Color3f).ConnectToSource(
                t.CreateOutput("color", Sdf.ValueTypeNames.Color3f))
            main.CreateInput("normal", Sdf.ValueTypeNames.Normal3f).ConnectToSource(
                n.CreateOutput("normal", Sdf.ValueTypeNames.Normal3f))
    elif key == "volume" and node.evalParm("vo_flame"):
        a = shader("emission_field", "attribute")
        a.CreateInput("attribute", Sdf.ValueTypeNames.String).Set(node.evalParm("vo_flame"))
        m = shader("emission_scale", "math")
        m.CreateInput("math_type", Sdf.ValueTypeNames.String).Set("multiply")
        m.CreateInput("value1", Sdf.ValueTypeNames.Float).ConnectToSource(
            a.CreateOutput("fac", Sdf.ValueTypeNames.Float))
        m.CreateInput("value2", Sdf.ValueTypeNames.Float).Set(node.evalParm("vo_emission_strength"))
        main.CreateInput("emission_strength", Sdf.ValueTypeNames.Float).ConnectToSource(
            m.CreateOutput("value", Sdf.ValueTypeNames.Float))

    pattern = node.evalParm("assign").strip()
    if pattern:
        rule = hou.LopSelectionRule(pattern)
        for p in rule.expandedPaths(stage=stage):
            prim = stage.GetPrimAtPath(p)
            UsdShade.MaterialBindingAPI.Apply(prim).Bind(material)
''' % json.dumps(MATERIALS)

os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
build("cycles_material", "Cycles Material", parms, MODULE, 0)


# ---------------------------------------------------------------- Object and light properties

# name, label, kind, default, options
RAYS = [("visible_" + n, l, "t", True, {}) for n, l in (
    ("camera", "Camera"), ("diffuse", "Diffuse"), ("glossy", "Glossy"),
    ("transmission", "Transmission"), ("volume_scatter", "Volume Scatter"))]
OBJECT = [
    ("Ray Visibility", RAYS + [("visible_shadow", "Shadow", "t", True, {})]),
    ("Compositing", [
        ("holdout", "Holdout", "t", False, {"help": "Cuts a hole with zero alpha."}),
        ("shadow_catcher", "Shadow Catcher", "t", False,
         {"help": "Only shows the shadows and reflections it receives. Without a shadow_catcher AOV "
                  "the shadow goes into the beauty alpha."}),
        ("lightgroup", "Light Group", "s", "", {"help": "Light group of an emissive object."}),
        ("asset_name", "Asset Name", "s", "", {"help": "Asset name, for Cryptomatte."})]),
    ("Shading", [
        ("shadow_terminator_geometry_offset", "Shadow Terminator Geometry Offset", "f", 0.1, {}),
        ("shadow_terminator_shading_offset", "Shadow Terminator Shading Offset", "f", 0.0, {}),
        ("ao_distance", "Fast GI AO Distance", "f", 0.0,
         {"max": 10.0, "help": "Overrides the render settings' AO bounce distance."}),
        ("caustics_caster", "Cast Shadow Caustics", "t", False,
         {"help": "Needs a light with Shadow Caustics on and a receiver."}),
        ("caustics_receiver", "Receive Shadow Caustics", "t", False, {})]),
]
LIGHT = [
    ("Light", [
        ("lightgroup", "Light Group", "s", "", {}),
        ("shadow", "Cast Shadow", "t", True, {"attr": "inputs:shadow:enable"}),
        ("use_mis", "Multiple Importance", "t", True, {}),
        ("max_bounces", "Max Bounces", "i", 1024, {"max": 1024}),
        ("use_caustics", "Shadow Caustics", "t", False, {})]),
    ("Ray Visibility", [(n, l, k, d, dict(o)) for n, l, k, d, o in RAYS]),
    ("Rect and Disk", [
        ("spread", "Spread", "f", 180.0, {"max": 180.0, "help": "Degrees."}),
        ("portal", "Portal", "t", False, {"help": "Guides dome light sampling, emits nothing."})]),
]
# The camera sees domes by default and no other lights, so this one has three states
LIGHT[1][1][0] = ("visible_camera", "Camera", "s", "default",
                  {"menu": (["default", "on", "off"], ["Default (domes only)", "Visible", "Hidden"])})

PROPERTIES_MODULE = '''
import hou
from pxr import Sdf, UsdGeom, UsdLux

IS_LIGHT = %s
PROPERTIES = %s
TYPES = {"t": Sdf.ValueTypeNames.Bool, "f": Sdf.ValueTypeNames.Float,
         "i": Sdf.ValueTypeNames.Int, "s": Sdf.ValueTypeNames.String}


def cook(node, stage):
    pattern = node.evalParm("primpattern").strip()
    if not pattern:
        return
    everything = node.evalParm("author_all")
    values = []
    for title, properties in PROPERTIES:
        for name, label, kind, default, opts in properties:
            value = node.evalParm("p_" + name)
            if kind == "t":
                value = bool(value)
            if "menu" in opts:
                if value == "default":
                    continue
                kind, value = "t", value == "on"
            elif not everything and value == default:
                continue
            values.append((name, kind, value, opts.get("attr")))
    paths = hou.LopSelectionRule(pattern).expandedPaths(stage=stage)
    if not paths:
        raise hou.NodeWarning("No primitives match " + pattern)
    for path in paths:
        prim = stage.GetPrimAtPath(path)
        if IS_LIGHT and not prim.HasAPI(UsdLux.LightAPI):
            continue
        for name, kind, value, attr in values:
            if not IS_LIGHT:
                UsdGeom.PrimvarsAPI(prim).CreatePrimvar(
                    "cycles:object:" + name, TYPES[kind], UsdGeom.Tokens.constant).Set(value)
            elif attr:
                UsdLux.ShadowAPI.Apply(prim).CreateShadowEnableAttr().Set(value)
            else:
                prim.CreateAttribute("inputs:cycles:" + name, TYPES[kind]).Set(value)
'''


def build_properties(name, label, properties, is_light):
    parms = [
        template("s", "primpattern", "Primitives", "",
                 tags={"script_action": "import loputils\nloputils.selectPrimsInParm(kwargs, True)",
                       "script_action_icon": "BUTTONS_reselect", "sidefx::usdpathtype": "primlist"},
                 help="Lights." if is_light else
                 "Geometry or parents; parents pass the settings to everything below."),
        template("t", "author_all", "Author All", False,
                 help="Also author values equal to the defaults, for example to undo an inherited one."),
    ]
    for title, items in properties:
        folder = hou.FolderParmTemplate("f_" + title.lower().replace(" ", "_"), title,
                                        folder_type=hou.folderType.Simple)
        for pname, plabel, kind, default, opts in items:
            folder.addParmTemplate(template(kind, "p_" + pname, plabel, default, **opts))
        parms.append(folder)
    build(name, label, parms, PROPERTIES_MODULE % (is_light, repr(properties)), 1)


build_properties("cycles_objectproperties", "Cycles Object Properties", OBJECT, False)
build_properties("cycles_lightproperties", "Cycles Light Properties", LIGHT, True)
