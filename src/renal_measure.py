"""
renal_measure — Stage 8 measurement engine for the renal CT reporting pipeline.

Deterministic. No learned parameters. Reads a CT volume and the stored
production kidney mask and returns a versioned structured-findings object.

Design rules
  1. Measure first, write second. Every value that may appear in a report is
     computed here, together with its canonical display string, before any
     text exists. The template (stage 10) and the verifier (stage 11) import
     the same formatting functions, so they cannot disagree about "11.2 cm".
  2. The phase gate bounds what may be claimed. The engine computes the scan
     phase itself (rule v4) and records which findings are licensed.
  3. A measurement that is physically meaningless in a phase is not computed
     there. It is recorded as null with a reason, rather than computed and
     filtered later — calculi on enhanced parenchyma, or focal hypoattenuation
     on unenhanced parenchyma, would be noise with a number attached.
  4. Connected-component features (largest sinus fluid body, focal hypo-
     attenuation) threshold a Gaussian-smoothed copy of the HU and remove
     speckle by morphological opening. On real CT, noise shatters a raw
     -20..25 HU band into thousands of fragments (engine 8.1.0 found 1,500+
     per kidney). The validated sinus band fractions stay on raw HU.
  5. Kidney selection, parenchymal core and sinus derivation replicate the
     production pass (feature version 2) exactly, so the engine regression-
     tests against merlin_features.parquet.
"""
from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP

import numpy as np
import nibabel as nib
from nibabel.orientations import (io_orientation, axcodes2ornt, ornt_transform,
                                  apply_orientation, inv_ornt_aff)
from scipy import ndimage as ndi
from skimage.morphology import convex_hull_image
from skimage.measure import marching_cubes, mesh_surface_area

ENGINE_VERSION  = "8.3.4"
SCHEMA          = "renal-findings/1"
FEATURE_COMPAT  = 2            # production-pass feature version replicated here

# --- kidney selection (identical to the production pass) ----------------
MIN_KIDNEY_ML   = 20.0
MIDLINE_BAND    = 0.07         # |x_frac - 0.5| below this = midline structure

# --- sinus density bands (HU, half-open [lo, hi)) -----------------------
BANDS = {"fat": (-1e9, -20.0), "fluid": (-20.0, 25.0),
         "soft": (25.0, 100.0), "high": (100.0, 1e9)}

# --- phase gate v4 ------------------------------------------------------
P75_CONTRAST    = 90.0
P75_NATIVE      = 60.0
ML_GUARD        = 400.0
CLAIMS = {                     # finding -> phases in which it may be asserted
    "calculi":        ("native",),
    "hydronephrosis": ("native", "contrast"),
    "cyst":           ("contrast",),
    "mass":           ("contrast",),
}

# --- candidate searches -------------------------------------------------
STONE_HU        = 130.0        # native only
STONE_MIN_VOX   = 3
FOCAL_LO_HU     = -10.0        # contrast only: fluid-density focus in parenchyma
FOCAL_HI_HU     = 25.0
FOCAL_MIN_ML    = 0.1
FLUID_MIN_ML    = 0.05         # sinus fluid bodies smaller than this are noise
SMOOTH_SIGMA_MM = 1.0          # Gaussian denoise before band-thresholding components
ROUND_SPHERICITY = 0.6         # a focus below this is branching (calyx), not a cyst
MIN_PRINT_MM    = 10.0         # below this equivalent diameter: "too small to characterise"
SEED_MIN_VOX    = 5            # smallest detection seed worth growing
SEARCH_MM       = 25.0         # a focus still growing this far past its seed is branching
GROW_DEPTH_MM   = 3.0          # growth stays this far inside the mask surface (partial-volume shell)
GROW_FLOOR_HU   = -30.0        # growth never enters fat-density voxels
MAX_ELONGATION  = 1.45         # longest extent / equivalent diameter (1.45 = a 1.75:1 ellipsoid; two touching equal spheres = 1.59)
NECK_MM         = 4.0          # ball radius: necks and tails thinner than ~8 mm are cut off a focus
TRIM_KEEP_FRAC  = 0.5          # the cut body must hold at least this share of the grown region
RESTORE_MM      = 1.6          # rim given back to the cut body (opening shaves a discrete grid)
SINUS_NEAR_MM   = 3.0          # audit only: a focus surface voxel this close to the renal sinus "touches" it
SINUS_DEEP_MM   = 5.0          # audit only: sinus voxels this far inside the kidney outline (not notches)
CORTEX_REACH_MM = 5.0          # a reportable focus must come this close to the outer renal surface
FRAGMENT_HU_TOL = 40.0         # rejected same-side part within this of the kidney
MAX_LISTED      = 20

SIDE_WORD = {"R": "right", "L": "left", "M": "midline"}
AXIS_NAME = ("R-L", "A-P", "S-I")


# =======================================================================
# Canonical display — the single source of truth for report text
# =======================================================================
def _q(x: float, places: int) -> str:
    """Round half-up (not banker's rounding) and render without exponent."""
    step = Decimal(1).scaleb(-places)
    return str(Decimal(repr(float(x))).quantize(step, rounding=ROUND_HALF_UP))

def fmt_length_cm(mm: float) -> str:  return f"{_q(mm / 10.0, 1)} cm"
def fmt_volume_ml(ml: float) -> str:  return f"{_q(ml, 0)} mL"
def fmt_hu(hu: float) -> str:         return f"{_q(hu, 0)} HU"
def fmt_small_cm(mm: float) -> str:   return f"{_q(mm / 10.0, 1)} cm"
def fmt_stone_mm(mm: float) -> str:
    return f"{_q(mm, 1)} mm" if mm < 10.0 else f"{_q(mm, 0)} mm"


# =======================================================================
# I/O
# =======================================================================
def _ras_ornt(img):
    return ornt_transform(io_orientation(img.affine), axcodes2ornt(("R", "A", "S")))

def _ras_shape(shape_in, ornt):
    out = [0, 0, 0]
    for i in range(3):
        out[int(ornt[i, 0])] = int(shape_in[i])
    return tuple(out)

def read_ras_full(path):
    """Whole volume in canonical RAS. Used only for tests and small data."""
    img  = nib.load(str(path))
    ornt = _ras_ornt(img)
    arr  = np.asarray(img.dataobj, dtype=np.float32)
    if arr.ndim == 4:
        arr = arr[..., 0]
    ras  = apply_orientation(arr, ornt)
    aff  = img.affine @ inv_ornt_aff(ornt, img.shape[:3])
    return np.ascontiguousarray(ras), aff

def read_ras_crop(path, bbox):
    """Read only the sub-block of the file that maps to RAS bbox [lo, hi).

    The orientation transform is a permutation plus flips, so a RAS box maps
    to one contiguous box in file order. Reading just that box keeps memory
    at the size of the crop instead of the whole volume.
    """
    img   = nib.load(str(path))
    ornt  = _ras_ornt(img)
    shp   = img.shape[:3]
    lo, hi = np.asarray(bbox[:3], int), np.asarray(bbox[3:6], int)
    sl = []
    for i in range(3):
        j, flip, n = int(ornt[i, 0]), ornt[i, 1] < 0, int(shp[i])
        sl.append(slice(n - hi[j], n - lo[j]) if flip else slice(lo[j], hi[j]))
    if len(img.shape) == 4:
        sub = np.asarray(img.dataobj[tuple(sl) + (0,)], dtype=np.float32)
    else:
        sub = np.asarray(img.dataobj[tuple(sl)], dtype=np.float32)
    crop = np.ascontiguousarray(apply_orientation(sub, ornt))
    aff  = img.affine @ inv_ornt_aff(ornt, shp)
    return crop, aff, _ras_shape(shp, ornt)

def load_mask_npz(path):
    z = np.load(str(path))
    return (z["mask"].astype(np.uint8), np.asarray(z["bbox"], int),
            np.asarray(z["zooms"], float), tuple(int(s) for s in z["shape"]))


# =======================================================================
# Geometry
# =======================================================================
def principal_extents(mask, A):
    """Extent (mm) of a voxel set along its three principal axes.

    Voxel centres are mapped to physical space with the full 3x3 affine, so
    rotation and gantry-tilt shear are handled exactly. The projected size of
    one voxel along each axis is added, making this the true outer extent
    rather than the centre-to-centre span.
    """
    idx = np.argwhere(mask).astype(np.float64)
    if len(idx) == 0:
        return np.zeros(3)
    P = idx @ A.T
    X = P - P.mean(0)
    if len(X) < 4:
        V = np.eye(3)
    else:
        step = max(1, len(X) // 400_000)
        Xs = X[::step]
        w, V = np.linalg.eigh(Xs.T @ Xs / len(Xs))
        V = V[:, np.argsort(w)[::-1]]
    proj = X @ V
    span = proj.max(0) - proj.min(0)
    vox  = np.abs(V.T @ A).sum(1)
    return span + vox

def surface_area_mm2(mask, zooms):
    pad = np.pad(mask.astype(np.float32), 1)
    try:
        verts, faces, _, _ = marching_cubes(pad, level=0.5, spacing=tuple(float(z) for z in zooms))
        return float(mesh_surface_area(verts, faces))
    except (ValueError, RuntimeError):
        return float("nan")

def sphericity(volume_mm3, area_mm2):
    if not (area_mm2 and np.isfinite(area_mm2) and area_mm2 > 0):
        return float("nan")
    return float(math.pi ** (1 / 3) * (6.0 * volume_mm3) ** (2 / 3) / area_mm2)

def smooth_hu(h, zooms):
    """Gaussian denoise with a physical sigma, per axis."""
    sig = [SMOOTH_SIGMA_MM / float(z) for z in zooms]
    return ndi.gaussian_filter(h.astype(np.float32), sigma=sig, mode="nearest")

_CROSS = ndi.generate_binary_structure(3, 1)

def clean(mask):
    """Remove isolated speckle while keeping real structures intact."""
    return ndi.binary_opening(mask, structure=_CROSS, iterations=1)

def ball(radius_mm, zooms):
    """Ellipsoidal structuring element of a physical radius on an anisotropic grid."""
    h = [int(math.floor(radius_mm / float(z))) for z in zooms]
    g = np.mgrid[-h[0]:h[0] + 1, -h[1]:h[1] + 1, -h[2]:h[2] + 1].astype(float)
    return sum((g[a] * float(zooms[a])) ** 2 for a in range(3)) <= radius_mm ** 2

def trim_necks(region, seed, zooms):
    """Cut thin necks and tails off a grown focus; keep the body that holds the seed.

    A cyst that touches a calyx, the collecting system or a second cyst grows
    through the narrow connection, and the merged shape then fails every cyst
    test (elongation, sphericity, open edge) or gets an inflated size. Opening
    with a ball removes connections narrower than the ball and leaves a body
    that can contain it unchanged. The kept body gets back the rim voxels the
    opening shaved off it on the discrete grid. If the body is less than half
    of the region, the region was not a body with a tail but a branching tree
    broken into pieces, and it is returned whole (it stays branching).
    """
    b  = ball(NECK_MM, zooms)
    op = ndi.binary_opening(region, structure=b)
    lab, n = ndi.label(op)
    if n == 0:
        return region
    ov = ndi.sum(seed, lab, range(1, n + 1))
    if ov.max() <= 0:
        return region
    body = lab == (int(np.argmax(ov)) + 1)
    # opening shaves a few voxels off a small body on a discrete grid; give back
    # a thin rim (not the full ball radius, which would re-attach a 3 mm stub
    # of the tail and inflate the size)
    core = body
    body = ndi.binary_dilation(core, structure=ball(RESTORE_MM, zooms)) & region
    lab2, n2 = ndi.label(body)
    if n2 > 1:                              # keep the piece that is the body, not a nearby scrap
        body = lab2 == (int(np.argmax(ndi.sum(core, lab2, range(1, n2 + 1)))) + 1)
    if body.sum() < TRIM_KEEP_FRAC * region.sum():
        return region
    return body

def slicewise_hull(k):
    """Convex hull per axial slice — identical to the production pass."""
    hull = np.zeros_like(k)
    for z in range(k.shape[2]):
        s2 = k[:, :, z]
        hull[:, :, z] = convex_hull_image(s2) if s2.sum() >= 10 else s2
    return hull

def parenchymal_core(k):
    core = ndi.binary_erosion(k, np.ones((3, 3, 3), bool), iterations=2)
    return core if core.sum() >= 100 else k


# =======================================================================
# Phase gate v4
# =======================================================================
def phase_v4(p75s, vols):
    """Scan-level phase from the selected kidneys.

    contrast      : any kidney p75 >= 90  (contrast is systemic)
    native        : every kidney p75 < 60 and every kidney < 400 mL
    indeterminate : otherwise — including a grossly enlarged kidney that
                    reads low, which is disease, not proof of no contrast
    """
    if not p75s:
        return "indeterminate"
    if max(p75s) >= P75_CONTRAST:
        return "contrast"
    if max(p75s) < P75_NATIVE and max(vols) < ML_GUARD:
        return "native"
    return "indeterminate"


# =======================================================================
# Component selection (replicates production feature version 2)
# =======================================================================
def _components(mask, hu, bbox, shp_ras, vox_ml):
    lab, n = ndi.label(mask > 0)
    if n == 0:
        return lab, []
    sz   = ndi.sum(mask > 0, lab, range(1, n + 1)) * vox_ml
    objs = ndi.find_objects(lab)
    nx   = float(shp_ras[0])
    comps = []
    for c in range(1, n + 1):
        ml = float(sz[c - 1])
        if ml < MIN_KIDNEY_ML:
            continue
        s   = objs[c - 1]
        m   = lab[s] == c
        com = ndi.center_of_mass(m)
        comps.append(dict(
            c=c, ml=ml, sl=s, m=m,
            xf=(bbox[0] + s[0].start + float(com[0])) / nx,
            cz=bbox[2] + s[2].start + float(com[2]),
            hu=float(np.median(hu[s][m]))))
    return lab, comps

def _select(comps):
    midline = [d for d in comps if abs(d["xf"] - 0.5) < MIDLINE_BAND]
    lateral = [d for d in comps if abs(d["xf"] - 0.5) >= MIDLINE_BAND]
    chosen, rest = {}, []
    for code, on_side in (("R", lambda d: d["xf"] > 0.5), ("L", lambda d: d["xf"] < 0.5)):
        cand = sorted([d for d in lateral if on_side(d)], key=lambda d: -d["ml"])
        if cand:
            chosen[code] = cand[0]
            rest.extend((code, d) for d in cand[1:])
    note = ""
    if not chosen and midline:
        best = max(midline, key=lambda d: d["ml"])
        chosen["M"] = best
        midline = [d for d in midline if d is not best]
        note = "midline-only: horseshoe or ectopic kidney, or a false positive"
    return chosen, rest, midline, note


# =======================================================================
# Per-kidney measurement
# =======================================================================
def _num(x, nd=6):
    if x is None:
        return None
    x = float(x)
    return round(x, nd) if np.isfinite(x) else None

def _truncation(sl, bbox, shp_ras):
    axes = []
    for a in range(3):
        lo = bbox[a] + sl[a].start
        hi = bbox[a] + sl[a].stop
        if lo <= 0 or hi >= shp_ras[a]:
            axes.append(AXIS_NAME[a])
    return axes

def _pass1(d, hu, A, zooms, vox_ml):
    """Phase-independent measurements: geometry, parenchyma, sinus bands."""
    s, k = d["sl"], d["m"]
    h    = hu[s]
    core = parenchymal_core(k)
    pv   = h[core]
    hull = slicewise_hull(k)
    sin  = hull & ~k
    ns   = int(sin.sum())
    v    = h[sin] if ns else np.empty(0, np.float32)
    ext  = principal_extents(k, A)
    bands = {f"{b}_frac": (_num(((v >= lo) & (v < hi)).mean()) if ns else None)
             for b, (lo, hi) in BANDS.items()}
    # the one-voxel shell of sinus touching the kidney is dominated by
    # partial volume (74% of raw fluid-band voxels on real Merlin kidneys);
    # the sinus core excludes it, so it depends far less on the exact boundary
    core_sin = sin & ~ndi.binary_dilation(k, _CROSS)
    nc = int(core_sin.sum())
    vc = h[core_sin]
    lo_f, hi_f = BANDS["fluid"]
    bands["fluid_frac_core"] = _num(((vc >= lo_f) & (vc < hi_f)).mean()) if nc else None
    bands["core_ml"] = _num(nc * vox_ml, 4)
    return dict(
        h=h, hs=smooth_hu(h, zooms), k=k, hull=hull, sin=sin,
        volume_ml=float(k.sum()) * vox_ml,
        length_mm=float(ext[0]), width_mm=float(ext[1]), depth_mm=float(ext[2]),
        p50=float(np.median(pv)), p75=float(np.percentile(pv, 75)),
        sinus_ml=ns * vox_ml,
        sinus_pct=100.0 * ns / max(int(hull.sum()), 1),
        bands=bands)

def _largest_fluid(sin, hs, zooms, vox_ml, A):
    """Largest coherent fluid body in the sinus, on denoised HU."""
    fl = clean(sin & (hs >= BANDS["fluid"][0]) & (hs < BANDS["fluid"][1]))
    lab, n = ndi.label(fl)
    empty = dict(n_components=0, volume_ml=0.0, surface_to_volume_per_mm=None,
                 sphericity=None, max_extent_mm=None)
    if n == 0:
        return empty
    sz   = ndi.sum(fl, lab, range(1, n + 1)) * vox_ml
    keep = int((sz >= FLUID_MIN_ML).sum())
    if keep == 0:
        return empty
    big = int(np.argmax(sz)) + 1
    n = keep
    obj = ndi.find_objects(lab)[big - 1]
    m   = lab[obj] == big
    vol_mm3 = float(m.sum()) * vox_ml * 1000.0
    area    = surface_area_mm2(m, zooms)
    return dict(
        n_components=int(n),
        volume_ml=_num(vol_mm3 / 1000.0),
        surface_to_volume_per_mm=_num(area / vol_mm3 if vol_mm3 > 0 and np.isfinite(area) else None),
        sphericity=_num(sphericity(vol_mm3, area)),
        max_extent_mm=_num(principal_extents(m, A)[0]))

def _calculi(r, zooms, vox_ml, A, bbox, s):
    """Dense foci in kidney or sinus. Called only for native scans."""
    region = r["hull"]
    cand   = region & (r["h"] >= STONE_HU)
    lab, n = ndi.label(cand)
    out = []
    if n == 0:
        return out
    objs = ndi.find_objects(lab)
    for c in range(1, n + 1):
        o = objs[c - 1]
        m = lab[o] == c
        nv = int(m.sum())
        if nv < STONE_MIN_VOX:
            continue
        vals   = r["h"][o][m]
        in_sin = r["sin"][o][m].mean()
        com    = ndi.center_of_mass(m)
        dia    = float(principal_extents(m, A)[0])
        out.append(dict(
            volume_mm3=_num(nv * vox_ml * 1000.0, 3),
            max_diameter_mm=_num(dia, 3),
            peak_hu=_num(vals.max(), 1), mean_hu=_num(vals.mean(), 1),
            compartment="sinus" if in_sin >= 0.5 else "parenchyma",
            centroid_ras_index=[int(round(bbox[a] + s[a].start + o[a].start + com[a]))
                                for a in range(3)],
            display={"size": fmt_stone_mm(dia), "density": fmt_hu(vals.max())}))
    out.sort(key=lambda d: -d["volume_mm3"])
    return out[:MAX_LISTED]

def _focal_hypo(r, zooms, vox_ml, A):
    """Fluid-density foci inside the parenchyma. Called only for contrast scans.

    Two steps, because detection and measurement need different thresholds.
      Detect  : the -10..25 HU band on denoised HU, speckle removed by opening,
                inside a one-voxel-eroded kidney so the partial-volume shell at
                the fat interfaces cannot masquerade as fluid.
      Measure : grow each seed, through deep parenchyma (>= 3 mm inside the
                mask surface, never fat), through everything connected to it below its
                half-maximum — halfway between the focus interior and the
                surrounding parenchyma. That is where a caliper lands and it does
                not move under blur (the detection band undersizes a 16 mm cyst to
                ~13 mm). Necks and tails thinner than ~8 mm are then cut off
                (trim_necks), so a cyst touching a calyx or a second cyst is
                measured alone.
      Report  : a size is printed only for a round focus of >= 1 cm whose raw
                interior is water (-10..25 HU) and which reaches to within 5 mm
                of the outer renal surface. A freed piece of calyx or pelvis can
                be round; it sits centrally, as do parapelvic cysts, which a
                portal-venous scan cannot separate from the collecting system.
      Growth reconnects the arms of a branching calyx that detection split
      apart; a region still growing at the search boundary is branching by
      definition and never gets a size.
    """
    core1 = ndi.binary_erosion(r["k"], np.ones((3, 3, 3), bool), iterations=1)
    h, hs, k = r["h"], r["hs"], r["k"]
    # growth domain: deep parenchyma only. Within ~3 mm of the mask surface the
    # voxels mix kidney with perirenal or sinus fat (and the predicted mask can
    # sit a voxel or two outside the organ), so a half-maximum threshold there
    # runs as a sheet around the whole kidney. Fat itself is never an edge.
    depth = ndi.distance_transform_edt(np.pad(k, 1), sampling=zooms)[1:-1, 1:-1, 1:-1]
    domain = core1 & (depth >= GROW_DEPTH_MM) & (hs >= GROW_FLOOR_HU)
    # calyces and the renal pelvis open onto the renal sinus; a cortical or
    # exophytic cyst does not. Cutting necks can free a piece of collecting
    # system that is round, so contact with the sinus is measured explicitly.
    # "sinus" here is the deep sinus only: hull-minus-kidney also fills every
    # shallow notch of the outline, including the notch where an exophytic cyst
    # meets the kidney, and a cyst must not be rejected for touching that
    hull_depth = ndi.distance_transform_edt(np.pad(r["hull"], 1), sampling=zooms)[1:-1, 1:-1, 1:-1]
    sin = r["sin"] & (hull_depth >= SINUS_DEEP_MM)
    near_sin = (ndi.distance_transform_edt(~sin, sampling=zooms) <= SINUS_NEAR_MM
                if sin.any() else np.zeros(k.shape, bool))
    # the outer renal surface: kidney voxels that face perirenal fat (outside the
    # slice-wise hull), not the sinus. Cortical and exophytic cysts reach it;
    # calyces, the renal pelvis and parapelvic fluid sit centrally and do not.
    outside = np.pad(~r["hull"], 1, constant_values=True)
    outer = k & ndi.binary_dilation(outside, _CROSS)[1:-1, 1:-1, 1:-1]
    to_outer = (ndi.distance_transform_edt(~outer, sampling=zooms)
                if outer.any() else np.full(k.shape, np.inf))
    cand  = clean(core1 & (hs >= FOCAL_LO_HU) & (hs < FOCAL_HI_HU))
    lab, n = ndi.label(cand)
    out = []
    if n == 0:
        return out
    objs    = ndi.find_objects(lab)
    sizes   = ndi.sum(cand, lab, range(1, n + 1))
    claimed = np.zeros(k.shape, bool)
    surround = float(r["p50"])
    shp = k.shape
    for c in [int(i) + 1 for i in np.argsort(sizes)[::-1]]:
        o = objs[c - 1]
        if sizes[c - 1] < SEED_MIN_VOX:
            continue
        pad = [int(math.ceil(SEARCH_MM / float(z))) for z in zooms]
        lo = [max(0, o[a].start - pad[a]) for a in range(3)]
        hi = [min(shp[a], o[a].stop + pad[a]) for a in range(3)]
        w  = tuple(slice(lo[a], hi[a]) for a in range(3))
        seed = lab[w] == c
        if (claimed[w] & seed).sum() > 0.5 * seed.sum():
            continue                                   # already inside a larger focus
        interior = float(np.median(hs[w][seed]))
        thr = 0.5 * (interior + surround)
        open_edge = False
        if thr > interior + 5.0:
            grown = (domain[w] & ~claimed[w] & (hs[w] < thr)) | seed   # never regrow a measured focus
            l2, _ = ndi.label(grown)
            ids = np.unique(l2[seed]); ids = ids[ids > 0]
            grown_all = np.isin(l2, ids)
            region = trim_necks(grown_all, seed, zooms)
            # touching a window face that is not the crop boundary = still growing
            for a in range(3):
                idx = [slice(None)] * 3
                if lo[a] > 0:
                    idx[a] = 0
                    open_edge |= bool(region[tuple(idx)].any())
                if hi[a] < shp[a]:
                    idx[a] = -1
                    open_edge |= bool(region[tuple(idx)].any())
        else:
            region = grown_all = seed                  # no usable contrast to the surround
        ml = float(region.sum()) * vox_ml
        if ml < FOCAL_MIN_ML:
            continue
        claimed[w] |= region
        vol_mm3 = ml * 1000.0
        dia     = float(principal_extents(region, A)[0])
        sph     = sphericity(vol_mm3, surface_area_mm2(region, zooms))
        eq_dia  = float((6.0 * vol_mm3 / math.pi) ** (1 / 3))
        rnd     = (bool(np.isfinite(sph) and sph >= ROUND_SPHERICITY) and not open_edge
                   and dia <= MAX_ELONGATION * eq_dia)     # a tail makes the printed size a lie
        surf    = region & ~ndi.binary_erosion(region, _CROSS)
        contact = float((surf & near_sin[w]).sum()) / max(int(surf.sum()), 1)
        reach   = float(to_outer[w][region].min())           # mm from the focus to the outer surface
        interior_hu = float(h[w][seed].mean())
        fluid   = FOCAL_LO_HU <= interior_hu < FOCAL_HI_HU      # raw interior is water, not fat mix
        com     = ndi.center_of_mass(region)
        if not rnd:
            category = "branching"
        elif not fluid:
            category = "non-fluid interior"
        elif reach > CORTEX_REACH_MM:
            category = "central"
        elif eq_dia < MIN_PRINT_MM:
            category = "too small to characterise"
        else:
            category = "reportable"
        printable = category == "reportable"
        out.append(dict(
            volume_ml=_num(ml, 4), max_diameter_mm=_num(dia, 3),
            equivalent_diameter_mm=_num(eq_dia, 3), open_edge=open_edge,
            trimmed_ml=_num((float(grown_all.sum()) - float(region.sum())) * vox_ml, 4),
            mean_hu=_num(interior_hu, 1),                 # interior, free of edge partial volume
            sinus_contact=_num(contact, 3),
            outer_reach_mm=_num(reach, 2),
            centroid_kidney_index=[int(round(lo[a] + com[a])) for a in range(3)],
            edge_threshold_hu=_num(thr, 1),
            sphericity=_num(sph, 4),
            shape="round" if rnd else "irregular",
            category=category,
            # a size is printable only for a round, water-density focus of at
            # least 1 cm that reaches the outer renal surface; a branching or
            # central fluid body may be calyx, pelvis or parapelvic fluid, which
            # a portal-venous scan cannot tell from a cyst
            display={"size": fmt_small_cm(dia) if printable else None}))
    out.sort(key=lambda d: -d["volume_ml"])
    return out[:MAX_LISTED]


# =======================================================================
# Scan-level entry points
# =======================================================================
def measure_arrays(sid, hu, mask, bbox, shp_ras, aff, spec_sha=None):
    """Core engine. hu and mask are RAS crops aligned to bbox [lo, hi)."""
    A      = np.asarray(aff, float)[:3, :3]
    zooms  = np.sqrt((A ** 2).sum(0))
    vox_ml = float(np.prod(zooms)) / 1000.0          # as in the production pass
    bbox   = np.asarray(bbox, int)

    _, comps = _components(mask, hu, bbox, shp_ras, vox_ml)
    chosen, rest, midline, sel_note = _select(comps)

    p1 = {code: _pass1(d, hu, A, zooms, vox_ml) for code, d in chosen.items()}
    phase = phase_v4([r["p75"] for r in p1.values()],
                     [r["volume_ml"] for r in p1.values()])

    kidneys = []
    for code, d in chosen.items():
        r, s = p1[code], d["sl"]
        trunc = _truncation(s, bbox, shp_ras)
        frag  = [x for (sc, x) in rest
                 if sc == code and abs(x["hu"] - r["p50"]) <= FRAGMENT_HU_TOL]
        reliable = not trunc and not frag
        notes = []
        if trunc: notes.append(f"kidney touches the field-of-view edge ({', '.join(trunc)})")
        if frag:  notes.append(f"{len(frag)} same-side part(s) of renal density not merged")

        calc = _calculi(r, zooms, vox_ml, A, bbox, s) if phase == "native" else None
        foc  = _focal_hypo(r, zooms, vox_ml, A) if phase == "contrast" else None
        for fc in (foc or []):
            fc["centroid_ras_index"] = [int(bbox[a] + s[a].start + fc["centroid_kidney_index"][a])
                                        for a in range(3)]
        kidneys.append(dict(
            side=SIDE_WORD[code], side_code=code,
            volume_ml=_num(r["volume_ml"], 3),
            length_mm=_num(r["length_mm"], 3),
            width_mm=_num(r["width_mm"], 3),
            depth_mm=_num(r["depth_mm"], 3),
            x_frac=_num(d["xf"], 4), z_centroid=_num(d["cz"], 1),
            parenchyma=dict(median_hu=_num(r["p50"], 2), p75_hu=_num(r["p75"], 2)),
            sinus=dict(ml=_num(r["sinus_ml"], 4), pct=_num(r["sinus_pct"], 4), **r["bands"],
                       largest_fluid=_largest_fluid(r["sin"], r["hs"], zooms, vox_ml, A)),
            calculi_candidates=calc,
            calculi_note=None if calc is not None else f"not searched: phase is {phase}",
            focal_hypoattenuation=foc,
            focal_note=None if foc is not None else f"not searched: phase is {phase}",
            quality=dict(reliable=reliable, truncated_axes=trunc,
                         unmerged_parts=len(frag), notes=notes),
            display=dict(
                length=fmt_length_cm(r["length_mm"]) if reliable else None,
                width=fmt_length_cm(r["width_mm"]) if reliable else None,
                depth=fmt_length_cm(r["depth_mm"]) if reliable else None,
                volume=fmt_volume_ml(r["volume_ml"]) if reliable else None,
                parenchyma=fmt_hu(r["p50"]))))

    present = {k["side_code"] for k in kidneys}
    absent  = [SIDE_WORD[c] for c in ("R", "L") if c not in present and "M" not in present]
    p75max  = max((r["p75"] for r in p1.values()), default=None)
    mlmax   = max((r["volume_ml"] for r in p1.values()), default=None)

    return dict(
        schema=SCHEMA, scan=str(sid),
        engine=dict(version=ENGINE_VERSION, feature_compat=FEATURE_COMPAT, spec_sha=spec_sha),
        image=dict(ras_shape=list(shp_ras), spacing_mm=[_num(z, 4) for z in zooms],
                   bbox=[int(b) for b in bbox]),
        phase=dict(call=phase, rule="v4", p75_max_hu=_num(p75max, 2),
                   largest_kidney_ml=_num(mlmax, 3),
                   thresholds=dict(contrast_p75=P75_CONTRAST, native_p75=P75_NATIVE,
                                   volume_guard_ml=ML_GUARD),
                   licensed={f: phase in ph for f, ph in CLAIMS.items()}),
        kidneys=kidneys,
        absent=absent,
        audit=dict(n_components=len(comps),
                   selection_note=sel_note,
                   rejected=[dict(side=SIDE_WORD[sc], ml=_num(x["ml"], 2),
                                  x_frac=_num(x["xf"], 4), median_hu=_num(x["hu"], 1))
                             for sc, x in rest],
                   midline=[dict(ml=_num(x["ml"], 2), x_frac=_num(x["xf"], 4),
                                 median_hu=_num(x["hu"], 1)) for x in midline]))

def measure_scan(sid, image_path, mask_path, spec_sha=None):
    """Worker entry point: stored mask + image file -> findings object."""
    mask, bbox, zooms_saved, shape_saved = load_mask_npz(mask_path)
    if mask.sum() == 0:
        img = nib.load(str(image_path))
        ornt = _ras_ornt(img)
        aff = img.affine @ inv_ornt_aff(ornt, img.shape[:3])
        return measure_arrays(sid, np.zeros((1, 1, 1), np.float32), mask,
                              np.zeros(6, int), _ras_shape(img.shape[:3], ornt), aff, spec_sha)
    hu, aff, shp_ras = read_ras_crop(image_path, bbox)
    if tuple(shp_ras) != tuple(shape_saved):
        raise ValueError(f"RAS shape {shp_ras} != stored mask shape {shape_saved}")
    if hu.shape != mask.shape:
        raise ValueError(f"crop {hu.shape} != mask {mask.shape}")
    return measure_arrays(sid, hu, mask, bbox, shp_ras, aff, spec_sha)


# =======================================================================
# Findings contract
# =======================================================================
def validate_findings(f):
    """Return a list of contract violations; empty means the object is valid."""
    errs = []
    for key in ("schema", "scan", "engine", "image", "phase", "kidneys", "absent", "audit"):
        if key not in f:
            errs.append(f"missing key: {key}")
    if errs:
        return errs
    if f["schema"] != SCHEMA:
        errs.append(f"schema {f['schema']} != {SCHEMA}")
    ph = f["phase"]
    if ph.get("call") not in ("native", "contrast", "indeterminate"):
        errs.append(f"bad phase call: {ph.get('call')}")
    for fnd, allowed in CLAIMS.items():
        if ph["licensed"].get(fnd) != (ph.get("call") in allowed):
            errs.append(f"licence for {fnd} inconsistent with phase")
    sides = [k["side"] for k in f["kidneys"]]
    if len(sides) != len(set(sides)):
        errs.append("duplicate side")
    for k in f["kidneys"]:
        tag = k.get("side", "?")
        if k["side"] not in ("right", "left", "midline"):
            errs.append(f"{tag}: bad side")
        for fld in ("volume_ml", "length_mm", "width_mm", "depth_mm"):
            v = k.get(fld)
            if v is None or not np.isfinite(v) or v <= 0:
                errs.append(f"{tag}: {fld} not a positive finite number")
        d, rel = k["display"], k["quality"]["reliable"]
        checks = (("length", "length_mm", fmt_length_cm), ("width", "width_mm", fmt_length_cm),
                  ("depth", "depth_mm", fmt_length_cm), ("volume", "volume_ml", fmt_volume_ml))
        for dk, vk, fn in checks:
            want = fn(k[vk]) if rel else None
            if d.get(dk) != want:
                errs.append(f"{tag}: display.{dk} {d.get(dk)!r} != {want!r}")
        if d.get("parenchyma") != fmt_hu(k["parenchyma"]["median_hu"]):
            errs.append(f"{tag}: display.parenchyma mismatch")
        if (k["calculi_candidates"] is not None) != (ph["call"] == "native"):
            errs.append(f"{tag}: calculi searched outside native phase")
        if (k["focal_hypoattenuation"] is not None) != (ph["call"] == "contrast"):
            errs.append(f"{tag}: focal search outside contrast phase")
        for fc in (k["focal_hypoattenuation"] or []):
            rep = fc["category"] == "reportable"
            if rep and not (fc["shape"] == "round" and fc["equivalent_diameter_mm"] >= MIN_PRINT_MM
                            and fc["outer_reach_mm"] <= CORTEX_REACH_MM + 0.005
                            and FOCAL_LO_HU - 0.05 <= fc["mean_hu"] < FOCAL_HI_HU + 0.05):  # stored rounded
                errs.append(f"{tag}: focal 'reportable' fails a reporting gate")
            want = fmt_small_cm(fc["max_diameter_mm"]) if rep else None
            if fc["display"].get("size") != want:
                errs.append(f"{tag}: focal display size inconsistent with category")
    return errs

def flatten(f):
    """One row per kidney, for parquet."""
    rows = []
    for k in f["kidneys"]:
        lf = k["sinus"]["largest_fluid"]
        rows.append(dict(
            scan=f["scan"], side=k["side_code"], phase=f["phase"]["call"],
            volume_ml=k["volume_ml"], length_mm=k["length_mm"],
            width_mm=k["width_mm"], depth_mm=k["depth_mm"],
            x_frac=k["x_frac"], z_centroid=k["z_centroid"],
            parenchyma_p50=k["parenchyma"]["median_hu"], parenchyma_p75=k["parenchyma"]["p75_hu"],
            sinus_ml=k["sinus"]["ml"], sinus_pct=k["sinus"]["pct"],
            fat_frac=k["sinus"]["fat_frac"], fluid_frac=k["sinus"]["fluid_frac"],
            fluid_frac_core=k["sinus"]["fluid_frac_core"], sinus_core_ml=k["sinus"]["core_ml"],
            soft_frac=k["sinus"]["soft_frac"], high_frac=k["sinus"]["high_frac"],
            fluid_largest_ml=lf["volume_ml"], fluid_n_components=lf["n_components"],
            fluid_sv_per_mm=lf["surface_to_volume_per_mm"],
            fluid_sphericity=lf["sphericity"], fluid_extent_mm=lf["max_extent_mm"],
            n_calculi=None if k["calculi_candidates"] is None else len(k["calculi_candidates"]),
            largest_calculus_mm=(max((c["max_diameter_mm"] for c in k["calculi_candidates"]),
                                     default=None) if k["calculi_candidates"] else None),
            n_focal=None if k["focal_hypoattenuation"] is None else len(k["focal_hypoattenuation"]),
            n_focal_round=(None if k["focal_hypoattenuation"] is None
                           else sum(c["shape"] == "round" for c in k["focal_hypoattenuation"])),
            n_focal_reportable=(None if k["focal_hypoattenuation"] is None
                                else sum(c["category"] == "reportable" for c in k["focal_hypoattenuation"])),
            largest_reportable_focal_mm=(max((c["max_diameter_mm"] for c in k["focal_hypoattenuation"]
                                              if c["category"] == "reportable"), default=None)
                                         if k["focal_hypoattenuation"] else None),
            largest_round_focal_mm=(max((c["max_diameter_mm"] for c in k["focal_hypoattenuation"]
                                         if c["shape"] == "round"), default=None)
                                    if k["focal_hypoattenuation"] else None),
            largest_focal_mm=(max((c["max_diameter_mm"] for c in k["focal_hypoattenuation"]),
                                  default=None) if k["focal_hypoattenuation"] else None),
            reliable=k["quality"]["reliable"],
            truncated=bool(k["quality"]["truncated_axes"]),
            unmerged_parts=k["quality"]["unmerged_parts"]))
    return rows


# =======================================================================
# Agreement statistics (used by the validation cell)
# =======================================================================
def icc_2_1(a, b):
    """ICC(2,1): two-way random effects, absolute agreement, single measures."""
    Y = np.column_stack([np.asarray(a, float), np.asarray(b, float)])
    Y = Y[np.isfinite(Y).all(1)]
    n, k = Y.shape
    if n < 3:
        return float("nan")
    g   = Y.mean()
    msr = k * ((Y.mean(1) - g) ** 2).sum() / (n - 1)
    msc = n * ((Y.mean(0) - g) ** 2).sum() / (k - 1)
    sse = ((Y - g) ** 2).sum() - msr * (n - 1) - msc * (k - 1)
    mse = sse / ((n - 1) * (k - 1))
    den = msr + (k - 1) * mse + k * (msc - mse) / n
    return float((msr - mse) / den) if den > 0 else float("nan")

def agreement(pred, ref):
    """Bias, limits of agreement, MAE, MAPE and ICC between paired measures."""
    p, r = np.asarray(pred, float), np.asarray(ref, float)
    ok = np.isfinite(p) & np.isfinite(r)
    p, r = p[ok], r[ok]
    d = p - r
    sd = float(d.std(ddof=1)) if len(d) > 1 else float("nan")
    nz = np.abs(r) > 1e-12                  # a zero reference (e.g. no sinus fluid) has no percentage error
    return dict(n=int(len(d)), bias=float(d.mean()) if len(d) else float("nan"),
                loa_low=float(d.mean() - 1.96 * sd) if len(d) > 1 else float("nan"),
                loa_high=float(d.mean() + 1.96 * sd) if len(d) > 1 else float("nan"),
                mae=float(np.abs(d).mean()) if len(d) else float("nan"),
                mape_pct=float((np.abs(d[nz]) / np.abs(r[nz])).mean() * 100) if nz.any() else float("nan"),
                icc_2_1=icc_2_1(p, r))
