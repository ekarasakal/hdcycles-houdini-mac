"""Framing regression test: data windows, aperture offsets, aspect policies and pixel aspect.

Each case renders the same view twice with husk: once through the framing feature under test and
once with an equivalent plain camera, then compares the pixels that should be the same.

  hython tests/framing_test.py --husk HUSK --work DIR [--renderer HdCyclesPlugin] [--samples N]
"""
import argparse, os, subprocess, sys

import numpy as np
import OpenImageIO as oiio
from pxr import Gf, Sdf, Usd, UsdGeom, UsdRender

HERE = os.path.dirname(os.path.abspath(__file__))
SCENE = os.path.abspath(os.path.join(HERE, "..", "test", "properties.usda"))

ap = argparse.ArgumentParser()
ap.add_argument("--husk", required=True), ap.add_argument("--work", required=True)
ap.add_argument("--renderer", default="HdCyclesPlugin")
ap.add_argument("--samples", type=int, default=64)
ap.add_argument("--only", default="")
ARGS = ap.parse_args()


def render(name, res, camera=None, settings=None):
    """camera, settings: {attribute: value} on /World/cam and the RenderSettings prim."""
    base = os.path.join(ARGS.work, name)
    stage = Usd.Stage.CreateInMemory()
    stage.GetRootLayer().subLayerPaths.append(SCENE)
    cam = stage.OverridePrim("/World/cam")
    for k, v in (camera or {}).items():
        t = Sdf.ValueTypeNames.Float2 if isinstance(v, tuple) else Sdf.ValueTypeNames.Float
        cam.CreateAttribute(k, t).Set(v)
    rs = UsdRender.Settings.Define(stage, "/Render/settings")
    rs.CreateCameraRel().SetTargets(["/World/cam"])
    rs.CreateResolutionAttr(Gf.Vec2i(*res))
    rs.GetPrim().CreateAttribute("cycles:samples", Sdf.ValueTypeNames.Int).Set(ARGS.samples)
    rs.GetPrim().CreateAttribute("cycles:seed", Sdf.ValueTypeNames.Int).Set(1)
    for k, v in (settings or {}).items():
        if k == "dataWindowNDC":
            rs.CreateDataWindowNDCAttr(Gf.Vec4f(*v))
        elif k == "pixelAspectRatio":
            rs.CreatePixelAspectRatioAttr(v)
        elif k == "aspectRatioConformPolicy":
            rs.CreateAspectRatioConformPolicyAttr(v)
    stage.GetRootLayer().Export(base + ".usda")
    with open(base + ".log", "w") as log:
        code = subprocess.run([ARGS.husk, "-R", ARGS.renderer, "-f", "1", "-s", "/Render/settings",
                               "-o", base + ".exr", base + ".usda"], stdout=log,
                              stderr=subprocess.STDOUT, timeout=900).returncode
    if code or not os.path.exists(base + ".exr"):
        raise RuntimeError("husk failed (%d), see %s.log" % (code, base))
    b = oiio.ImageBuf(base + ".exr")
    spec = b.spec()
    # Pixels of the data window, and its offset from the display window
    pixels = np.array(b.get_pixels(oiio.FLOAT))[..., :3]
    return pixels, (spec.x - spec.full_x, spec.y - spec.full_y), (spec.full_width, spec.full_height)


def blur(a, n=4):
    h, w = a.shape[0] // n * n, a.shape[1] // n * n
    return a[:h, :w].reshape(h // n, n, w // n, n, -1).mean(axis=(1, 3))


def diff(a, b):
    if a.shape != b.shape:
        return float("inf")
    return float(np.abs(blur(a) - blur(b)).mean())


W, H = 360, 240   # the camera's 36 x 24 aperture


def case_crop():
    """dataWindowNDC: the pixels must be the matching part of the full image."""
    full, _, _ = render("full", (W, H))
    crop, offset, size = render("crop", (W, H), settings={"dataWindowNDC": (0.25, 0.2, 0.75, 0.7)})
    # NDC y points up, pixel y down
    x0, x1 = int(round(0.25 * W)), int(round(0.75 * W))
    y0, y1 = int(round((1 - 0.7) * H)), int(round((1 - 0.2) * H))
    if offset != (x0, y0):
        return float("inf"), "data window at %s, expected %s" % (offset, (x0, y0))
    return diff(crop, full[y0:y0 + crop.shape[0], x0:x0 + crop.shape[1]]), ""


def case_aperture_offset():
    """Aperture offset (a viewport pan): a part of an image of a camera with twice the aperture."""
    big, _, _ = render("big", (2 * W, 2 * H), camera={"horizontalAperture": 72.0, "verticalAperture": 48.0})
    pan, _, _ = render("pan", (W, H), camera={"horizontalApertureOffset": 9.0, "verticalApertureOffset": 6.0})
    # Offset (9, 6) mm moves the 36 x 24 window right and up; in the 720 x 480 image of the
    # 72 x 48 aperture its top left corner is at (180 + 90, 120 - 60)
    x0, y0 = W // 2 + 90, H // 2 - 60
    return diff(pan, big[y0:y0 + H, x0:x0 + W]), ""


def case_policy(policy, camera):
    """A square image of the 3:2 camera equals a square camera with the conformed aperture."""
    a, _, _ = render("policy_" + policy, (H, H), settings={"aspectRatioConformPolicy": policy})
    b, _, _ = render("square_" + policy, (H, H), camera=camera)
    return diff(a, b), ""


def case_pixel_aspect():
    """Pixels twice as wide: a 180 x 240 image covers the whole 36 x 24 aperture."""
    a, _, _ = render("pixel_aspect", (W // 2, H), settings={"pixelAspectRatio": 2.0})
    full, _, _ = render("full", (W, H))
    return diff(a, full[:, ::2]), ""


CASES = {
    "crop": case_crop,
    "aperture_offset": case_aperture_offset,
    "expand_aperture": lambda: case_policy("expandAperture", {"horizontalAperture": 36.0, "verticalAperture": 36.0}),
    "crop_aperture": lambda: case_policy("cropAperture", {"horizontalAperture": 24.0, "verticalAperture": 24.0}),
    "pixel_aspect": case_pixel_aspect,
}

os.makedirs(ARGS.work, exist_ok=True)
failed = 0
for name in [n for n in ARGS.only.split(",") if n] or list(CASES):
    try:
        d, why = CASES[name]()
    except Exception as e:
        d, why = float("inf"), "%s: %s" % (type(e).__name__, e)
    ok = d < 0.02
    failed += not ok
    print("%-4s framing %-16s diff %.4f %s" % ("ok" if ok else "FAIL", name, d, why), flush=True)
print("%d of %d framing cases passed" % (len(CASES) - failed if not ARGS.only else 0, len(CASES)), flush=True)
sys.stdout.flush()
os._exit(1 if failed else 0)
