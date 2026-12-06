#!/usr/bin/env python3
"""Write the notes on what this build changes in Cycles, from the headers of patches/*.patch.

  tools/gen_patch_notes.py --format md|txt --out FILE [--source src/cycles] [--houdini BUILD]

Each patch starts with "Summary: <one plain sentence>", then the technical description, then the
diff. md is PATCHES.md (installed with the patches); txt is the installer's "What's changed" page.
"""
import argparse, datetime, glob, os, re, subprocess

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("--format", choices=("md", "txt"), required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--source", default=os.path.join(HERE, "src", "cycles"))
ap.add_argument("--houdini", default="")
ap.add_argument("--commit", default="", help="Cycles commit, when --source is not a git checkout")
args = ap.parse_args()


def git(*a):
    try:
        return subprocess.run(["git", "-C", args.source] + list(a), capture_output=True, text=True,
                              check=True).stdout.strip()
    except Exception:
        return ""


commit = args.commit or git("rev-parse", "HEAD")
when = git("log", "-1", "--format=%cs", commit) if commit else ""
subject = git("log", "-1", "--format=%s", commit) if commit else ""
built = datetime.date.today().isoformat()

patches = []
for path in sorted(glob.glob(os.path.join(HERE, "patches", "[0-9]*.patch"))):
    if re.search(r" \d+\.patch$", path):  # iCloud copies
        continue
    text = open(path, encoding="utf-8").read()
    head = re.split(r"^(?:diff --git |--- a/)", text, maxsplit=1, flags=re.M)[0].strip()
    files = sorted(set(re.findall(r"^\+\+\+ b/(\S+)", text, flags=re.M)))
    summary = ""
    if head.startswith("Summary:"):
        summary, _, head = head.partition("\n")
        summary = summary[len("Summary:"):].strip()
    lines = head.strip().splitlines()
    title = lines[0].strip() if lines else ""
    title = re.sub(r"^hydra: ", "", title)
    body = "\n".join(lines[1:]).strip()
    name = os.path.basename(path)
    patches.append(dict(num=name[:4], name=name, summary=summary or title, title=title, body=body,
                        files=files))
if not patches:
    raise SystemExit("no patches found")

base = "%s%s" % (commit[:12] or "(unknown commit)", " of %s" % when if when else "")
out = []
if args.format == "txt":
    out.append("What this build changes in Cycles")
    out.append("")
    out.append("hdCycles is Blender's Cycles renderer as a Hydra delegate for Houdini%s. It is built "
               "from Cycles %s with %d patches made for Houdini on the Mac. Built %s."
               % (" " + args.houdini if args.houdini else "", base, len(patches), built))
    out.append("")
    for p in patches:
        out.append("%s  %s" % (p["num"], p["summary"]))
    out.append("")
    out.append("The patches and PATCHES.md, with the technical details of each, are installed in "
               "Library/Application Support/hdCycles.")
else:
    out.append("# Patches in this build")
    out.append("")
    out.append("- Cycles: %s%s (https://projects.blender.org/blender/cycles/commit/%s)"
               % (base, ": " + subject if subject else "", commit))
    if args.houdini:
        out.append("- Houdini: %s" % args.houdini)
    out.append("- Built: %s" % built)
    out.append("- Patches: %d, applied in order with `git apply` (see build_hdcycles_h22.sh)" % len(patches))
    out.append("")
    out.append("| # | What it does |")
    out.append("|---|---|")
    for p in patches:
        out.append("| %s | %s |" % (p["num"], p["summary"].replace("|", "\\|")))
    for p in patches:
        out.append("")
        out.append("## %s %s" % (p["num"], p["title"]))
        out.append("")
        out.append("**%s**" % p["summary"])
        if p["body"]:
            out.append("")
            out.append(p["body"])
        out.append("")
        out.append("`%s` changes: %s" % (p["name"], ", ".join("`%s`" % f for f in p["files"])))
with open(args.out, "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
