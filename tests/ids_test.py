"""primId and instanceId test: the viewport draws selection highlights and picks with them.

Renders test/instancer.usda (three instances of a cube) with husk and checks that every pixel's
ids are exact: one primId for the cube, instanceIds 0, 1 and 2 from left to right, -1 for the
background, and no blended values at the edges.

  hython tests/ids_test.py --husk HUSK --work DIR [--renderer HdCyclesPlugin]
"""
import argparse, os, subprocess, sys

import numpy as np
import OpenImageIO as oiio
from pxr import Gf, Sdf, Usd, UsdRender

HERE = os.path.dirname(os.path.abspath(__file__))
SCENE = os.path.abspath(os.path.join(HERE, "..", "test", "instancer.usda"))

ap = argparse.ArgumentParser()
ap.add_argument("--husk", required=True), ap.add_argument("--work", required=True)
ap.add_argument("--renderer", default="HdCyclesPlugin")
ARGS = ap.parse_args()
os.makedirs(ARGS.work, exist_ok=True)

stage = Usd.Stage.CreateInMemory()
stage.GetRootLayer().subLayerPaths.append(SCENE)
product = UsdRender.Product.Define(stage, "/Render/product")
product.CreateProductNameAttr(os.path.join(ARGS.work, "ids.exr"))
for name, kind in (("primId", "int"), ("instanceId", "int"), ("color", "color4f")):
    var = UsdRender.Var.Define(stage, "/Render/vars/" + name)
    var.CreateSourceNameAttr(name)
    var.CreateDataTypeAttr(kind)
    var.GetPrim().CreateAttribute("driver:parameters:aov:name", Sdf.ValueTypeNames.String).Set(name)
    product.CreateOrderedVarsRel().AddTarget(var.GetPath())
rs = UsdRender.Settings.Define(stage, "/Render/settings")
rs.CreateCameraRel().SetTargets(["/World/cam"])
rs.CreateResolutionAttr(Gf.Vec2i(240, 160))
rs.CreateProductsRel().SetTargets([product.GetPath()])
rs.GetPrim().CreateAttribute("cycles:samples", Sdf.ValueTypeNames.Int).Set(16)
usd = os.path.join(ARGS.work, "ids.usda")
stage.GetRootLayer().Export(usd)
with open(os.path.join(ARGS.work, "ids.log"), "w") as log:
    code = subprocess.run([ARGS.husk, "-R", ARGS.renderer, "-f", "1", "-s", "/Render/settings", usd],
                          stdout=log, stderr=subprocess.STDOUT, timeout=900).returncode

failed = []
try:
    if code:
        raise RuntimeError("husk failed (%d)" % code)
    path = os.path.join(ARGS.work, "ids.exr")
    planes = {}
    for sub in range(oiio.ImageInput.open(path).spec().get_int_attribute("oiio:subimages", 1)):
        buf = oiio.ImageBuf(path, sub, 0)
        name = buf.spec().getattribute("oiio:subimagename") or buf.spec().channelnames[0]
        if buf.spec().format == oiio.UINT32:  # ints are stored as unsigned
            planes[name] = np.array(buf.get_pixels(oiio.UINT32))[..., 0].astype(np.uint32).view(np.int32)
        else:
            planes[name] = np.array(buf.get_pixels(oiio.FLOAT))

    def channel(name):
        if name not in planes:
            raise RuntimeError("no %s in %s" % (name, list(planes)))
        return planes[name].astype(np.float64)
    prim, inst = channel("primId"), channel("instanceId")
    hit = prim >= 0
    if not hit.any() or hit.all():
        failed.append("primId has no hits or no background")
    if set(np.unique(prim[hit]).tolist()) != {float(prim[hit][0])}:
        failed.append("primId values %s, expected one" % np.unique(prim).tolist())
    if set(np.unique(inst).tolist()) != {-1.0, 0.0, 1.0, 2.0}:
        failed.append("instanceId values %s, expected -1 0 1 2" % np.unique(inst).tolist())
    if ((inst >= 0) != hit).any():
        failed.append("instanceId and primId disagree on %d pixels" % ((inst >= 0) != hit).sum())
    # Left to right: the mean column of each instance
    cols = [np.nonzero(inst == k)[1].mean() if (inst == k).any() else -1 for k in (0, 1, 2)]
    if not cols[0] < cols[1] < cols[2]:
        failed.append("instances not left to right: columns %s" % cols)
except Exception as e:
    failed.append("%s: %s" % (type(e).__name__, e))

print("%-4s ids primId/instanceId %s" % ("FAIL" if failed else "ok", "; ".join(failed)), flush=True)
sys.stdout.flush()
os._exit(1 if failed else 0)
