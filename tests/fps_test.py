"""Velocity motion blur at other frame rates than 24 fps.

A square moves with velocities (no time samples) at 24 units a second; the camera's shutter is
half a frame. The blur, the length over which the square's edge fades, is 24 * 0.5 / fps units:
0.5 at 24 fps, 0.48 at 25 and 0.4 at 30. husk passes the stage's timeCodesPerSecond as the render
setting houdini:fps; a plugin that ignored it would blur 25 fps renders 4% too short. Each blur
is measured from the edge's alpha ramp and must be within 2% of its length.

  hython tests/fps_test.py --husk HUSK --work DIR [--renderer HdCyclesPlugin]
"""
import argparse, os, subprocess, sys

import numpy as np
import OpenImageIO as oiio

ap = argparse.ArgumentParser()
ap.add_argument("--husk", required=True), ap.add_argument("--work", required=True)
ap.add_argument("--renderer", default="HdCyclesPlugin")
ARGS = ap.parse_args()
os.makedirs(ARGS.work, exist_ok=True)

SPEED, SHUTTER, WIDTH, RES = 24.0, 0.5, 1.6, (2048, 96)
# The camera sees 8 * 36 / 35 units across at the square's distance
PIXELS_PER_UNIT = RES[0] / (8.0 * 36.0 / 35.0)

SCENE = '''#usda 1.0
(
    defaultPrim = "World"
    startTimeCode = 1
    endTimeCode = 1
    timeCodesPerSecond = %(fps)s
    framesPerSecond = %(fps)s
)
def RenderSettings "settings"
{
    rel camera = </World/cam>
    int2 resolution = (%(w)d, %(h)d)
    int cycles:samples = 256
    bool cycles:integrator:motion_blur = 1
    bool cycles:film:transparent = 1
}
def Xform "World"
{
    def Camera "cam"
    {
        float focalLength = 35
        float horizontalAperture = 36
        float verticalAperture = %(va)g
        double shutter:open = -0.25
        double shutter:close = 0.25
        double3 xformOp:translate = (0, 0, 8)
        uniform token[] xformOpOrder = ["xformOp:translate"]
    }
    def DistantLight "sun"
    {
        float inputs:intensity = 2
    }
    def Mesh "square"
    {
        uniform token subdivisionScheme = "none"
        uniform bool doubleSided = 1
        int[] faceVertexCounts = [4]
        int[] faceVertexIndices = [0, 1, 2, 3]
        point3f[] points = [(%(l)g, -1, 0), (%(r)g, -1, 0), (%(r)g, 1, 0), (%(l)g, 1, 0)]
        vector3f[] velocities = [(%(v)g, 0, 0), (%(v)g, 0, 0), (%(v)g, 0, 0), (%(v)g, 0, 0)]
    }
}
'''


def blur(path):
    """Length of the left edge's alpha ramp in units, from where it crosses 0.1 to 0.9."""
    alpha = oiio.ImageBuf(path).get_pixels(oiio.FLOAT)[..., 3].mean(axis=0)
    x = np.arange(alpha.size)
    left = alpha[: int(np.argmax(alpha))]
    a, b = np.interp([0.1, 0.9], left, x[: left.size])
    return (b - a) / 0.8 / PIXELS_PER_UNIT


failed = []
for fps in (24, 25, 30):
    name = "fps%d" % fps
    usd, exr = os.path.join(ARGS.work, name + ".usda"), os.path.join(ARGS.work, name + ".exr")
    with open(usd, "w") as f:
        f.write(SCENE % {"fps": fps, "w": RES[0], "h": RES[1], "va": 36.0 * RES[1] / RES[0],
                         "l": -WIDTH / 2, "r": WIDTH / 2, "v": SPEED})
    run = subprocess.run([ARGS.husk, "-R", ARGS.renderer, "-s", "/settings", "-f", "1", "-o", exr, usd],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900, text=True)
    if run.returncode or not os.path.exists(exr):
        print("FAIL fps %d: husk failed (%d)" % (fps, run.returncode))
        failed.append(fps)
        continue
    want, got = SPEED * SHUTTER / fps, blur(exr)
    ok = abs(got / want - 1.0) < 0.02
    print("%-4s velocity blur at %d fps: %.4f units, expected %.4f (%+.1f%%)"
          % ("ok" if ok else "FAIL", fps, got, want, 100.0 * (got / want - 1.0)))
    if not ok:
        failed.append(fps)
sys.exit(1 if failed else 0)
