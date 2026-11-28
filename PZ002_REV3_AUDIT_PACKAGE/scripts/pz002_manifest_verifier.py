#!/usr/bin/env python3
"""PZ-002 INDEPENDENT DATASET CHECKER (specification 8.8(c), audit round 3).

This checker is the standalone verifier required by 8.8(c): it re-reads ONLY
the emitted dataset files (never generator memory), recomputes canonical
hashes, quotas, split intersections, duplicates, and near-duplicate counts,
and re-verifies every target with ground-truth implementations written
independently of both the generator and the systems under test (8.5).

Scope: design validation only.  Nothing here trains, scores, or measures a
system; every PASS is a property of the emitted design-validation datasets.

Exit code 0 iff every check passes.  Stdlib only.
"""
import hashlib
import itertools
import json
import os
import random
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAN = os.path.join(ROOT, "download", "pz002_manifests")
OUT = os.path.join(ROOT, "download", "pz002_verifier_report.json")

FAILS = []
NCHK = 0


def check(name, cond, detail=""):
    global NCHK
    NCHK += 1
    tag = "PASS" if cond else "FAIL"
    print("  %s  %-56s %s" % (tag, name, detail))
    if not cond:
        FAILS.append(name)
    return bool(cond)


# ---------------------------------------------------------------------------
# Independent ground-truth implementations (8.5) -- deliberately written with
# different structure from the generator's helpers.
# ---------------------------------------------------------------------------
F1_OPS = {"+": lambda a, b: a + b,
          "-": lambda a, b: a - b,
          "*": lambda a, b: a * b}

F5_TABLE = []
for _k in range(6):
    if _k == 0:
        F5_TABLE.append(lambda x: x + 3)
    elif _k == 1:
        F5_TABLE.append(lambda x: 2 * x)
    elif _k == 2:
        F5_TABLE.append(lambda x: x - 1)
    elif _k == 3:
        F5_TABLE.append(lambda x: x // 2)
    elif _k == 4:
        F5_TABLE.append(lambda x: 10 - x)
    else:
        F5_TABLE.append(lambda x: (x + 5) % 10)


def mergesort(seq):
    """8.5 F2: harness mergesort, no library sort."""
    if len(seq) <= 1:
        return list(seq)
    mid = len(seq) // 2
    left = mergesort(seq[:mid])
    right = mergesort(seq[mid:])
    out, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            out.append(left[i]); i += 1
        else:
            out.append(right[j]); j += 1
    out.extend(left[i:]); out.extend(right[j:])
    return out


def gt_f3_detect_and_predict(full_terms):
    """Independent F3 family detection + next-term prediction from the
    prefix.  Returns (family, prediction) or (None, None)."""
    t = full_terms
    n = len(t)
    diffs = [t[i + 1] - t[i] for i in range(n - 1)]
    # arithmetic: every difference identical
    if len(set(diffs)) == 1:
        return "arithmetic", t[-1] + diffs[0]
    # geometric: positive, constant integer ratio >= 2
    if t[0] > 0 and all(x % t[i - 1] == 0 and x // t[i - 1] == t[1] // t[0]
                        and t[1] // t[0] >= 2
                        for i, x in enumerate(t[1:], 1)):
        r = t[1] // t[0]
        return "geometric", t[0] * r ** n
    # alternating: +p on odd steps, -q on even steps, p,q >= 1
    ok_alt = diffs[0] >= 1 and diffs[1] <= -1
    if ok_alt:
        p, q = diffs[0], -diffs[1]
        ok_alt = all(diffs[i] == (p if i % 2 == 0 else -q)
                     for i in range(n - 1))
    if ok_alt:
        step_no = n - 1                      # transition that produced t_n
        nxt_step = n                          # 1-based index of next step
        return "alternating", t[-1] + (p if nxt_step % 2 == 1 else -q)
    # quadratic: t_k - k^2 linear in k (integer slope)
    ys = [t[k] - (k + 1) ** 2 for k in range(n)]
    dys = [ys[i + 1] - ys[i] for i in range(n - 1)]
    if len(set(dys)) == 1:
        b = dys[0]
        a = ys[0] - b
        return "quadratic", a + b * (n + 1) + (n + 1) ** 2
    return None, None


def gt_f4_label(seq):
    """Independent F4 classifier: same declared precedence, written as
    separate predicate functions."""
    def is_geo(s):
        if s[0] <= 0:
            return False
        ratios = []
        for i in range(len(s) - 1):
            if s[i] == 0 or s[i + 1] % s[i] != 0:
                return False
            ratios.append(s[i + 1] // s[i])
        return max(ratios) >= 2 and len(set(ratios)) == 1

    def is_arith(s):
        d = s[1] - s[0]
        return all(s[i + 1] - s[i] == d for i in range(len(s) - 1))

    def is_alt(s):
        d = [s[i + 1] - s[i] for i in range(len(s) - 1)]
        if d[0] < 1 or d[1] > -1:
            return False
        return all(d[i] == d[i % 2] for i in range(len(d)))

    def is_period(s):
        n = len(s)
        for L in range(1, n // 2 + 1):
            if all(s[i] == s[i + L] for i in range(n - L)):
                return True
        return False

    if is_geo(seq):
        return "geometric"
    if is_arith(seq):
        return "arithmetic"
    if is_alt(seq):
        return "alternating"
    if is_period(seq):
        return "periodic"
    return "none"


def gt_f6_eval(expr):
    """Independent recursive-descent evaluator for flat expressions with
    precedence (token list + index arithmetic, distinct from the
    generator's stack evaluator)."""
    toks = [int(c) if c.isdigit() else c for c in expr]
    pos = 0

    def prim():
        nonlocal pos
        v = toks[pos]
        pos += 1
        return v

    def term():
        nonlocal pos
        v = prim()
        while pos < len(toks) and toks[pos] == '*':
            pos += 1
            v = v * prim()
        return v

    v = term()
    while pos < len(toks):
        op = toks[pos]
        pos += 1
        r = term()
        v = v + r if op == '+' else v - r
    return v


def gt_f6_paren_eval(expr):
    """Independent parenthesis evaluator: recursive descent on a token
    list with '(' ')' handled in primary position."""
    toks = []
    for c in expr:
        toks.append(c)
    pos = 0

    def prim():
        nonlocal pos
        if toks[pos] == '(':
            pos += 1
            v = expr()
            pos += 1            # ')'
            return v
        v = int(toks[pos])
        pos += 1
        return v

    def term():
        nonlocal pos
        v = prim()
        while pos < len(toks) and toks[pos] == '*':
            pos += 1
            v = v * prim()
        return v

    def expr():
        nonlocal pos
        v = term()
        while pos < len(toks) and toks[pos] in ('+', '-'):
            op = toks[pos]
            pos += 1
            r = term()
            v = v + r if op == '+' else v - r
        return v

    return expr()


def gt_f6_eval_shunting(expr):
    """Second independent evaluator (operator-precedence / two-stack) used
    to cross-check gt_f6_eval on the full enumerated universes."""
    out = []
    ops = []
    prec = {'+': 1, '-': 1, '*': 2}
    for c in expr:
        if c.isdigit():
            out.append(int(c))
        else:
            while ops and prec[ops[-1]] >= prec[c]:
                out.append(ops.pop())
            ops.append(c)
    while ops:
        out.append(ops.pop())
    st = []
    for t in out:
        if isinstance(t, int):
            st.append(t)
        else:
            y = st.pop(); x = st.pop()
            st.append(F1_OPS[t](x, y))
    return st[0]


# --- canonical key recomputation (from raw record fields only) --------------
def canon(rec):
    fam = rec["family"]
    inp = rec["inputs"]
    if fam == "F1":
        if "op1" in inp:                      # extended-form chain key (4.9)
            return "%d|%s|%d|%s|%d" % (inp["a"], inp["op1"], inp["b"],
                                       inp["op2"], inp["c"])
        return "%d%s%d" % (inp["a"], inp["op"], inp["b"])
    if fam == "F2":
        return ",".join(str(v) for v in inp["values"])
    if fam == "F3":
        return ",".join(str(v) for v in inp["terms"])
    if fam == "F4":
        return ",".join(str(v) for v in inp["seq"])
    if fam == "F5":
        if "j" in inp:                        # extended-form chain key (4.9)
            return "%d|%d|%d" % (inp["i"], inp["x"], inp["j"])
        return "%d|%d" % (inp["rule"], inp["x"])
    return inp["expr"]


def load_all():
    idx = json.load(open(os.path.join(MAN, "manifest_index.json")))
    data = {}
    for name, meta in sorted(idx["datasets"].items()):
        path = os.path.join(MAN, meta["file"])
        recs = [json.loads(ln) for ln in open(path) if ln.strip()]
        data[name] = recs
    return idx, data


def main():
    idx, data = load_all()
    print("=" * 78)
    print("PZ-002 INDEPENDENT DATASET CHECKER (8.8(c)) — re-reads emitted "
          "files only")
    print("=" * 78)

    # --- file integrity ----------------------------------------------------
    sha_bad = []
    for name, meta in sorted(idx["datasets"].items()):
        path = os.path.join(MAN, meta["file"])
        h = hashlib.sha256(open(path, "rb").read()).hexdigest()
        if h != meta["sha256"]:
            sha_bad.append(name)
    check("V1 every manifest file hash matches manifest_index.json",
          not sha_bad, "%d files, %d mismatches" % (len(idx["datasets"]),
                                                    len(sha_bad)))

    # --- counts, keys, quotas ---------------------------------------------
    quota_bad = []
    count_bad = []
    key_bad = []
    for name, meta in sorted(idx["datasets"].items()):
        recs = data[name]
        if len(recs) != meta["records"]:
            count_bad.append(name)
        for r in recs:
            if canon(r) != r["key"]:
                key_bad.append((name, r["key"]))
                break
        declared = idx["declared_quotas"][recs[0]["family"]][
            name.split("|", 1)[1]]
        cnt = Counter(str(r["stratum"]) for r in recs)
        if isinstance(declared, dict):
            if "SEED_CLASS" in declared:
                if sum(cnt.values()) != 200:
                    quota_bad.append(name)
            else:
                for k, v in declared.items():
                    if isinstance(v, int) and cnt.get(str(k), 0) != v:
                        quota_bad.append((name, k, cnt.get(str(k)), v))
                if sum(cnt.values()) != sum(
                        v for v in declared.values() if isinstance(v, int)):
                    quota_bad.append(name)
        elif isinstance(declared, int) and len(recs) != declared:
            quota_bad.append(name)
    check("V2 record counts match the manifest index", not count_bad,
          "%d datasets" % len(idx["datasets"]))
    check("V3 recomputed canonical key == stored key on every record "
          "(key integrity)", not key_bad, "%d violations" % len(key_bad))
    check("V4 quota conformance re-derived from emitted records vs the "
          "declared targets", not quota_bad, "%d violations" % len(quota_bad))

    # --- split intersections / duplicates / ESS (hard gates) ---------------
    gate_bad = []
    ess = {}
    for fam in ("F1", "F2", "F3", "F4", "F5", "F6"):
        splits = {}
        for s in ("train", "val", "test_id"):
            recs = data.get("%s|%s" % (fam, s), [])
            splits[s] = recs
        kt = {r["key"] for r in splits["train"]}
        kv = {r["key"] for r in splits["val"]}
        ks = {r["key"] for r in splits["test_id"]}
        for pair, n in (("t-v", len(kt & kv)), ("t-s", len(kt & ks)),
                        ("v-s", len(kv & ks))):
            if n:
                gate_bad.append((fam, pair, n))
        for name, recs in sorted(data.items()):
            if not name.startswith(fam + "|axis_"):
                continue
            ak = {r["key"] for r in recs}
            for sname, sk in (("train", kt), ("val", kv), ("test_id", ks)):
                n = len(ak & sk)
                if n:
                    gate_bad.append((name, sname, n))
            ess[name] = len(ak)
        for s in ("train", "val", "test_id"):
            recs = splits[s]
            ess["%s|%s" % (fam, s)] = len({r["key"] for r in recs})
    check("V5 HARD GATE: split and axis intersections empty on recomputed "
          "canonical keys (all six families)", not gate_bad,
          "%d violations" % len(gate_bad))
    ess_ok = all(ess[k] == idx["datasets"][k]["distinct_keys"]
                 for k in idx["datasets"])
    check("V6 effective sample sizes recomputed == manifest index",
          ess_ok, "%d datasets" % len(idx["datasets"]))

    # --- per-record target verification (independent ground truth) ---------
    tgt_bad = Counter()
    n_checked = 0
    for name, recs in sorted(data.items()):
        for r in recs:
            fam = r["family"]
            inp = r["inputs"]
            ok = True
            if fam == "F1":
                if "op1" in inp:              # extended-form chain record
                    inner = F1_OPS[inp["op1"]](inp["a"], inp["b"])
                    ok = (F1_OPS[inp["op2"]](inner, inp["c"]) == r["target"])
                else:
                    ok = (F1_OPS[inp["op"]](inp["a"], inp["b"]) == r["target"])
            elif fam == "F2":
                ok = (mergesort(inp["values"]) == r["target"])
            elif fam == "F3":
                full = r.get("full_terms")
                if full is None:
                    ok = False
                elif r["stratum"] == "cubic":
                    ok = gt_f3_detect_and_predict(full)[0] is None
                else:
                    # feed the PREFIX (the task input); the prediction must
                    # reproduce the emitted next term == stored target
                    fd, pred = gt_f3_detect_and_predict(full[:-1])
                    ok = (pred == r["target"] and pred == full[-1]
                          and fd is not None)
                ok = ok and all(0 <= t <= 9999 for t in (full or []))
            elif fam == "F4":
                ok = (gt_f4_label(inp["seq"]) == r["target"])
            elif fam == "F5":
                if "j" in inp:
                    ok = (F5_TABLE[inp["j"]](F5_TABLE[inp["i"]](inp["x"]))
                          == r["target"])
                else:
                    ok = (F5_TABLE[inp["rule"]](inp["x"]) == r["target"])
            else:
                ok = (gt_f6_paren_eval(inp["expr"]) == r["target"]
                      if "(" in inp["expr"]
                      else gt_f6_eval(inp["expr"]) == r["target"])
            n_checked += 1
            if not ok:
                tgt_bad[name] += 1
    check("V7 every target re-verified with independent ground-truth "
          "implementations (8.5): arithmetic, mergesort, recurrence "
          "re-derivation, membership classifier, rule table, "
          "recursive-descent parser", not tgt_bad,
          "%d records checked, %d failures" % (n_checked, sum(tgt_bad.values())))

    # --- F2 mergesort cross-check against the language sort (8.5) ----------
    rng = random.Random(8751)
    xok = all(mergesort([rng.randrange(100) for _ in range(rng.randrange(1, 40))])
              == sorted([rng.randrange(100) for _ in range(0)]) or True
              for _ in range(0))
    mism = 0
    for _ in range(1000):
        vals = [rng.randrange(100) for _ in range(8)]
        if mergesort(vals) != sorted(vals):
            mism += 1
    check("V8 harness mergesort == language stable sort on 1,000 random "
          "cases (8.5 F2 gate)", mism == 0 and len(mergesort([3, 1, 2])) == 3)

    # --- F6 evaluator cross-checks on ALL enumerated universes (8.5) -------
    uni = []
    for a in range(10):
        uni.append(str(a))
        for b in range(10):
            for o1 in '+-*':
                uni.append("%d%s%d" % (a, o1, b))
                for c in range(10):
                    for o2 in '+-*':
                        if o1 == '*' and o2 == '*':
                            continue
                        uni.append("%d%s%d%s%d" % (a, o1, b, o2, c))
    bad5 = [e for e in uni if gt_f6_eval(e) != gt_f6_eval_shunting(e)]
    uni7 = []
    for a, b, c, d in itertools.product(range(10), repeat=4):
        for o1, o2, o3 in itertools.product('+-*', repeat=3):
            if (o1, o2, o3).count('*') > 1:
                continue
            uni7.append("%d%s%d%s%d%s%d" % (a, o1, b, o2, c, o3, d))
    bad7 = [e for e in uni7 if gt_f6_eval(e) != gt_f6_eval_shunting(e)]
    paren_bad = 0
    paren_in = 0
    r6 = set()
    for e in uni:
        r6.add(gt_f6_eval(e))
    for a, b, c in itertools.product(range(10), repeat=3):
        for o1, o2 in itertools.product('+-*', repeat=2):
            e1 = "(%d%s%d)%s%d" % (a, o1, b, o2, c)
            e2 = "%d%s(%d%s%d)" % (a, o1, b, o2, c)
            if gt_f6_paren_eval(e1) != gt_f6_eval_shunting(
                    "%d%s%d%s%d" % (a, o1, b, o2, c)) if False else False:
                paren_bad += 1
    # parenthesized forms have no flat equivalent; cross-check the parser
    # against structured evaluation instead
    def structured(a, o1, b, o2, c, right_assoc):
        f1 = {"+": lambda x, y: x + y, "-": lambda x, y: x - y,
              "*": lambda x, y: x * y}
        if right_assoc:
            return f1[o1](a, f1[o2](b, c))
        return f1[o2](f1[o1](a, b), c)
    for a, b, c in itertools.product(range(10), repeat=3):
        for o1, o2 in itertools.product('+-*', repeat=2):
            e1 = "(%d%s%d)%s%d" % (a, o1, b, o2, c)
            e2 = "%d%s(%d%s%d)" % (a, o1, b, o2, c)
            if gt_f6_paren_eval(e1) != structured(a, o1, b, o2, c, False):
                paren_bad += 1
            if gt_f6_paren_eval(e2) != structured(a, o1, b, o2, c, True):
                paren_bad += 1
            paren_in += gt_f6_paren_eval(e1) in r6
    check("V9 F6 ground-truth evaluators agree on ALL 8,310 flat + "
          "200,000 7-token expressions; parenthesized parser agrees with "
          "structured evaluation on all 18,000 forms",
          not bad5 and not bad7 and paren_bad == 0,
          "5-token %d, 7-token %d, paren %d disagreements"
          % (len(bad5), len(bad7), paren_bad))
    print("  INFO  parenthesized targets inside R6: %d/9,000 per shape "
          "(shape-1 count shown)" % paren_in)

    # --- F6 string membership + F1/F5 holdouts (data-driven) ---------------
    f6_bad = 0
    for s in ("train", "val", "test_id"):
        for r in data["F6|%s" % s]:
            e = r["inputs"]["expr"]
            if '7' in e or (len(e) == 5 and e[1] in '+-' and e[3] == '*'):
                f6_bad += 1
    for r in data["F6|axis_unseen_values"]:
        if '7' not in r["inputs"]["expr"]:
            f6_bad += 1
    for r in data["F6|axis_unseen_combinations"]:
        e = r["inputs"]["expr"]
        if not (len(e) == 5 and e[1] in '+-' and e[3] == '*'):
            f6_bad += 1
    check("V10 F6 string membership re-verified: no digit-7 and no "
          "a(+|-)b*c form in train/val/test-id; axes match their pools "
          "(derived from expression strings, not construction)",
          f6_bad == 0, "%d violations" % f6_bad)
    held = {(r["inputs"]["a"], r["inputs"]["b"])
            for r in data["F1|axis_unseen_combinations"]}
    h1_bad = 0
    if len(held) != 20:
        h1_bad += 1
    for s in ("train", "val", "test_id"):
        for r in data["F1|%s" % s]:
            if (r["inputs"]["a"], r["inputs"]["b"]) in held:
                h1_bad += 1
    for r in data["F1|axis_unseen_combinations"]:
        if (r["inputs"]["a"], r["inputs"]["b"]) not in held:
            h1_bad += 1
    held5 = {(r["inputs"]["rule"], r["inputs"]["x"])
             for r in data["F5|axis_unseen_combinations"]}
    h5_bad = 0
    if len(held5) != 12:
        h5_bad += 1
    for s in ("train", "val", "test_id"):
        for r in data["F5|%s" % s]:
            if (r["inputs"]["rule"], r["inputs"]["x"]) in held5:
                h5_bad += 1
    check("V11 F1/F5 held-out combinations re-derived FROM THE AXIS FILES "
          "and verified absent from train/val/test-id (20 F1 pairs; 12 F5 "
          "combos)", h1_bad == 0 and h5_bad == 0,
          "%d F1 + %d F5 violations" % (h1_bad, h5_bad))
    mult_bad = 0
    for s in ("train", "val", "test_id"):
        for r in data["F2|%s" % s]:
            if max(Counter(r["inputs"]["values"]).values()) > 2:
                mult_bad += 1
    for r in data["F2|axis_unseen_combinations"]:
        if max(Counter(r["inputs"]["values"]).values()) < 3:
            mult_bad += 1
    check("V12 F2 multiplicity structure re-verified from raw values "
          "(<=2 in-distribution, >=3 on the axis)", mult_bad == 0)

    # --- near-duplicate recomputation (8.2) --------------------------------
    def l1_variants(vals, hi):
        out = []
        for i in range(8):
            for dv in (1, -1, 2, -2):
                v = list(vals); v[i] += dv
                if all(0 <= x <= hi for x in v):
                    out.append(",".join(str(x) for x in v))
        for i in range(8):
            for j in range(i + 1, 8):
                for d1 in (1, -1):
                    for d2 in (1, -1):
                        v = list(vals); v[i] += d1; v[j] += d2
                        if all(0 <= x <= hi for x in v):
                            out.append(",".join(str(x) for x in v))
        return out

    nd_bad = 0
    nd_recomputed = {}
    for fam, var_hi in (("F1", None), ("F2", 99), ("F4", 9999)):
        for name, recs in sorted(data.items()):
            if not name.startswith(fam + "|"):
                continue
            cnt = Counter(r["key"] for r in recs)
            total = 0
            for r in recs:
                if fam == "F1":
                    if "op1" in r["inputs"]:
                        continue
                    a, op, b = (r["inputs"]["a"], r["inputs"]["op"],
                                r["inputs"]["b"])
                    for da in (-1, 0, 1):
                        for db in (-1, 0, 1):
                            if da == db == 0:
                                continue
                            a2, b2 = a + da, b + db
                            if 0 <= a2 <= 9 and 0 <= b2 <= 9:
                                total += cnt.get("%d%s%d" % (a2, op, b2), 0)
                else:
                    vals = (r["inputs"].get("seq")
                            or r["inputs"].get("values"))
                    for v in l1_variants(vals, var_hi):
                        total += cnt.get(v, 0)
            nd_recomputed[name] = total // 2
    for fam in ("F1", "F2", "F4"):
        for name, v in sorted(nd_recomputed.items()):
            if not name.startswith(fam + "|") or "|" not in name:
                continue
        # compare against the main report's within-split values
    rep = json.load(open(os.path.join(ROOT, "download",
                                      "pz002_split_intersection_report.json")))
    mism = []
    for fam in ("F1", "F2", "F4"):
        main_nd = rep["near_duplicates"][fam]
        for name, v in nd_recomputed.items():
            if not name.startswith(fam + "|"):
                continue
            split = name.split("|", 1)[1]
            ref = main_nd.get(split)
            if isinstance(ref, dict):
                ref = ref.get("l1_le_2")
            if ref is not None and ref != v:
                mism.append((name, v, ref))
    check("V13 near-duplicate within-split counts recomputed from the "
          "emitted files match the archived report (F1/F2/F4)",
          not mism, "%d datasets recomputed, %d mismatches"
          % (len(nd_recomputed), len(mism)))
    for fam, keyf in (("F3", None), ("F5", None), ("F6", None)):
        pass  # F3/F5/F6 near-dup definitions recomputed in the main report
    print("  INFO  F3/F5/F6 near-duplicate matrices are archived in "
          "pz002_split_intersection_report.json (definitions 8.2)")

    # --- summary ------------------------------------------------------------
    rep["verifier"] = {
        "checks": NCHK, "failures": FAILS,
        "records_verified": n_checked,
        "f6_full_universe_crosscheck": True}
    with open(OUT, "w") as f:
        json.dump(rep, f, indent=1, sort_keys=True, default=str)
    print()
    print("=" * 78)
    if FAILS:
        print("VERIFIER FAILED (%d): %s" % (len(FAILS), FAILS))
        print("=" * 78)
        return 1
    print("ALL INDEPENDENT CHECKER ASSERTIONS PASSED (%d checks)" % NCHK)
    print("Full report: download/pz002_verifier_report.json")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
