"""Loaded instead of the plugin when this Houdini cannot use it.

The package file adds the plugin to HOUDINI_PATH in the builds of the Houdini version it was built
for (@VERSION@). Any other version, or a build where the installer's check failed, gets this
folder instead, so Houdini says why Cycles is missing instead of loading a plugin that was built
against another USD and may crash.
"""
import sys

BUILT_FOR = "@VERSION@"


def _message():
    try:
        import hou
        running = hou.applicationVersionString()
    except Exception:
        running = "this build"
    if running.startswith(BUILT_FOR + "."):
        return ("hdCycles did not pass its check in Houdini %s when it was installed, so Cycles is "
                "not loaded in this build.\nSee ~/Library/Logs/hdCycles/install.log, and run the "
                "hdCycles installer again after a Houdini update." % running)
    return ("This hdCycles plugin is for Houdini %s, but this is Houdini %s, so Cycles is not "
            "loaded.\nInstall an hdCycles package that includes Houdini %s, or build one: in the "
            "hdCycles project folder run\n"
            "  ./build_hdcycles_h22.sh --houdini all --installer\n"
            "See README, \"Houdini updated\"." % (BUILT_FOR, running, ".".join(running.split(".")[:2])))


def _warn():
    msg = _message()
    sys.stderr.write("hdCycles: " + msg + "\n")
    try:
        import hou
        if hou.isUIAvailable():
            import hdefereval
            hdefereval.executeDeferred(lambda: hou.ui.displayMessage(
                msg, severity=hou.severityType.Warning, title="hdCycles"))
    except Exception:
        pass


_warn()
