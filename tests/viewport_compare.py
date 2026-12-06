"""Compare the Cycles and Karma viewport images that tests/viewport_karma.py saved.

  hython tests/viewport_compare.py FOLDER TAG

Both images pass through the same viewport display transform, so they are compared as shown: the
picture is cut into 40x40 pixel cells and the mean colour of each cell is compared. A scene passes
when the median cell differs by at most MEDIAN and 95% of the cells by at most P95 (0-1 display
values). It also writes <tag>_<scene>_compare.png: Cycles, Karma and 4x their difference.
"""
import glob, json, os, sys

import numpy as np
import OpenImageIO as oiio

MEDIAN, P95, CELL = 0.02, 0.06, 40
folder, tag = sys.argv[1], sys.argv[2]


def read(path):
    b = oiio.ImageBuf(path)
    return np.array(b.get_pixels(oiio.FLOAT))[:, :, :3]


def cells(img):
    h, w = img.shape[0] // CELL * CELL, img.shape[1] // CELL * CELL
    c = img[:h, :w].reshape(h // CELL, CELL, w // CELL, CELL, 3)
    return c.mean(axis=(1, 3))


results, failed = {}, 0
for cy in sorted(glob.glob(os.path.join(folder, "%s_*_cycles.png" % tag))):
    scene = os.path.basename(cy)[len(tag) + 1:-len("_cycles.png")]
    ka = cy[:-len("cycles.png")] + "karma.png"
    if not os.path.exists(ka):
        print("FAIL %-18s no Karma image" % scene); failed += 1; continue
    a, b = read(cy), read(ka)
    if a.shape != b.shape:
        print("FAIL %-18s sizes %s and %s" % (scene, a.shape, b.shape)); failed += 1; continue
    d = np.abs(cells(a) - cells(b)).max(axis=2).ravel()
    med, p95 = float(np.median(d)), float(np.percentile(d, 95))
    ratio = float(a.mean() / max(b.mean(), 1e-6))
    ok = med <= MEDIAN and p95 <= P95
    failed += not ok
    results[scene] = {"median": round(med, 4), "p95": round(p95, 4), "brightness": round(ratio, 3),
                      "ok": ok}
    print("%s %-18s median %.3f  p95 %.3f  brightness Cycles/Karma %.2f"
          % ("ok  " if ok else "FAIL", scene, med, p95, ratio))
    mosaic = np.concatenate([a, b, np.clip(np.abs(a - b) * 4, 0, 1)], axis=1)
    out = oiio.ImageBuf(oiio.ImageSpec(mosaic.shape[1], mosaic.shape[0], 3, oiio.UINT8))
    out.set_pixels(oiio.ROI(), mosaic.astype(np.float32))
    out.write(os.path.join(folder, "%s_%s_compare.png" % (tag, scene)))
json.dump(results, open(os.path.join(folder, "%s_compare.json" % tag), "w"), indent=1)
print("%d of %d scenes match Karma in the viewport"
      % (sum(r["ok"] for r in results.values()), len(results)))
sys.exit(1 if failed or not results else 0)
