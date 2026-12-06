"""Show test scenes in the Solaris viewport with Cycles and with Karma XPU, and save both views.

Runs inside a Houdini window started by tests/viewport_karma.sh (through viewport_check.sh with
HDC_SCRIPT=viewport_karma.py). Environment:
  HDC_OUT      folder for the images and viewport_check.log
  HDC_TAG      prefix of the image names
  HDC_SCENES   USD files to look at, separated by ':'
  HDC_KARMA    the Karma renderer as the viewport menu names it (default "Karma XPU")
  HDC_WAIT     seconds to wait after switching scene or renderer (default 10)
  HDC_LIMIT    most seconds the flipbook waits for an image to finish (default 120)
For each scene the viewport looks through /World/cam at a fixed size and writes
<tag>_<scene>_cycles.png and <tag>_<scene>_karma.png. tests/viewport_compare.py compares them.
"""
import os, time

import hou

OUT, TAG = os.environ["HDC_OUT"], os.environ["HDC_TAG"]
SCENES = [s for s in os.environ["HDC_SCENES"].split(":") if s]
KARMA = os.environ.get("HDC_KARMA", "Karma XPU").replace("_", " ")
WAIT = float(os.environ.get("HDC_WAIT", "10"))
LIMIT = float(os.environ.get("HDC_LIMIT", "120"))
WIDTH = 640
LOG = open(os.path.join(OUT, "viewport_check.log"), "a")


def log(*a):
    LOG.write("%s %s %s\n" % (time.strftime("%H:%M:%S"), TAG, " ".join(str(x) for x in a)))
    LOG.flush()


log("script started", len(SCENES), "scenes")
NODES = {}


def setup():
    stage = hou.node("/stage")
    sub = stage.createNode("sublayer")
    NODES["sub"] = sub
    # Both renderers see the scene as authored. A render settings prim would set the resolution,
    # and Houdini would fit that aspect ratio into the flipbook rather than the camera's.
    sub.setDisplayFlag(True)
    desk = hou.ui.desktop("Solaris")
    if desk:
        desk.setAsCurrent()
    viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    viewer.setPwd(stage)
    log("renderers", viewer.hydraRenderers())
    for plane in (viewer.constructionPlane, viewer.referencePlane):
        try:
            plane().setIsVisible(False)
        except Exception as e:
            log("cannot hide a grid", repr(e))
    return viewer


def snap(viewer, name):
    vp = viewer.curViewport()
    fs = viewer.flipbookSettings().stash()
    fs.frameRange((hou.frame(), hou.frame()))
    fs.outputToMPlay(False)
    fs.useResolution(True)
    fs.resolution(NODES["size"])
    # Let the flipbook wait for the renderer to finish the image, up to LIMIT seconds
    fs.setUseFrameProgressLimit(True)
    fs.setFrameProgessLimit(100)
    fs.setUseFrameTimeLimit(True)
    fs.setFrameTimeLimit(LIMIT)
    path = os.path.join(OUT, "%s_%s.png" % (TAG, name))
    fs.output(path)
    t = time.time()
    viewer.flipbook(vp, fs)
    log("snap", name, viewer.currentHydraRenderer(), os.path.exists(path), "%.0f s" % (time.time() - t))


def steps(viewer):
    todo = []
    for scene in SCENES:
        base = os.path.splitext(os.path.basename(scene))[0]

        def load(scene=scene):
            NODES["sub"].parm("filepath1").set(scene)
            # Flipbook at the camera's aspect ratio, so both renderers frame the same
            cam = NODES["sub"].stage().GetPrimAtPath("/World/cam")
            ha = cam.GetAttribute("horizontalAperture").Get() or 20.955
            va = cam.GetAttribute("verticalAperture").Get() or 15.2908
            NODES["size"] = (WIDTH, int(round(WIDTH * va / ha / 2)) * 2)
            viewer.setHydraRenderer("Cycles")
            viewer.curViewport().setCamera("/World/cam")

        todo.append((base + "_cycles", load))

        def karma():
            viewer.setHydraRenderer(KARMA)
            if viewer.currentHydraRenderer() != KARMA:
                raise RuntimeError("the viewport has no renderer %r" % KARMA)

        todo.append((base + "_karma", karma))
    return todo


def run():
    try:
        viewer = setup()
    except Exception as e:
        log("setup failed", repr(e)); hou.exit(suppress_save_prompt=True); return
    todo = steps(viewer)
    # The first scene also waits for both renderers to start up
    clock = {"t": time.time() + 10, "i": -1}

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
        clock["t"] = time.time() + WAIT * (2 if clock["i"] < 2 else 1)

    hou.ui.addEventLoopCallback(tick)


run()
