"""Drive the Solaris viewport of a Houdini GUI session and save what a Hydra renderer shows.

Not part of run_tests.sh: it needs a Houdini window. Put it in a throwaway prefs folder as
scripts/ready.py (see tests/viewport_check.sh) with these environment variables:
  HDC_OUT       folder for the images and viewport_check.log
  HDC_TAG       prefix of the image names
  HDC_RENDERER  renderer name as the viewport menu shows it (Cycles, Karma CPU)
  HDC_SCENE     USD file to look at
  HDC_STEPS     optional comma separated subset of the steps
Each step changes the free view or the camera, waits HDC_WAIT seconds and writes a flipbook frame.
"""
import json, os, time

import hou

OUT, TAG = os.environ["HDC_OUT"], os.environ["HDC_TAG"]
RENDERER, SCENE = os.environ["HDC_RENDERER"], os.environ["HDC_SCENE"]
WAIT = float(os.environ.get("HDC_WAIT", "12"))
os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "viewport_check.log"), "a")
LOG.write("%s %s script started\n" % (time.strftime("%H:%M:%S"), TAG)); LOG.flush()


def log(*a):
    LOG.write("%s %s %s\n" % (time.strftime("%H:%M:%S"), TAG, " ".join(str(x) for x in a)))
    LOG.flush()


NODES = {}


def setup():
    stage = hou.node("/stage")
    sub = stage.createNode("sublayer")
    sub.parm("filepath1").set(SCENE)
    edit = stage.createNode("pythonscript", "edits")
    edit.setInput(0, sub)
    edit.parm("python").set("stage = hou.pwd().editableStage()\n")
    NODES["edit"] = edit
    sub = edit
    if RENDERER.startswith("Cycles"):
        rs = stage.createNode("cycles_rendersettings")
        NODES["rs"] = rs
        rs.setInput(0, sub)
        rs.setParms({"camera": "/World/cam", "samples": 16, "device": "METAL"})
        rs.setDisplayFlag(True)
    else:
        sub.setDisplayFlag(True)
    desk = hou.ui.desktop("Solaris")
    if desk:
        desk.setAsCurrent()
    viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    viewer.setPwd(stage)
    log("renderers", viewer.hydraRenderers())
    viewer.setHydraRenderer(RENDERER)
    return viewer


def state(vp):
    cam = vp.defaultCamera()
    return {"size": vp.size(), "pixels": vp.resolutionInPixels(), "camera": vp.cameraPath(),
            "t": list(cam.translation()), "pivot": list(cam.pivot()),
            "window_offset": list(cam.windowOffset()), "window_size": list(cam.windowSize()),
            "aperture": cam.aperture(), "focal": cam.focalLength()}


def probe(vp):
    """World positions the viewport reads from the renderer's depth, as for the pan/tumble pivot.
    The ball's centre is (-1, 1, 0) with radius 1, the lamp cube's (2, 0.6, 0)."""
    out = {}
    w, h = vp.size()[2], vp.size()[3]
    points = {"ball": hou.Vector3(-1, 1, 0), "lamp": hou.Vector3(2, 0.6, 0)}
    for name, p in points.items():
        s = vp.mapToScreen(p)
        out[name] = (int(s[0]), int(s[1]))
    out["background"] = (5, h - 5)
    result = {}
    for name, (x, y) in out.items():
        try:
            r = vp.queryWorldPositionAndNormal(x, y)
            result[name] = [[round(v, 3) for v in r[0]], bool(r[2]) if len(r) > 2 else None]
        except Exception as e:
            result[name] = repr(e)
    return result


def snap(viewer, name):
    vp = viewer.curViewport()
    log("probe", name, json.dumps(probe(vp)))
    fs = viewer.flipbookSettings().stash()
    fs.frameRange((hou.frame(), hou.frame()))
    fs.outputToMPlay(False)
    path = os.path.join(OUT, "%s_%s.png" % (TAG, name))
    fs.output(path)
    viewer.flipbook(vp, fs)
    log("snap", name, json.dumps(state(vp)))


def steps(viewer):
    vp = viewer.curViewport()

    def cam():
        return vp.defaultCamera()

    def pan_translate():
        c = cam(); t = c.translation(); c.setTranslation((t[0] + 1.5, t[1] + 0.5, t[2])); vp.setDefaultCamera(c)

    def pan_window():
        c = cam(); c.setWindowOffset((0.15, 0.1)); vp.setDefaultCamera(c)

    def tumble():
        c = cam(); c.setWindowOffset((0.0, 0.0))
        c.setRotation(hou.hmath.buildRotate((-15, 30, 0)).extractRotationMatrix3())
        vp.setDefaultCamera(c)

    def dolly():
        c = cam(); t = c.translation(); c.setTranslation((t[0], t[1], t[2] + 4)); vp.setDefaultCamera(c)

    def resize():
        try:
            w = hou.qt.mainWindow(); w.resize(int(w.width() * 0.7), int(w.height() * 0.8))
        except Exception as e:
            log("resize failed", e)

    def through_camera():
        vp.setCamera("/World/cam")

    def nav_burst():
        """Tumble 1 degree every 16 ms for 4 s from a Qt timer, like a mouse drag."""
        from PySide6 import QtCore
        state_ = {"n": 0, "t0": time.time()}
        timer = QtCore.QTimer()

        def step():
            if time.time() - state_["t0"] > 4.0:
                timer.stop()
                log("nav_burst", state_["n"], "camera changes in %.2f s" % (time.time() - state_["t0"]))
                return
            state_["n"] += 1
            c = cam()
            c.setRotation(hou.hmath.buildRotate((-15, 30 + state_["n"] * 1.0, 0)).extractRotationMatrix3())
            vp.setDefaultCamera(c)

        timer.timeout.connect(step)
        timer.start(16)
        state_["timer"] = timer
        nav_burst.keep = timer

    def rs(**parms):
        return lambda: NODES["rs"].setParms(parms)

    def edit(code):
        def f():
            p = NODES["edit"].parm("python")
            p.set(p.eval() + code + "\n")
        return f

    def pick():
        s = vp.mapToScreen(hou.Vector3(-1, 1, 0))
        try:
            log("pick", vp.queryPrimAtPixel(None, int(s[0]), int(s[1])))
        except Exception as e:
            log("pick failed", repr(e))
        try:
            log("inspect", vp.queryInspectedPrim())
        except Exception as e:
            log("inspect failed", repr(e))

    live = [("live_base", lambda: vp.frameAll()), ("live_samples4", rs(samples=4)),
            ("live_exposure", rs(f_exposure=1.5)), ("live_bounces0", rs(i_max_bounce=0)),
            ("live_denoise", rs(i_use_denoise=1)),
            ("live_material", edit('stage.GetPrimAtPath("/World/mtl/shiny/s").GetAttribute("inputs:base_color").Set((0.9, 0.1, 0.1))')),
            ("live_light", edit('stage.GetPrimAtPath("/World/key").GetAttribute("inputs:intensity").Set(60.0)')),
            ("live_vp_denoise_off", rs(viewport_denoise=1)), ("live_vp_samples64", rs(viewport_samples=64)),
            ("live_pixel_size2", rs(viewport_pixel_size=2)), ("live_pick", pick)]
    return live + [("free_home", lambda: vp.frameAll()), ("free_pan_translate", pan_translate),
            ("free_pan_window", pan_window), ("free_tumble", tumble), ("free_dolly", dolly),
            ("free_resized", resize), ("nav_burst", nav_burst), ("camera", through_camera)]


def run():
    try:
        viewer = setup()
    except Exception as e:
        log("setup failed", repr(e)); hou.exit(suppress_save_prompt=True); return
    todo = steps(viewer)
    only = [n for n in os.environ.get("HDC_STEPS", "").split(",") if n]
    if only:
        todo = [t for t in todo if t[0] in only]
    clock = {"t": time.time() + WAIT * 1.5, "i": -1}

    def tick():
        if time.time() < clock["t"]:
            return
        try:
            if clock["i"] >= 0:
                snap(viewer, todo[clock["i"]][0])
            clock["i"] += 1
            if clock["i"] >= len(todo):
                hou.ui.removeEventLoopCallback(tick)
                log("done")
                hou.exit(suppress_save_prompt=True)
                return
            log("step", todo[clock["i"]][0])
            todo[clock["i"]][1]()
        except Exception as e:
            log("error", todo[clock["i"]][0] if clock["i"] >= 0 else "", repr(e))
        clock["t"] = time.time() + WAIT

    hou.ui.addEventLoopCallback(tick)


run()
