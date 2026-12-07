"""Light linking past Cycles' 63 combinations must not pass silently.

Seven lights link 70 spheres in 70 different combinations. With the default
(cycles:light_linking_overflow = error) husk must print "hdCycles ERROR", write no image and exit
with code 1, so that a farm marks the frame failed; with "warn" it must print the error line and
render.

  hython tests/light_link_overflow_test.py --husk HUSK --work DIR [--renderer HdCyclesPlugin]
"""
import argparse, os, subprocess, sys

ap = argparse.ArgumentParser()
ap.add_argument("--husk", required=True), ap.add_argument("--work", required=True)
ap.add_argument("--renderer", default="HdCyclesPlugin")
ARGS = ap.parse_args()
os.makedirs(ARGS.work, exist_ok=True)


def scene(path, mode):
    n = 70
    o = ['#usda 1.0', '(', '    defaultPrim = "World"', ')',
         'def RenderSettings "settings"', '{', '    rel camera = </World/cam>',
         '    int2 resolution = (160, 120)', '    int cycles:samples = 4']
    if mode:
        o.append('    uniform token cycles:light_linking_overflow = "%s"' % mode)
    o += ['}', 'def Xform "World"', '{', '    def Camera "cam"', '    {', '        float focalLength = 20',
          '        double3 xformOp:translate = (0, 0, 30)',
          '        uniform token[] xformOpOrder = ["xformOp:translate"]', '    }']
    for i in range(n):
        o += ['    def Sphere "s%d"' % i, '    {', '        double radius = 0.8',
              '        double3 xformOp:translate = (%g, %g, 0)' % ((i % 10 - 4.5) * 2.2, (i // 10 - 3) * 2.2),
              '        uniform token[] xformOpOrder = ["xformOp:translate"]', '    }']
    for b in range(7):
        inc = ", ".join("</World/s%d>" % i for i in range(n) if ((i + 1) >> b) & 1)
        o += ['    def DistantLight "l%d" (' % b, '        prepend apiSchemas = ["CollectionAPI:lightLink"]',
              '    )', '    {', '        float inputs:intensity = 0.4',
              '        uniform bool collection:lightLink:includeRoot = 0',
              '        rel collection:lightLink:includes = [%s]' % inc, '    }']
    o.append('}')
    with open(path, "w") as f:
        f.write("\n".join(o) + "\n")


failed = []
for mode, code_wanted, image_wanted in ((None, 1, False), ("warn", 0, True)):
    name = "overflow_" + (mode or "default")
    usd, exr = os.path.join(ARGS.work, name + ".usda"), os.path.join(ARGS.work, name + ".exr")
    scene(usd, mode)
    run = subprocess.run([ARGS.husk, "-R", ARGS.renderer, "-s", "/settings", "-f", "1", "-o", exr, usd],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900, text=True)
    problems = []
    if run.returncode != code_wanted:
        problems.append("exit code %d, expected %d" % (run.returncode, code_wanted))
    if "hdCycles ERROR: light linking" not in run.stdout:
        problems.append("no hdCycles ERROR line")
    if os.path.exists(exr) != image_wanted:
        problems.append("image written" if not image_wanted else "no image")
    print("%-4s light linking overflow, %-7s %s" % ("FAIL" if problems else "ok", mode or "default",
                                                   "; ".join(problems)))
    failed += problems
sys.exit(1 if failed else 0)
