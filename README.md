# hdCycles for Houdini 21 and 22 (Apple Silicon)

Blender's Cycles renderer as a Hydra render delegate in Houdini's Solaris, on Apple Silicon Macs,
rendering on the GPU with Metal: viewport, husk and the USD Render ROP, with Cycles render settings,
AOVs, MaterialX, Karma and Cycles materials, lights, volumes, curves and motion blur.

- **Supported:** Houdini 21.0 and 22.0, every build of each. Apple Silicon Macs, macOS 13 or newer.
  Not Intel Macs, Windows or Linux, and not Houdini 20.5 or older.
- **Not affiliated:** this project is not made, endorsed or supported by the Blender Foundation or
  SideFX. Houdini is a trademark of Side Effects Software Inc.
- **License:** Apache License 2.0 (LICENSE); third-party notices in NOTICE.

## Install

Download the `.pkg` from the Releases page, quit Houdini and open it. It installs for your user
only, without a password, and checks the plugin in every Houdini 21.0 and 22.0 it finds (this
compiles the Metal kernels, a few minutes the first time). In Houdini, choose Cycles in the Solaris
viewport's renderer menu, or render with `husk -R HdCyclesPlugin`.

The installer is not signed. macOS blocks it the first time: open System Settings > Privacy &
Security and click Open Anyway next to the message about it (on macOS 14 and older, right-click the
package and choose Open). To remove hdCycles, open `Uninstall hdCycles.command` in
`~/Library/Application Support/hdCycles`.

## Building it yourself

The build script builds the plugin against Houdini 22.0 (USD 26.05, Python 3.13) and Houdini 21.0
(USD 25.05, Python 3.11). One build serves every build of its Houdini version: all 21.0 builds (and
all 22.0 builds) ship the same USD, Python, MaterialX, OpenImageIO and OpenVDB libraries.
Tested (all tests pass, Metal): Houdini 22.0.459 and 21.0.440, 21.0.512, 21.0.671 and 21.0.792 with
the plugin built with 21.0.792.

### Requirements

Apple Silicon Mac, Xcode, CMake, Python 3, git, git-lfs (`brew install git-lfs`) and a Houdini 21.0
or 22.0. Built with macOS 27.2.1, Apple clang 21 and CMake 4.5.1.

### Build

    ./build_hdcycles_h22.sh
    ./build_hdcycles_h22.sh --houdini all --installer

The first builds for the newest Houdini 22.0 in `/Applications/Houdini`; `--houdini 21.0` takes the
newest 21.0 build, `--houdini 21.0.792` (or a folder) a given build, `--houdini list` shows them.
`--houdini all` builds once for each supported version that is installed (its newest build) and with
`--installer` makes one installer for all of them. Options: `--houdini`, `--prefix`, `--workdir`,
`--commit`, `--libs`, `--jobs`, `--skip-precompile`, `--skip-test`, `--installer`, `--force`. A rerun
undoes the script's own patches and reapplies them. It stops if it finds other edits in `src/cycles`,
and it deletes nothing else. It ends with a husk render on Metal.

Layout: `src/cycles` (source, with the precompiled libraries in `src/cycles/lib/macos_arm64`),
`build/`, `dist/houdini` (installed package), `package/cycles.json`, `patches/`, `test/`, `logs/`.
`dist/HOUDINI_BUILD` and `dist/BUILD_INFO.txt` record the Houdini build (and its Python and USD) it
was built with. Houdini 21.0 builds go to `build-21.0/`, `dist-21.0/` and `package-21.0/` (logs
`logs/*-21.0.log`), so both versions sit side by side.

## Houdini updated

A plugin works in every build of the Houdini version it was built for: its package file adds it
when `houdini_version` is at least that version and below the next one (`>= '21.0' and < '21.1'`).
A Houdini update within the version (21.0.792 to 21.0.8xx) keeps working; run the installer again
so that it checks the new build too. In another version, for example 22.5, Houdini shows a message
that hdCycles was built for another version and Cycles is not in the renderer menu; husk does not
list it. That version needs its own build: add it to `SUPPORTED` in `build_hdcycles_h22.sh`, then

    ./build_hdcycles_h22.sh --houdini all --installer

and fix what the build or the tests report.

## Install the package

Quit Houdini first.

    cp package/cycles.json ~/Library/Preferences/houdini/22.0/packages/cycles.json
    cp package-21.0/cycles.json ~/Library/Preferences/houdini/21.0/packages/cycles.json

`dist/houdini` is self-contained. If you move it, edit `CYCLES_ROOT` in cycles.json.

## Installer

`tools/make_installer.sh --dist dist --dist dist-21.0` (or `--houdini all --installer`) makes
`dist_installer/hdCycles-H21.0-H22.0-<date>-arm64.pkg`. It installs for the current user, without a
password, into `~/Library/Application Support/hdCycles/houdini<version>` (one folder per Houdini
version). It finds every Houdini of those versions: in `/Applications/Houdini`, anywhere else
Spotlight knows of, and the root in `HDCYCLES_HOUDINI` (several separated by `:`). For each build
it renders a small scene with husk, which also compiles the Metal kernels (a few minutes the first
time). It then writes `cycles.json` into each version's preferences (an existing one becomes
`cycles.json.backup-<date>`). A build where the check fails is left out of the package file and
shows a notice; the other builds and versions are set up anyway, and the install only fails when no
build works. When a version's `packages` folder cannot be written (another installer may have
made it as root), the same settings go into a marked block in that version's `houdini.env`
(backed up first; the uninstaller removes the block). A version that is not installed is skipped (run the installer again after installing
it). It stops when Houdini is using the plugin. Logs: `~/Library/Logs/hdCycles/` (`install.log` says
which builds were found and checked). To compile the kernels again, for example after a macOS update,
open `Precompile Metal Kernels.command` in the install folder.

The Installer shows what the patches change (from the `Summary:` line of each patch, by
`tools/gen_patch_notes.py`) and installs `PATCHES.md`, `patches/` and `BUILD_INFO.txt` (Houdini, Python,
USD, Cycles commit, build date) into the install folder. Start a new patch with a `Summary:` line.

It is not signed. After the first attempt to open it, allow it in System Settings > Privacy & Security >
Open Anyway (right-click > Open is enough on macOS 14 and older). Remove it with `Uninstall hdCycles.command` in the install
folder; `tools/uninstall.sh --cache` there also deletes the kernel cache. On a Mac that uses
`dist`, installing replaces its cycles.json: restore the backup to go back.

The package has no paths of the Mac it was built on: the plugin's only rpath is its own `lib`
folder, Houdini's libraries come from the Houdini that loads it (patch 0033), and
`make_installer.sh` refuses a package that contains the builder's home folder or an absolute rpath.
What another Mac needs: Apple Silicon, macOS 13 or newer, any build of Houdini 21.0 or 22.0
(anywhere; the Installer warns when none is in `/Applications/Houdini`), and Houdini's preferences
in the standard place (`~/Library/Preferences/houdini/<version>`, where the package file goes; with
`HOUDINI_USER_PREF_DIR` set elsewhere, copy `houdini<version>/packages/cycles.json` there). No Xcode is needed: macOS compiles the Metal
kernels itself.

## CPU or Metal

Choose Device on the Cycles Render Settings LOP: CPU, GPU (Metal, the default) or Package default.
The viewport restarts the render when it changes. Package default uses `CYCLES_DEVICE` from
cycles.json (`METAL`), which overrides one set in the shell; with none, Cycles uses the CPU.

The build compiles the Metal kernels, with and without motion blur (about 2.5 minutes a set on an M3 Max),
into `~/.cache/cycles/kernels`. After a macOS update run `tools/precompile_metal.sh` again, or the next
render compiles them. Only the intersection kernels of MetalRT stay in the system's own cache. Each scene
also gets faster kernels of its own in the background while it renders.

## Cycles Render Settings (LOP)

`dist/houdini/otls/cycles_rendersettings.hda`, generated from Cycles' `integrator.cpp` by
`tools/build_hda.py`. It loads through the package and is in the LOP Tab menu under Cycles. It
creates a RenderSettings prim, a multi-part EXR RenderProduct and RenderVars, and by default makes
the prim the stage's render settings.

- **Main:** device, settings prim, camera, resolution, stage default, Author All (otherwise only values
  that differ from the Cycles defaults are authored).
- **Rendering:** samples, time limit, seed, adaptive sampling, light tree, clamping, caustics.
- **Light Paths:** bounces, AO, light and lobe toggles. The bounce defaults are Karma's ray limits
  (diffuse 1, glossy 4, transmission 4, volume 0, at most 12 in all) rather than Blender's 7, so scenes
  light as in Karma (patch 0031); raise them on the Cycles Render Settings LOP for more indirect light. **Volumes:** ray marching.
- **Film:** exposure (beauty and light AOVs), pixel filter and width (Cycles' default is box 1;
  Blender's is Blackman-Harris 1.5), transparent background and glass, mist start, depth and falloff,
  alpha threshold of data AOVs. Attributes are `cycles:film:*`.
- **Path Guiding:** has no effect; this build has path guiding off.
- **Motion Blur:** on/off (off by default), motion steps (odd), deformation blur. The shutter is the
  camera's `shutter:open` / `shutter:close`.
- **Denoise:** OpenImageDenoise (the only denoiser on macOS).
- **AOVs/Output:** picture path, preset buttons (Beauty, Light, Data, All, None), one toggle per
  AOV and Light Groups. See AOVs below.
- **Viewport:** only the Solaris viewport uses these, husk ignores them. Pixel Size (1, 2, 4 or Auto = 2 on
  Retina; changing it restarts the viewport render), Start at Low Resolution, Viewport Samples (0 = Samples)
  and Viewport Denoise (as the Denoise tab, off or on).
- **Advanced:** CPU threads, sample offset, sampling pattern, scrambling.

Device and threads apply when the renderer starts; `UsdRenderers.json` makes Houdini restart it when
they change. Not exposed (internal, or set by samples/sample offset): aa_samples,
use_sample_subset, sample_subset_offset, sample_subset_length, and the pixel jitter sockets.

## AOVs

RenderVar `sourceName` with `sourceType = "raw"`. husk uses `driver:parameters:aov:name`, so keep it
the same. A `cycles:` prefix is also accepted.

- Light: `color`, `diffuse_direct`, `diffuse_indirect`, `diffuse_color`, the same three for `glossy_`
  and `transmission_`, `volume_direct`, `volume_indirect`, `emission`, `background`, `ao`.
- Data: `albedo`, `normal`, `denoising_albedo`, `denoising_normal`, `roughness`, `uv`, `depth`,
  `position`, `mist`, `motion`, `primId`, `instanceId` (-1 except on point instancer instances; both
  exact at edges).
- Light groups: `lightgroup_<name>` (or `lightgroup:<name>`). Put the string attribute
  `inputs:cycles:lightgroup = "<name>"` on lights, or `cycles:lightgroup`; the Light and Object
  Properties LOPs author it, for emissive objects too.
- `shadow_catcher` (not in the presets): multiply it over the plate.

Beauty = (direct + indirect) * color for diffuse, glossy and transmission, plus volume, emission and
background. With denoising on only the beauty is denoised, so the sum differs.

Limits: Cycles has no shadow pass (only shadow catcher). `motion` is in pixels: RG is the previous
position minus the current one, BA the current minus the next. It is zero when motion blur is on. `uv` needs `st` texture coordinates on the mesh. `mist` is
set on the Film tab. `albedo` and `denoising_albedo` are the same pass; request one.

Motion comes from transform samples, point samples or `velocities` (which win over samples). Object
motion works for meshes, instances, points and curves; lights do not move within the shutter, and a
changing field of view is not blurred.
Light groups are not denoised.

**Cryptomatte:** turn on Object, Material or Asset in the AOVs (`CryptoObject`, `CryptoMaterial`,
`CryptoAsset`); Cryptomatte Levels is the number of ids per pixel. husk writes a preview layer, the ranks
(`CryptoObject00` and so on) and the manifest into the EXR. Names are prim paths; all copies of a point
instancer share the prototype's name, unless Cryptomatte Per Instance (`cycles:cryptomatte_instances`,
patch 0036) is on: then each copy is the prototype's path and its instance index,
`/World/inst/proto[42]`, the index of the `instanceId` AOV, so single pieces (RBD debris) can be
picked in comp. The asset is the parent prim's path, or Asset Name of the Object
Properties LOP. Checked against the specification (hashes, ids, coverage), not in Nuke itself.

## Materials

A material uses the first of `outputs:cycles:*`, MaterialX on `outputs:mtlx:*`, `outputs:kma:*` (Karma
Material Builder) or `outputs:*`, then UsdPreviewSurface.

- **MaterialX:** standard_surface, OpenPBR, glTF PBR, UsdPreviewSurface, disney_principled,
  surface_unlit, mix of surfaces and displacement (true displacement plus bump; needs enough geometry).
  Most pattern nodes: images (UDIM, tiled, triplanar with one file), normal and bump maps, math, color,
  conditionals, ramps, primvars, noise. Noise patterns differ from Karma's. An unsupported node prints a
  warning and is zero; an unsupported surface falls back to the preview material.
- **Karma Material Builder (patch 0022):** `kma_hair` and `kma_fur` (Principled Hair, melanin),
  `kma_volume` and the pyro shader (Volume Coefficients), `kma_ramp`/`kma_rampconst`, curveadjust,
  hex tiling (`kma_color_hextiling`, `hextiledimage`), AO, curvature, rounded edge, ray switch, melanin
  and Voronoi. Other MaterialX nodes made of a nodegraph, such as Houdini's uniform and Catmull-Rom
  ramps, are expanded from `$HFS/houdini/materialx`. A material may have only a volume.
- **Not converted:** BSDF building blocks (`surface` with `layer` and so on), time and frame.  A volume
  whose shader reads no field (a constant density) renders over the active voxels of its density
  field, as in Karma (patch 0029).
- **Matches Karma (patch 0027):** standard_surface sheen uses Karma's Conty-Kulla ("Charlie") sheen,
  OpenPBR fuzz Cycles' microfiber sheen, OpenPBR coat darkens the base, and image files with straight
  alpha (PNG, TGA) are premultiplied as Karma reads them. Measured within 5% of Karma XPU. The first
  render after installing recompiles the Metal kernels once (about 12 minutes).
- **Without a material (patch 0028)** a prim looks as in Karma: 0.42 x displayColor (vertex,
  constant or per instance; white without one) under a dielectric specular of roughness 0.7, fading
  toward grazing angles as Karma's does. Within 3% of Karma on spheres and floors (patch 0031).
- **Specular like Karma XPU (patch 0031):** dielectric specular of the MaterialX surfaces, UsdPreviewSurface
  and the default material uses Schlick's Fresnel, as Karma XPU does (the exact Fresnel was up to 25%
  brighter on rough surfaces away from normal incidence). standard_surface metals use the conductor of
  Gulbrandsen's artistic IOR from base and edge color, as standard_surface does (Cycles' F82 metal was
  15-30% darker toward the edges); with a coat, thin film or opacity the Principled BSDF's metal stays.
- **.rat textures (patch 0028):** Cycles cannot read Houdini's .rat files, so each one is converted once
  with Houdini's `iconvert` into a TIFF of the same bit depth in `~/Library/Caches/hdCycles/rat` (UDIM
  tiles too). Cube environment maps (`isixpack`) are not converted; use a latlong image for a dome.
- **Differences from Karma:** a mesh without normals stays faceted (0005).
- **Cycles Material LOP** (`otls/cycles_lops.hda`): Principled, Glass, Emission or Principled Volume with
  optional textures and assignment. Use it for volumes, which MaterialX does not cover.

## Object and light properties

`Cycles Object Properties` and `Cycles Light Properties` LOPs (Cycles in the Tab menu). Only values that
differ from the defaults are authored, unless Author All is on.

- **Object** (`primvars:cycles:object:*`, constant, inherited from parents): `visible_camera`,
  `visible_diffuse`, `visible_glossy`, `visible_transmission`, `visible_volume_scatter`,
  `visible_shadow`, `holdout`, `shadow_catcher`, `lightgroup`, `asset_name`,
  `shadow_terminator_geometry_offset`, `shadow_terminator_shading_offset`, `ao_distance`,
  `caustics_caster`, `caustics_receiver`.
- **Light** (`inputs:cycles:*`): `lightgroup`, `visible_*` (no shadow), `use_mis`, `max_bounces`,
  `use_caustics`, `spread` and `portal` (rect and disk). Cast Shadow is `inputs:shadow:enable`. As in Karma
  the camera sees a light, domes included, only with Render Light Geometry
  (`karma:light:renderlightgeo`) on or `inputs:cycles:visible_camera`; an unseen dome leaves the
  background empty (alpha 0) (patch 0028).
- Without a `shadow_catcher` AOV the shadow goes into the beauty (and its alpha when the background is
  transparent); with one the beauty holds no shadow.
- Not tested: shadow caustics.

## Volumes

OpenVDB volumes (`OpenVDBAsset` fields) render, including per-frame files. Use a
`cycles_principled_volume` on `outputs:cycles:volume`; without a material a default one is used. Set
`temperature_attribute = "temperature"` and `blackbody_intensity` for fire, or connect a
`cycles_attribute` (`flame`) to `emission_strength`. Grids missing from a file read as zero, but a field
the Volume prim does not have keeps Cycles' default. Velocity blur uses `vel`, `v` or `velocity`
(units/s). With long shutters or fast volumes the default sampling shows blocky edges; turn on Ray
Marching on the Volumes tab. Houdini's own field3d volumes and points-based gaussians are not read.

## Lights

Sphere, rect, disk, distant and dome lights match Karma's brightness (measured within 0.1%).
Cylinder lights, which Cycles lacks, are a prism of 16 rect lights around the axis (patch 0026),
within 1% of Karma.

## Light linking

A light's Light Link and Shadow Link collections (Light LOP, Light Linker LOP, or
`collection:lightLink` / `collection:shadowLink`) choose which objects it lights and which cast its
shadows, also for native instances (patch 0024). Individual point instancer instances have no prim
path, so they follow their prototype. Cycles allows 63 different combinations of light links (and 63 of
shadow links). Past that, the objects left over are lit (shadowed) by every light: the plugin prints
`hdCycles ERROR: light linking: ...` and husk exits with code 1 before rendering, so the farm fails
the frame instead of passing a wrong one (patch 0037). Light Linking Overflow = Warn in the Cycles
Render Settings LOP (`cycles:light_linking_overflow = "warn"`) prints the error and renders. The
viewport always renders.

Point instancer primvars with `instance` interpolation (displayColor, Cd, any float, vector or color)
reach the prototype's material through a primvar reader, per instance (patch 0025), unless the
prototype has a primvar of the same name.

## Curves and hair

Curves keep their USD shape (patch 0023): bspline (Houdini's default for hair), bezier and catmullRom
with any wrap are resampled onto Cycles' Catmull-Rom curves, two keys a segment (six for bezier), and
linear curves are Cycles' linear tubes. Cubic curves are round tubes with round ends, as in Karma
(patch 0030). Curve Shape in the Cycles Render Settings LOP (`cycles:curve_shape`, patch 0035) makes
them flat ribbons facing the camera instead, Blender's "Strand" shape, which looks the same at hair
widths and renders about 15% faster for hair and fur. A constant primvar `cycles:curve_shape`
("thick" or "ribbon") overrides it for one object. The shape never depends on the number of curves,
so an object keeps it on every frame and in every Deadline chunk.

## Known limits

- OSL is off in Cycles' Houdini builds.
- Only the render settings the delegate publishes are exposed.
- UsdPreviewSurface follows MaterialX's graph, which Karma renders (patch 0028): single scattering
  GGX specular, and `opacity` in the default `opacityMode` "transparent" is a smooth refraction with
  the IOR (alpha stays 1); `opacityMode` "presence" is coverage (alpha) and `opacityThreshold` > 0 a
  hard cutout. A colored `specularColor` is scaled by its mean over its maximum, as Karma XPU does.
  Closed objects with opacity render within 8% of Karma. Open surfaces differ: Karma drops light that
  refracts into a single sided surface and never leaves it (a quad with opacity 0.5 shows only half
  its diffuse), Cycles shows what is behind. `occlusion` and `displacement` are ignored.
- Texture color from files with straight alpha (PNG, TGA) is premultiplied, as in Karma: sRGB images
  in sRGB before they are decoded (patch 0028), others as they are (0027). `sourceColorSpace` raw,
  sRGB and auto are honored.
- Very rough dielectric specular (roughness 0.8 and above) at grazing angles is still up to 25%
  brighter than Karma's; at roughness 0.5 and below it is within 7% (patch 0031).
- Karma Volumes that scatter their own emission come out about 25% brighter than in Karma.
- Karma XPU renders MaterialX glTF PBR materials grey in Houdini 22.0.459; Cycles renders their
  colors, so those differ from Karma by design.
- Catmull-Clark and bilinear meshes are always subdivided, as Karma does: the viewport passes no
  subdivision level, so it gets husk's (8, adaptive to one pixel) (patch 0028). Polygon meshes from
  SOPs are `none` and stay as they are; spheres, cubes and other implicit prims become subdivided
  meshes, so they are round in the viewport too.
- The standalone `dist/cycles` executable is not usable (it cannot find Houdini's libraries).

## Troubleshooting

- **Implicit prims missing (black, zero alpha):** patch 0003 fixes this. To compare, run one
  command with `USDIMAGINGGL_ENGINE_ENABLE_SCENE_INDEX=0`. Do not set it globally; it affects other
  delegates.
- **`kernel.metal file not found`:** wrong `CYCLES_ROOT`, or `houdini/source` is missing.
- **Cycles not listed:** run `husk --list-renderers` and check cycles.json.
- **Deadline:** see Render farm. `HOUDINI_PACKAGE_DIR` adds a folder to the prefs packages folder, and one
  that does not exist is harmless.
- **Faceted or smooth mesh:** `none` and `bilinear` meshes are faceted unless they carry normals
  (patch 0005). Face-varying and uniform normals are used (patch 0010). Normals added or removed on a
  live mesh may need a topology edit to change smoothness.
- **Logs:** `CYCLES_LOGGING=1 CYCLES_LOGGING_LEVEL=debug`.
- **Materials:** `HDCYCLES_DUMP_GRAPHS=<folder>` writes every converted shader graph there as a .dot file.
- **Framing (wrong part of the view, crop, pan):** `HDCYCLES_DEBUG_CAMERA=1` prints the render settings
  and, when it changes, the display and data window, window policy and Cycles view plane to stderr. The
  Cycles camera covers exactly the data window (patch 0016). husk's `dataWindowNDC`,
  `pixelAspectRatio` and `aspectRatioConformPolicy` are honored.
- **Viewport navigation:** Houdini's tumble pivot and pan speed come from the `depth` AOV, Cycles' camera
  distance, which UsdRenderers.json declares as `"depthstyle": "linear"` (patch 0020; the NDC depth of
  patch 0017 put the pivot at the camera).
- **Selection highlighting:** Houdini draws the outline of selected prims and instances from the
  `primId` and `instanceId` AOVs, only with `"needsselection": true` in UsdRenderers.json. Both come
  from Cycles' object id pass, which the first sample writes, so edges are exact (patch 0020).
- **Viewport speed:** `HDCYCLES_DEBUG_CAMERA=1` also prints Hydra executes per second (with the time
  spent in them and the longest wait between two), session resets and each display update (copy time
  of each AOV, time from reset to first image). Houdini hands the delegate no GPU device (HgiNull) and
  reads the AOVs with `Map()`, so the image goes through the CPU; the AOVs are copied in parallel,
  7-10 ms per update at 2208x852 and 27-44 ms at 3692x1510. The viewport renders without tiles
  (patch 0032; a viewport over 2048x2048 pixels used to render its halves one after the other).
  While the camera moves, each mouse move resets the render; the quick low resolution pass after a
  reset is always finished and shown (patch 0021), 25-40 ms after the camera change at 2208x852. In
  the same scripted drag Cycles drew 11-21 viewport frames a second in a maximized viewer and Karma
  XPU 4-9, and Houdini got through the drag in 6 s with Cycles and 33 s with Karma XPU. The first image after the
  viewport has been idle takes 0.2-0.4 s, mostly the GPU waking up; edits of materials, lights and
  render settings take the same path. `HDCYCLES_PIXEL_SIZE=2` renders the
  viewport at half resolution (Blender's automatic setting on Retina displays);
  `HDCYCLES_RESOLUTION_DIVIDER=0` turns off the coarse first image after a camera change. Set them in
  cycles.json (`env`) or the shell. `tests/viewport_check.sh` drives a Houdini window and saves frames;
  with `HDC_SCRIPT=viewport_interact.py` it drags the view with Qt mouse events and logs the
  camera and pivot, and saves what the viewport shows (`*_grab.png`, with the selection outline).
  `HDC_NOWATCH=1` counts the frames the viewport draws during `tumble_long` instead of grabbing them,
  `HDC_MAXIMIZE=1` maximizes the viewer, and `HDC_REALDRAG=1` drags with window system events
  (`tests/drag_events.c`; needs the Accessibility permission, an unlocked screen and a minute
  without use of the computer, and moves the cursor for 3 s).
- **Very dim distant light:** small `angle` values need `inputs:normalize = 1`.

## Render farm

Workers must be Apple Silicon Macs with a Houdini of the version the plugin was built for. The package is
off on other systems (`"enable": "houdini_os == 'macos'"`), so Linux or Windows workers that see the
same package folder skip it.

    tools/make_farm_package.sh /path/on/share/cycles

copies the plugin with a package that finds it next to itself. On the worker set
`HOUDINI_PACKAGE_DIR=/path/on/share/cycles/packages` (several folders are separated by `:`), then run
`tools/precompile_metal.sh <Houdini Resources> <packages folder>` once as the user the worker runs as.
It wins over a cycles.json in the worker's prefs. Render with `husk -R HdCyclesPlugin -f <first> -n <count> file.usd` or the USD Render
ROP; husk exits non-zero when the plugin, the file or the output folder is missing. `$F` in Output
Picture and animated settings are written as time samples. Not tested with Deadline itself.

## Tests

    tests/run_tests.sh [--device metal|cpu|both] [--only shapes,film] [--update] [--package DIR] [--houdini RES]

Renders 20 cases (the scenes in `test/`, built with the Cycles LOPs) at 320x212 with husk and compares
every AOV with `tests/reference`; about 100 s per device. The references were made on Metal, and CPU must match within
the same limits. After an intended change of the look, check the images and run `--update`. Then
`tests/framing_test.py` checks crops (`dataWindowNDC`), aperture offsets, conform policies and pixel aspect
against renders of equivalent plain cameras (no references), and `tests/ids_test.py` checks that
`primId` and `instanceId` of a point instancer are exact, `tests/fps_test.py` that velocity motion blur
has the right length at 24, 25 and 30 fps (husk passes the stage's frame rate as `houdini:fps`, the
Solaris viewport Houdini's $FPS), and `tests/light_link_overflow_test.py` that too many light linking
combinations stop husk with an error.

    tests/viewport_karma.sh [OUT] [scene ...]

Opens a Houdini window (throwaway prefs; it closes itself), looks at test scenes through `/World/cam`
in the Solaris viewport with Cycles and with Karma XPU, saves both flipbook frames and compares them in
40-pixel cells (`tests/viewport_compare.py`): a scene passes when the median cell differs by at most
0.02 and 95% of them by at most 0.06 in display values. `OUT/vp_<scene>_compare.png` shows Cycles,
Karma and 4x their difference. About 15 minutes for the 9 default scenes.
