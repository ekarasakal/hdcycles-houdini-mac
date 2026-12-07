"""Regression tests, see run_tests.sh."""
import argparse, json, os, subprocess, sys, time

import numpy as np
import OpenImageIO as oiio
import hou

HERE = os.path.dirname(os.path.abspath(__file__))
SCENES = os.path.join(HERE, "..", "test")
REFERENCE = os.path.join(HERE, "reference")
OBJ, LIGHT = "cycles_objectproperties", "cycles_lightproperties"

# name: scene, options. "settings" are parameters of the Cycles Render Settings LOP; "lops" are LOPs
# put before it: type, parameters.
CASES = {
    "shapes": ("all_shapes", {}),
    "implicit_closeup": ("implicit_closeup", {}),
    "smoke_mesh": ("smoke_mesh", {}),
    "interior": ("interior", {}),
    "preview_surface": ("preview_surface", {}),
    "materialx": ("materialx", {}),
    "karma_materials": ("karma_materials", {}),
    "karma_nodes": ("karma_nodes", {"tol": 2.0}),
    "curve_basis": ("curve_basis", {}),
    "light_linking": ("light_linking", {}),
    "instance_primvars": ("instance_primvars", {}),
    "cylinder_light": ("cylinder_light", {}),
    "material_parity": ("material_parity", {}),
    "texture_alpha": ("texture_alpha", {}),
    "normals": ("normals", {}),
    "volumes": ("volumes", {"tol": 2.0}),
    "volume_constant": ("volume_constant", {}),
    "curve_tubes": ("curve_tubes", {}),
    "curve_ribbon": ("curve_tubes", {"settings": {"curve_shape": "ribbon"}}),
    "specular_parity": ("specular_parity", {}),
    "motion": ("motion", {"settings": {"i_motion_blur": 1}}),
    "motion_off": ("motion", {}),
    "aovs": ("aovs", {"preset": "all", "settings": {"lightgroups": "key env"},
                      "pass_sum": True}),
    "denoise": ("aovs", {"settings": {"i_use_denoise": 1}, "tol": 2.0}),
    "lightgroups": ("properties", {"settings": {"lightgroups": "mesh key env"}, "sum_groups": True, "lops": [
        (OBJ, {"primpattern": "/World/geo/lamp", "p_lightgroup": "mesh"}),
        (LIGHT, {"primpattern": "/World/key", "p_lightgroup": "key"}),
        (LIGHT, {"primpattern": "/World/env", "p_lightgroup": "env"})]}),
    "holdout": ("properties", {"lops": [
        (OBJ, {"primpattern": "/World/geo/ball", "p_holdout": 1}),
        (OBJ, {"primpattern": "/World/geo/lamp", "p_visible_camera": 0})]}),
    "shadow_catcher": ("properties", {"settings": {"f_transparent": 1}, "lops": [
        (OBJ, {"primpattern": "/World/geo/floor", "p_shadow_catcher": 1})]}),
    "light_properties": ("properties", {"lops": [
        (LIGHT, {"primpattern": "/World/key", "p_shadow": 0, "p_visible_glossy": 0, "p_spread": 60}),
        (LIGHT, {"primpattern": "/World/env", "p_visible_camera": "off"})]}),
    "film": ("properties", {"settings": {
        "f_exposure": 1.5, "f_filter_type": "blackman_harris", "f_filter_width": 2.0, "f_mist_start": 5.0,
        "f_mist_depth": 10.0, "f_mist_falloff": 2.0, "aov_mist": 1}}),
    "cryptomatte": ("properties", {"cryptomatte": True, "lops": [
        (OBJ, {"primpattern": "/World/geo/ball", "p_asset_name": 'a "quoted" ball'})], "settings": {
            "f_transparent": 1, "aov_CryptoObject": 1, "aov_CryptoMaterial": 1, "aov_CryptoAsset": 1}}),
    # Each of the three instances has its own name; "names" is the CryptoObject manifest
    "cryptomatte_instances": ("instancer", {"cryptomatte": True, "names": [
        "/World/inst/protos/box[0]", "/World/inst/protos/box[1]", "/World/inst/protos/box[2]"],
        "settings": {"aov_CryptoObject": 1, "cryptomatte_instances": 1}}),
    "cryptomatte_asset": ("motion", {"cryptomatte": True, "settings": {
        "i_motion_blur": 1, "cryptomatte_levels": 4, "aov_CryptoAsset": 1}}),
    "cycles_material": ("properties", {"lops": [
        ("cycles_material", {"type": "glass", "assign": "/World/geo/ball"})]}),
}

ap = argparse.ArgumentParser()
ap.add_argument("--husk"), ap.add_argument("--work")
ap.add_argument("--device", choices=("metal", "cpu", "both"), default="metal")
ap.add_argument("--only", default="")
ap.add_argument("--update", action="store_true")
ap.add_argument("--keep", action="store_true", help="keep the images of passing tests too")
ARGS = ap.parse_args()


def make_stage(name, device, path, image):
    scene, opt = CASES[name]
    node = hou.node("/stage").createNode("sublayer")
    node.parm("filepath1").set(os.path.abspath(os.path.join(SCENES, scene + ".usda")))
    for kind, parms in opt.get("lops", []):
        lop = hou.node("/stage").createNode(kind)
        lop.setInput(0, node)
        lop.setParms(parms)
        node = lop
    rs = hou.node("/stage").createNode("cycles_rendersettings")
    rs.setInput(0, node)
    rs.setParms({"camera": "/World/cam", "resolutionx": 320, "resolutiony": 212, "samples": 32,
                 "picture": image, "device": device.upper(), "primpath": "/Render/test_settings"})
    rs.parm("preset_" + opt.get("preset", "beauty")).pressButton()
    rs.setParms(opt.get("settings", {}))
    if rs.errors():
        raise RuntimeError(rs.errors())
    rs.stage().Flatten().Export(path)


def read(path):
    """{part name: pixels}"""
    parts = {}
    count = oiio.ImageBuf(path).nsubimages
    for i in range(count):
        b = oiio.ImageBuf(path, i, 0)
        if b.has_error:
            raise RuntimeError(b.geterror())
        part = b.spec().get_string_attribute("oiio:subimagename") or "C"
        parts[part] = np.array(b.get_pixels(oiio.FLOAT))
    if not parts:
        raise RuntimeError("no image in " + path)
    return parts


def write(path, parts):
    out = oiio.ImageOutput.create(path)
    specs = []
    for name, a in parts.items():
        # IDs and depth do not fit half floats
        big = np.abs(a).max() > 60000 or not np.isfinite(a).all() or name.endswith("Id") or \
            name.startswith("Crypto")
        s = oiio.ImageSpec(a.shape[1], a.shape[0], a.shape[2], oiio.FLOAT if big else oiio.HALF)
        s.attribute("compression", "zip")
        s.attribute("oiio:subimagename", name)
        specs.append(s)
    if not out.open(path, tuple(specs)):
        raise RuntimeError(out.geterror())
    for i, (name, a) in enumerate(parts.items()):
        if i and not out.open(path, specs[i], "AppendSubimage"):
            raise RuntimeError(out.geterror())
        out.write_image(a)
    out.close()


def compare(parts, reference, tol):
    """Problems as text. tol scales the limits."""
    problems = []
    for name in sorted(set(parts) ^ set(reference)):
        problems.append("%s: only in the %s" % (name, "render" if name in parts else "reference"))
    worst = 0.0
    for name in sorted(set(parts) & set(reference)):
        a, b = parts[name], reference[name]
        if a.shape != b.shape:
            problems.append("%s: size %s, reference %s" % (name, a.shape, b.shape))
            continue
        if not np.isfinite(a).all():
            problems.append(name + ": not finite")
            continue
        if name.startswith("Crypto"):
            # Ids are compared as bits, in the first slot only: the order of the others is noise
            if name.endswith("00"):
                bad = float((a[..., 0] != b[..., 0]).mean())
                if bad > 0.02:
                    problems.append("%s: %.2f%% of the ids differ" % (name, 100 * bad))
                if np.abs(a[..., 1] - b[..., 1]).mean() > 0.01:
                    problems.append(name + ": coverage differs")
            continue
        if name.endswith("Id"):
            bad = float((a != b).mean())
            if bad > 0.01:
                problems.append("%s: %.2f%% of the pixels differ" % (name, 100 * bad))
            continue
        # Empty pixels of depth and position are huge
        mask = (np.abs(a) < 1e6) & (np.abs(b) < 1e6)
        if (~mask).mean() > 0 and float(((np.abs(a) < 1e6) != (np.abs(b) < 1e6)).mean()) > 0.01:
            problems.append(name + ": coverage differs")
        if not mask.any():
            continue
        d = np.abs(a - b)[mask]
        scale = max(float(np.abs(b[mask]).mean()), 0.05)
        mean, outliers = float(d.mean()) / scale, float((d > 0.1 * max(scale, 0.2)).mean())
        bias = abs(float(a[mask].mean() - b[mask].mean())) / scale
        worst = max(worst, mean)
        if mean > 0.02 * tol or bias > 0.01 * tol or outliers > 0.02 * tol:
            problems.append("%s: mean diff %.4f, bias %.4f, outliers %.2f%%" %
                            (name, mean, bias, 100 * outliers))
    return problems, worst


def murmur3(data):
    mask, h, end = 0xffffffff, 0, len(data) // 4 * 4
    rot = lambda x, r: ((x << r) | (x >> (32 - r))) & mask
    mix = lambda k: rot(k * 0xcc9e2d51 & mask, 15) * 0x1b873593 & mask
    for i in range(0, end, 4):
        h = (rot(h ^ mix(int.from_bytes(data[i:i + 4], "little")), 13) * 5 + 0xe6546b64) & mask
    h ^= mix(int.from_bytes(data[end:], "little")) ^ len(data)
    h = (h ^ h >> 16) * 0x85ebca6b & mask
    h = (h ^ h >> 13) * 0xc2b2ae35 & mask
    return h ^ h >> 16


def check_cryptomatte(path, parts, alpha, names=None):
    """Decode it from the specification: names, hashes, ids, coverage."""
    spec, problems = oiio.ImageBuf(path).spec(), []
    meta = {a.name: a.value for a in spec.extra_attribs if a.name.startswith("cryptomatte/")}
    layers = sorted(k.split("/")[1] for k in meta if k.endswith("/name"))
    if not layers:
        return ["no cryptomatte metadata"]
    for key in layers:
        layer = meta["cryptomatte/%s/name" % key]
        manifest = json.loads(meta["cryptomatte/%s/manifest" % key])
        if key != ("%08x" % murmur3(layer.encode()))[:7]:
            problems.append(layer + ": wrong key " + key)
        if names is not None and layer.endswith("CryptoObject") and sorted(manifest) != sorted(names):
            problems.append("%s: names %s, expected %s" % (layer, sorted(manifest), sorted(names)))
        known = set()
        for name, text in manifest.items():
            h = murmur3(name.encode())
            if h != int(text, 16):
                problems.append("%s: wrong hash of %s" % (layer, name))
            if (h >> 23) & 255 in (0, 255):
                h ^= 1 << 23
            known.add(float(np.array([h], dtype=np.uint32).view(np.float32)[0]))
        planes = [parts[n] for n in sorted(parts) if n.startswith(layer) and n[len(layer):].isdigit()]
        if not planes:
            problems.append(layer + ": no planes")
            continue
        slots = np.concatenate(planes, axis=2)
        ids, cover = slots[..., 0::2], slots[..., 1::2]
        used = {float(i) for i in np.unique(ids[cover > 0])}
        if not used or not used <= known:
            problems.append("%s: %d of %d ids are not in the manifest" % (layer, len(used - known), len(used)))
        if (np.diff(cover, axis=2) > 1e-6).any():
            problems.append(layer + ": not sorted by coverage")
        if cover.sum(axis=2).max() > 1.001:
            problems.append(layer + ": coverage above 1")
        if alpha and np.abs(cover.sum(axis=2) - parts["C"][..., 3]).mean() > 0.001:
            problems.append(layer + ": coverage is not the alpha")
    return problems


def check_rules(name, parts):
    """What holds in any version, whatever the reference says."""
    opt, problems = CASES[name][1], []
    beauty = parts.get("C", parts.get("color"))
    if beauty is None:
        return ["no beauty"]
    if beauty[..., :3].max() <= 0.0:
        problems.append("beauty is black")
    if opt.get("sum_groups"):
        total = sum(a[..., :3] for n, a in parts.items() if n.startswith("lightgroup_"))
        error = float(np.abs(total - beauty[..., :3]).mean())
        if error > 0.002:
            problems.append("light groups do not add up to the beauty (%.4f)" % error)
    if opt.get("pass_sum"):
        p = lambda n: parts[n][..., :3]
        total = sum((p(k + "_direct") + p(k + "_indirect")) * p(k + "_color")
                    for k in ("diffuse", "glossy", "transmission"))
        total = total + p("volume_direct") + p("volume_indirect") + p("emission") + p("background")
        error = float(np.abs(total - beauty[..., :3]).mean())
        if error > 0.005:
            problems.append("passes do not add up to the beauty (%.4f)" % error)
    return problems


def run(name, device):
    base = os.path.join(ARGS.work, "%s.%s" % (name, device))
    make_stage(name, device, base + ".usda", base + ".exr")
    with open(base + ".log", "w") as log:
        code = subprocess.run([ARGS.husk, "-R", "HdCyclesPlugin", "-f", "1", "-s", "/Render/test_settings",
                               "-o", base + ".exr", base + ".usda"], stdout=log,
                              stderr=subprocess.STDOUT, timeout=900).returncode
    if code != 0 or not os.path.exists(base + ".exr"):
        return ["husk failed (%d), see %s.log" % (code, base)], 0.0
    parts = read(base + ".exr")
    problems, worst = check_rules(name, parts), 0.0
    if CASES[name][1].get("cryptomatte"):
        problems += check_cryptomatte(base + ".exr", parts, "f_transparent" in CASES[name][1]["settings"],
                                      CASES[name][1].get("names"))
    reference = os.path.join(REFERENCE, name + ".exr")
    if ARGS.update and not problems and device == devices[0]:
        write(reference, parts)
    elif not os.path.exists(reference):
        problems.append("no reference, run with --update")
    else:
        more, worst = compare(parts, read(reference), CASES[name][1].get("tol", 1.0))
        problems += more
    if not problems and not ARGS.keep:
        for ext in (".exr", ".usda", ".log"):
            os.remove(base + ext)
    return problems, worst


devices = ["metal", "cpu"] if ARGS.device == "both" else [ARGS.device]
names = [n for n in ARGS.only.split(",") if n] or list(CASES)
unknown = [n for n in names if n not in CASES]
if unknown:
    sys.exit("unknown tests %s, there are %s" % (unknown, " ".join(CASES)))
failed, results = 0, {}
for device in devices:
    for name in names:
        start = time.time()
        try:
            problems, worst = run(name, device)
        except Exception as e:
            problems, worst = ["%s: %s" % (type(e).__name__, e)], 0.0
        failed += bool(problems)
        results["%s.%s" % (name, device)] = problems
        print("%-4s %-18s %-6s %5.1f s  diff %.4f" % ("FAIL" if problems else "ok", name, device,
                                                     time.time() - start, worst), flush=True)
        for p in problems:
            print("       " + p, flush=True)
print("%d of %d passed%s" % (len(results) - failed, len(results),
                             "" if not failed else ", images in " + ARGS.work), flush=True)
with open(os.path.join(ARGS.work, "results.json"), "w") as f:
    json.dump(results, f, indent=1)
sys.stdout.flush()
os._exit(1 if failed else 0)
