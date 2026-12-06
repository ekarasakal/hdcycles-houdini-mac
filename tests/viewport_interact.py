"""Drive the Solaris viewport with real mouse events and log what the view tools do.

Not part of run_tests.sh: it needs a Houdini window. Run it with
  HDC_SCRIPT=viewport_interact.py tests/viewport_check.sh OUT TAG RENDERER [PACKAGE] [SCENE]
Environment as for viewport_check.py, plus
  HDC_REALDRAG set it to drag tumble_long with real mouse events (moves the cursor for 3 s)
  HDC_NOWATCH set it to count the frames the viewport draws instead of grabbing them (grabs slow
              Houdini down)
  HDC_MAXIMIZE set it to maximize the viewer pane
  HDC_SELECT  prims to select, comma separated (default /World/geo/ball; /World/inst[1] is an instance)
Steps: select (selection outline), then in the view state pan with the middle button and tumble
with the left button, each from the ball, and tumble from the empty corner. The log has the
default camera and its pivot after each drag; *_grab.png is what the viewport shows. The step
tumble_long (run it after view_state) drags for 3 s and logs how often the viewport image changed.
"""
import json, os, time

import hou
from PySide6 import QtCore, QtGui, QtWidgets

OUT, TAG = os.environ["HDC_OUT"], os.environ["HDC_TAG"]
RENDERER, SCENE = os.environ["HDC_RENDERER"], os.environ["HDC_SCENE"]
WAIT = float(os.environ.get("HDC_WAIT", "10"))
os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "viewport_check.log"), "a")


def log(*a):
    LOG.write("%s %s %s\n" % (time.strftime("%H:%M:%S"), TAG, " ".join(str(x) for x in a)))
    LOG.flush()


log("interact script started")


def setup():
    stage = hou.node("/stage")
    sub = stage.createNode("sublayer")
    sub.parm("filepath1").set(SCENE)
    last = sub
    if RENDERER.startswith("Cycles"):
        rs = stage.createNode("cycles_rendersettings")
        rs.setInput(0, sub)
        rs.setParms({"camera": "/World/cam", "samples": 16, "device": "METAL"})
        last = rs
    last.setDisplayFlag(True)
    desk = hou.ui.desktop("Solaris")
    if desk:
        desk.setAsCurrent()
    viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    viewer.setPwd(stage)
    viewer.setHydraRenderer(RENDERER)
    if os.environ.get("HDC_MAXIMIZE"):
        viewer.pane().setIsMaximized(True)  # A large viewport, as on a big screen
    return viewer


def camstate(vp):
    c = vp.defaultCamera()
    return {"t": [round(v, 4) for v in c.translation()], "pivot": [round(v, 4) for v in c.pivot()],
            "win": [round(v, 4) for v in c.windowOffset()],
            "r": [round(v, 4) for v in hou.Matrix4(c.rotation()).extractRotates()]}


def viewport_target(viewer):
    """The viewport's GL widget: a RE_WindowDrawable of the viewport's size (points or pixels)."""
    size = viewer.curViewport().size()
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if w.objectName() != "RE_WindowDrawable" or not w.isVisible():
                continue
            if any(abs(w.width() * k - size[2]) < 2 and abs(w.height() * k - size[3]) < 2
                   for k in (1, w.devicePixelRatioF())):
                return w
        except RuntimeError:
            continue  # deleted while we looked
    return None


def watch(target, name, seconds):
    """Grab what the viewport shows every 50 ms for a while and log how often it changed."""
    import hashlib
    if os.environ.get("HDC_NOWATCH"):
        # Grabbing the framebuffer loads the main thread: count the frames the widget draws
        frames, t0 = [], time.time()

        def swapped():
            frames.append(time.time() - t0)
        target.frameSwapped.connect(swapped)

        def report():
            target.frameSwapped.disconnect(swapped)
            log("watch", name, "frames drawn per second",
                [sum(1 for f in frames if s <= f < s + 1) for s in range(int(seconds))])
        QtCore.QTimer.singleShot(int(seconds * 1000), report)
        return
    state = {"t0": time.time(), "last": None, "changes": [], "grabs": 0}
    timer = QtCore.QTimer()

    def tick():
        t = time.time() - state["t0"]
        if t > seconds:
            timer.stop()
            ch = state["changes"]
            gaps = [round(b - a, 2) for a, b in zip(ch, ch[1:])]
            log("watch", name, "%d grabs, %d image changes in %.1f s" % (state["grabs"], len(ch), seconds),
                "changes at", [round(c, 2) for c in ch][:80], "max gap", max(gaps) if gaps else None)
            return
        try:
            img = target.grabFramebuffer().scaled(96, 48)
        except RuntimeError:
            return
        state["grabs"] += 1
        h = hashlib.md5(bytes(img.constBits())).hexdigest()
        if h != state["last"]:
            state["last"] = h
            state["changes"].append(t)
    timer.timeout.connect(tick)
    timer.start(50)
    watch.keep = timer


def real_drag(target, start, dx, seconds):
    """Drag with window system mouse events (tests/drag_events.c, HDC_REALDRAG=1) and log how
    often the viewport widget drew a frame, a second at a time, without reading its pixels."""
    import re, subprocess
    # Do not take the mouse from someone using the computer
    hid = subprocess.run(["ioreg", "-c", "IOHIDSystem"], capture_output=True, text=True).stdout
    idle = re.search(r'"HIDIdleTime" = (\d+)', hid)
    if not idle or int(idle.group(1)) / 1e9 < 60:
        log("real drag skipped: the computer was used in the last minute")
        return
    # A Houdini started from a script is not the active application, bring it to the front
    subprocess.run(["osascript", "-e", 'tell application "System Events" to set frontmost of '
                    '(first process whose unix id is %d) to true' % os.getpid()], capture_output=True)
    top = target.window()
    top.raise_(); top.activateWindow()
    QtWidgets.QApplication.instance().processEvents()
    g = target.mapToGlobal(QtCore.QPoint(int(start[0]), int(start[1])))
    frames = []
    t0 = time.time()

    def swapped():
        frames.append(time.time() - t0)
    target.frameSwapped.connect(swapped)
    proc = subprocess.Popen([os.environ["HDC_DRAG_TOOL"], str(os.getpid()), str(g.x()), str(g.y()),
                             str(dx), str(seconds)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)
    timer = QtCore.QTimer()

    def done():
        if proc.poll() is None or time.time() - t0 < seconds + 3.0:
            return
        timer.stop()
        target.frameSwapped.disconnect(swapped)
        per = [sum(1 for f in frames if s <= f < s + 1) for s in range(int(seconds) + 3)]
        log("real drag", proc.stdout.read().strip(), "frames per second", per)
    timer.timeout.connect(done)
    timer.start(200)
    real_drag.keep = (timer, proc)


def drag(target, button, start, delta, steps=20, modifiers=QtCore.Qt.NoModifier):
    """Press at start (widget points), move by delta in steps, release. The events go to the
    top level QWindow, as the window system's would, which passes them to the widget."""
    top = target.window()
    win = top.windowHandle()
    top.raise_(); top.activateWindow()
    QtWidgets.QApplication.instance().processEvents()

    class Spy(QtCore.QObject):
        seen = []

        def eventFilter(self, obj, e):
            if e.type() in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseMove,
                            QtCore.QEvent.MouseButtonRelease):
                Spy.seen.append((type(obj).__name__, obj.objectName(), int(e.type())))
            return False
    spy = Spy()
    QtWidgets.QApplication.instance().installEventFilter(spy)

    def ev(kind, pos, buttons, btn):
        local = target.mapTo(top, QtCore.QPoint(int(pos[0]), int(pos[1])))
        g = top.mapToGlobal(local)
        return QtGui.QMouseEvent(kind, QtCore.QPointF(local), QtCore.QPointF(g), btn, buttons, modifiers)
    app = QtWidgets.QApplication.instance()
    # One event per timer tick, so Houdini's own event handling runs between them
    events = [ev(QtCore.QEvent.MouseMove, start, QtCore.Qt.NoButton, QtCore.Qt.NoButton),
              ev(QtCore.QEvent.MouseButtonPress, start, button, button)]
    for i in range(1, steps + 1):
        pos = (start[0] + delta[0] * i / steps, start[1] + delta[1] * i / steps)
        events.append(ev(QtCore.QEvent.MouseMove, pos, button, QtCore.Qt.NoButton))
    end = (start[0] + delta[0], start[1] + delta[1])
    events.append(ev(QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.NoButton, button))
    timer = QtCore.QTimer()

    def step():
        if not events:
            timer.stop()
            app.removeEventFilter(spy)
            got = {}
            for k in Spy.seen:
                got[k] = got.get(k, 0) + 1
            log("events", sorted(got.items())[:4])
            return
        app.sendEvent(win, events.pop(0))
    timer.timeout.connect(step)
    timer.start(40)
    drag.keep = (timer, spy)


def snap(viewer, name):
    vp = viewer.curViewport()
    fs = viewer.flipbookSettings().stash()
    fs.frameRange((hou.frame(), hou.frame()))
    fs.outputToMPlay(False)
    fs.output(os.path.join(OUT, "%s_%s.png" % (TAG, name)))
    viewer.flipbook(vp, fs)


def run():
    try:
        viewer = setup()
    except Exception as e:
        log("setup failed", repr(e)); hou.exit(suppress_save_prompt=True); return
    vp = viewer.curViewport()
    ctx = {}

    def target():
        ctx["target"] = viewport_target(viewer)
        return ctx["target"]

    def ball_point():
        """The ball's centre in target widget points (y down)."""
        s = vp.mapToScreen(hou.Vector3(-1, 1, 0))
        ratio = vp.size()[2] / ctx["target"].width()
        h = vp.size()[3]
        return (s[0] / ratio, (h - s[1]) / ratio)

    def find():
        ctx["target"] = viewport_target(viewer)
        t = ctx["target"]
        log("target", t and (t.width(), t.height(), t.devicePixelRatioF()), "viewport", vp.size())

    def home():
        vp.frameAll()
        log("home", json.dumps(camstate(vp)))

    def select():
        viewer.setCurrentSceneGraphSelection(os.environ.get("HDC_SELECT", "/World/geo/ball").split(","))
        log("selection", viewer.currentSceneGraphSelection())

    def view_state():
        viewer.enterViewState()
        log("state", viewer.currentState())

    def pan():
        log("before pan", json.dumps(camstate(vp)))
        drag(target(), QtCore.Qt.MiddleButton, ball_point(), (120, 0))

    def tumble():
        log("before tumble", json.dumps(camstate(vp)))
        drag(target(), QtCore.Qt.LeftButton, ball_point(), (100, 0))

    def tumble_bg():
        log("before tumble_bg", json.dumps(camstate(vp)))
        t = target()
        drag(t, QtCore.Qt.LeftButton, (20, t.height() - 20), (100, 0))

    def tumble_long():
        """A 3 s tumble, watched until 3 s after the release: how live is the image?"""
        t = target()
        x, y = ball_point()
        if os.environ.get("HDC_REALDRAG"):
            real_drag(t, (x, y), 300, 3.0)
            return
        watch(t, "tumble_long", 6.0)
        drag(t, QtCore.Qt.LeftButton, (x, y), (300, 0), steps=75)

    def after():
        log("after", json.dumps(camstate(vp)))

    def probe():
        target()
        x, y = ball_point()
        ratio = vp.size()[2] / ctx["target"].width()
        try:
            r = vp.queryWorldPositionAndNormal(int(x * ratio), int(vp.size()[3] - y * ratio))
            log("ball probe", [round(v, 3) for v in r[0]])
        except Exception as e:
            log("probe failed", repr(e))

    todo = [("find", find), ("home", home), ("select", select), ("selected", None),
            ("view_state", view_state), ("probe", probe), ("pan", pan), ("after_pan", after),
            ("home2", home), ("probe2", probe), ("tumble", tumble), ("after_tumble", after), ("pan2", pan), ("after_pan2", after), ("home3", home), ("tumble_bg", tumble_bg), ("after_tumble_bg", after),
            ("home4", home), ("tumble_long", tumble_long), ("after_long", after)]
    only = [n for n in os.environ.get("HDC_STEPS", "").split(",") if n]
    if only:
        todo = [t for t in todo if t[0] in only]
    clock = {"t": time.time() + WAIT * 1.5, "i": -1}

    def tick():
        if time.time() < clock["t"]:
            return
        clock["i"] += 1
        if clock["i"] >= len(todo):
            hou.ui.removeEventLoopCallback(tick)
            log("done")
            hou.exit(suppress_save_prompt=True)
            return
        name, f = todo[clock["i"]]
        try:
            if f:
                f()
            snap(viewer, name)
            t = target()
            if t is not None:
                t.grabFramebuffer().save(os.path.join(OUT, "%s_%s_grab.png" % (TAG, name)))
            if ctx.get("stop"):
                clock["i"] = len(todo)
        except Exception as e:
            log("error", name, repr(e))
        clock["t"] = time.time() + WAIT

    hou.ui.addEventLoopCallback(tick)


run()
