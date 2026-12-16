# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 Quest spike (W1): compares render_check's pictures, gl4es against desktop OpenGL.
#   python3 compare.py REFERENCE_DIR TEST_DIR OUT_DIR
# Per picture: mean absolute difference (0-255), pixels differing by more than 8 / 32 levels in
# any channel, PSNR, and the overlap of the drawn areas (pixels not background, intersection over
# union). Writes OUT_DIR/compare.json and OUT_DIR/<name>.png (reference | test | difference x4).
import json
import os
import sys

import numpy as np
from PIL import Image

ref_dir, test_dir, out_dir = sys.argv[1:4]
os.makedirs(out_dir, exist_ok=True)
background = np.array([round(0.18 * 255), round(0.20 * 255), round(0.24 * 255)])
results = []
for name in sorted(os.listdir(ref_dir)):
    if not name.endswith(".png"):
        continue
    a = np.asarray(Image.open(os.path.join(ref_dir, name)).convert("RGB")).astype(np.int16)
    tpath = os.path.join(test_dir, name)
    if not os.path.exists(tpath):
        results.append({"picture": name, "missing": True})
        continue
    b = np.asarray(Image.open(tpath).convert("RGB")).astype(np.int16)
    diff = np.abs(a - b)
    worst = diff.max(axis=2)
    mse = float((diff.astype(np.float64) ** 2).mean())
    drawn_a = np.abs(a - background).sum(axis=2) > 6
    drawn_b = np.abs(b - background).sum(axis=2) > 6
    union = int((drawn_a | drawn_b).sum())
    results.append({
        "picture": name,
        "mean_abs_diff": round(float(diff.mean()), 3),
        "pixels_over_8": int((worst > 8).sum()),
        "pixels_over_32": int((worst > 32).sum()),
        "pixels": int(worst.size),
        "psnr_db": round(10 * np.log10(255 ** 2 / mse), 2) if mse > 0 else None,
        "drawn_iou": round(int((drawn_a & drawn_b).sum()) / union, 5) if union else 1.0,
        "drawn_reference": int(drawn_a.sum()),
        "drawn_test": int(drawn_b.sum()),
    })
    vis = np.clip(diff * 4, 0, 255).astype(np.uint8)
    strip = np.concatenate([a.astype(np.uint8), b.astype(np.uint8), vis], axis=1)
    Image.fromarray(strip).save(os.path.join(out_dir, name))
json.dump(results, open(os.path.join(out_dir, "compare.json"), "w"), indent=1)
for r in results:
    print("[Fission 180] compare %-28s %s" % (r["picture"], " ".join("%s=%s" % kv for kv in r.items() if kv[0] != "picture")))
