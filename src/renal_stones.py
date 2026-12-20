"""renal_stones — inventory of dense foci in and around each kidney (stage 9c).

Reads the stored stage-8 kidney masks and the image; does not change the frozen
measurement engine (8.3.4), whose helpers it imports. Records every dense focus
(>= FLOOR_HU) inside the kidney's slice-wise convex hull dilated by MARGIN_MM,
with the features a calculus rule can be chosen from. No threshold that decides
"stone" lives here: the inventory is fixed, the rule is chosen later on train.
"""
import math
import numpy as np
from scipy import ndimage as ndi
import renal_measure as rm

STONES_VERSION = "9c.1"
SCHEMA         = "renal-dense-foci/1"
FLOOR_HU       = 250.0      # inventory floor: above enhancing parenchyma's bulk, below any stone
MIN_VOX        = 2          # smallest component kept (a 2 mm stone at 1 mm voxels is ~4-8 voxels)
MARGIN_MM      = 3.0        # search region = slice-wise hull of the kidney, dilated by this
DENSE_HU       = 300.0      # audit: sinus volume above this (excreted contrast fills the sinus)
MAX_KEEP       = 40         # components kept per kidney, highest peak first


def _pad_slices(sl, shape, pad):
    return tuple(slice(max(0, s.start - p), min(n, s.stop + p)) for s, n, p in zip(sl, shape, pad))


def _kidney_foci(side, d, hu, bb, A, zooms, vox_ml):
    pad = [int(math.ceil((MARGIN_MM + 1.0) / float(z))) for z in zooms]
    sp  = _pad_slices(d["sl"], hu.shape, pad)
    h   = hu[sp]
    k   = np.zeros(h.shape, bool)
    off = [d["sl"][a].start - sp[a].start for a in range(3)]
    k[off[0]:off[0] + d["m"].shape[0], off[1]:off[1] + d["m"].shape[1],
      off[2]:off[2] + d["m"].shape[2]] = d["m"]
    hull   = rm.slicewise_hull(k)
    sin    = hull & ~k
    region = ndi.binary_dilation(hull, structure=rm.ball(MARGIN_MM, zooms))
    core   = rm.parenchymal_core(k)
    pv     = h[core]

    lab, n = ndi.label(region & (h >= FLOOR_HU), structure=np.ones((3, 3, 3), bool))
    foci = []
    if n:
        objs = ndi.find_objects(lab)
        for c in range(1, n + 1):
            o = objs[c - 1]
            m = lab[o] == c
            nv = int(m.sum())
            if nv < MIN_VOX:
                continue
            v = h[o][m]
            ext = rm.principal_extents(m, A)
            com = ndi.center_of_mass(m)
            foci.append(dict(
                n_vox=nv,
                volume_mm3=float(nv * vox_ml * 1000.0),
                max_diameter_mm=float(ext[0]),
                mid_diameter_mm=float(ext[1]),
                elongation=float(ext[0] / max(ext[1], float(min(zooms)))),
                peak_hu=float(v.max()), mean_hu=float(v.mean()), p90_hu=float(np.percentile(v, 90)),
                frac_kidney=float(k[o][m].mean()), frac_sinus=float(sin[o][m].mean()),
                frac_outside_hull=float((~hull[o])[m].mean()),
                centroid_ras_index=[int(round(bb[a] + sp[a].start + o[a].start + com[a])) for a in range(3)]))
    foci.sort(key=lambda f: -f["peak_hu"])
    return dict(
        side=side,
        volume_ml=float(k.sum() * vox_ml),
        parenchyma_p50=float(np.median(pv)), parenchyma_p99=float(np.percentile(pv, 99)),
        parenchyma_p995=float(np.percentile(pv, 99.5)),
        sinus_ml=float(sin.sum() * vox_ml),
        dense_sinus_ml=float((sin & (h >= DENSE_HU)).sum() * vox_ml),
        n_foci=len(foci), foci=foci[:MAX_KEEP])


def inventory_arrays(sid, hu, mask, bb, shp, aff):
    A = aff[:3, :3]
    zooms = np.sqrt((A ** 2).sum(0))
    vox_ml = float(np.prod(zooms)) / 1000.0
    _, comps = rm._components(mask, hu, bb, shp, vox_ml)
    chosen = rm._select(comps)[0]
    kid = [_kidney_foci(side, d, hu, bb, A, zooms, vox_ml)
           for side, d in sorted(chosen.items()) if side in ("R", "L")]
    return dict(schema=SCHEMA, version=STONES_VERSION, engine=rm.ENGINE_VERSION, scan=str(sid),
                spacing_mm=[round(float(z), 4) for z in zooms], kidneys=kid)


def inventory_scan(sid, image_path, mask_path):
    """Worker entry point: stored mask + image file -> dense-focus inventory."""
    mask, bb, _, shape_saved = rm.load_mask_npz(mask_path)
    if mask.sum() == 0:
        return dict(schema=SCHEMA, version=STONES_VERSION, engine=rm.ENGINE_VERSION, scan=str(sid),
                    spacing_mm=None, kidneys=[])
    hu, aff, shp = rm.read_ras_crop(image_path, bb)
    if tuple(shp) != tuple(shape_saved) or hu.shape != mask.shape:
        raise ValueError(f"image/mask mismatch: {shp} vs {shape_saved}, {hu.shape} vs {mask.shape}")
    return inventory_arrays(sid, hu, mask, bb, shp, aff)
