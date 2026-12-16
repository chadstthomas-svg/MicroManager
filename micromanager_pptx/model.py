"""Small decision tree. Confidence is smoothed leaf support, not a guarantee."""

KINDS = ("table", "chart", "picture", "text")
LABELS = ("idle", "review_region", "review_page", "inspect_overlay", "wait")
STICKS = ("ncs1", "ncs2")


def vector(f):
    if f["kind"] not in KINDS or f["moving"] or not f["has_source"]:
        raise ValueError("Outside training support")
    l, t, r, b = f["region"]
    if not (
        0 <= l <= r <= 1 and 0 <= t <= b <= 1 and 0 <= f["changed_pixels"] <= 960 * 540
    ):
        raise ValueError("Bad region")
    x = [f["changed_pixels"], l, t, r, b, r - l, b - t, (r - l) * (b - t)]
    x.extend(int(f["kind"] == k) for k in KINDS)
    for k in STICKS:
        s = f[k]
        if s["label"] not in LABELS or not 0 <= s["score"] <= 1 or not s["advice"]:
            raise ValueError("Unknown signal")
        x.extend([s["score"], *(int(s["label"] == v) for v in LABELS)])
    return x


def predict(model, f):
    if not f["has_source"]:
        return "defer", 1.0
    if f["moving"] or f["kind"] not in KINDS:
        return "abstain", 0.0
    v = vector(f)
    node = model["tree"]
    while len(node) == 4:
        j, threshold, left, right = node
        node = left if v[j] <= threshold else right
    n, positive = node
    p = (positive + 1) / (n + 2)
    return ("repair", p) if p >= 0.5 else ("keep", 1 - p)
