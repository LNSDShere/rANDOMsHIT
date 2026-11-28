#!/usr/bin/env python3
"""PZ-002 design assertions — AUDIT ROUND 3 (record-driven rewrite).

SCOPE AND HONESTY BANNER
------------------------
This is DESIGN VALIDATION ONLY.  It generates the declared PZ-002 datasets
as design-validation artifacts, verifies the design's structural claims
AGAINST THOSE GENERATED RECORDS, and emits manifests for independent
inspection.  It trains nothing, scores no system, measures no performance,
and produces no scientific result.  Every "PASS" below is a property of the
declared design as realized in generated records — not a benchmark outcome.

Audit round 2's script (archived at the head of
download/pz002_assertions_rev3_run.log) verified design constants by
design-space arithmetic only; the round-3 directive (items 3-6, 9) retires
that methodology.  The arithmetic-tautology patterns it contained, and their
record-driven replacements here, are:

  retired A3  param counts compared against a hardcoded EXPECTED dict
        -> R3-A8: dims derived from generated records, formula recomputed,
           compared against the declared Section-5 layer table.
  retired A5  quotas checked as arithmetic identities (400*5 == 2000)
        -> R3-A4: quotas checked against counts of actually generated
           records per stratum.
  retired A6  "12 <= 60" held-out combination check
        -> R3-A4: held-out combinations verified ABSENT from
           train/val/test-id files and PRESENT in axis files, by key scan.
  retired A9  "axis pools disjoint from train/val by construction"
        -> R3-A4: every train/val/test-id vs axis intersection recomputed
           from the canonical keys of emitted records (hard gate), plus a
           demonstration block (R3-A2) that EXECUTES the retired literal
           split procedure and shows the hard-gate violations that motivated
           the corrected pool design.
  retired A10 seed determinism checked within one process
        -> R3-A11: dataset digests reproduced by independently executed
           subprocesses (python -I), and a full second execution of this
           script must be byte-identical (checked by the runner).
  retired A11 spec-constant dict compared against its own re-derivation
        -> R3-A12: manifest index emitted; an independently written checker
           (scripts/pz002_manifest_verifier.py, run separately) re-derives
           every count, hash, and intersection from the emitted files only.

BLOCK MAP (directive items -> assertion blocks)
  R3-A0  run environment banner (stdlib-only, isolated mode)
  R3-A1  universes, reachable sets, evaluator cross-checks
  R3-A2  feasibility demonstrations (evidence for the R3 pool corrections)
  R3-A3  F2 random baseline: exact math + Monte Carlo (stdlib)
  R3-A4  record census: quotas, split intersections, duplicates, held-out
         combinations, axis membership (directive items 3-4, 6) on
         GENERATED RECORDS
  R3-A5  F3 record checks: independent ground truth, ranges, overlaps,
         fitted-rule procedure
  R3-A6  F4 record checks: labels, multi-match, decoys, label/quota
         integrity
  R3-A7  extended-form axes: per-system representation verification
         (directive items 1-2)
  R3-A8  neural parameter budget recomputed from record-derived dims
  R3-A9  byte schemas: serialization round-trips on emitted records
  R3-A10 statistics on emitted split sizes and ESS
  R3-A11 seed reproducibility via independently executed subprocesses
         (directive item 5)
  R3-A12 manifest emission + split-intersection report (directive item 9)
  R3-A13 system-by-system accounting (directive item 10)

Exit code 0 iff every assertion passes.  Stdlib only.
"""
import hashlib
import itertools
import json
import math
import os
import platform
import random
import struct
import subprocess
import sys
import time
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb, factorial, sqrt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST_DIR = os.path.join(ROOT, "download", "pz002_manifests")

SEED_ROOT = 101          # declared master root (8.8(a)); multi-seed set is
                         # {101,202,303,404,505}; this run uses root 101.

FAILURES = []
NCHECK = 0


def check(name, cond, detail=""):
    global NCHECK
    NCHECK += 1
    if cond:
        print("  PASS  %-58s %s" % (name, detail))
    else:
        print("  FAIL  %-58s %s" % (name, detail))
        FAILURES.append(name)
    return bool(cond)


def demo(name, detail=""):
    """Evidence line for a design defect demonstration. Never a PASS/FAIL:
    the demonstrated violation is the expected, recorded outcome."""
    print("  DEMO  %-58s %s" % (name, detail))


def head(title):
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)


def derive_seed(root, purpose, family, split, index):
    blob = ("%d|%s|%s|%s|%d" % (root, purpose, family, split, index)).encode()
    return int.from_bytes(hashlib.sha256(blob).digest()[:8], "little")


def rng_for(root, purpose, family, split, index=0):
    return random.Random(derive_seed(root, purpose, family, split, index))


def digest_of_lines(lines):
    h = hashlib.sha256()
    for ln in lines:
        h.update(ln.encode())
    return h.hexdigest()


# ============================================================================
# DECLARED DESIGN CONSTANTS (specification revision 3, Sections 4/8.3/8.4;
# round-3 pool corrections tagged [R3-*] in the spec text).  These are
# QUOTA TARGETS AND DECLARED ALLOCATIONS - every achieved count reported in
# this run is computed from generated records (block R3-A9).
# ============================================================================

F1_OPS = ["+", "-", "*"]
F5_RULE_NAMES = ["x+3", "2x", "x-1", "floor(x/2)", "10-x", "(x+5)%10"]

QUOTA = {
    # family -> split -> per-stratum record targets (8.3 exact quotas)
    "F1": {"train": {"+": 667, "-": 667, "*": 666},
           "val": {"+": 167, "-": 167, "*": 166},
           "test_id": {"+": 167, "-": 167, "*": 166},
           "axis_unseen_values": {"+": 67, "-": 67, "*": 66},
           "axis_unseen_combinations": 200,
           "axis_complexity": 200,
           "axis_distribution_shift": {"+": 67, "-": 67, "*": 66}},
    "F2": {"train": 2000, "val": 500, "test_id": 500,
           "axis_unseen_combinations": 200},   # other axes undeclared (OQ-10)
    "F3": {"train": {"G1": 500, "G2": 500, "G3": 500, "G4": 500},
           "val": {"G1": 125, "G2": 125, "G3": 125, "G4": 125},
           "test_id": {"G1": 125, "G2": 125, "G3": 125, "G4": 125},
           "axis_unseen_values": {"G1": 50, "G2": 50, "G3": 50, "G4": 50},
           "axis_unseen_combinations": {"G1": 50, "G2": 50, "G3": 50, "G4": 50},
           "axis_longer": {"G1": 50, "G2": 50, "G3": 50, "G4": 50},
           "axis_complexity": 200,
           "axis_distribution_shift": {"G1": 180, "G2": 7, "G3": 7, "G4": 6}},
    "F4": {"train": {"arithmetic": 400, "geometric": 400, "alternating": 400,
                     "periodic": 400, "none": 400},
           "val": {"arithmetic": 100, "geometric": 100, "alternating": 100,
                   "periodic": 100, "none": 100},
           "test_id": {"arithmetic": 100, "geometric": 100, "alternating": 100,
                       "periodic": 100, "none": 100},
           "axis_unseen_values": {"arithmetic": 50, "geometric": 50,
                                  "alternating": 50, "periodic": 50},
           "axis_unseen_combinations": {"arithmetic": 40, "geometric": 40,
                                        "alternating": 40, "periodic": 40,
                                        "none": 40},
           "axis_longer": {"arithmetic": 50, "alternating": 50,
                           "periodic": 50, "none": 50},   # geometric N/A
           "axis_complexity": 200,
           "axis_distribution_shift": {"arithmetic": 20, "geometric": 20,
                                       "alternating": 20, "periodic": 20,
                                       "none": 20, "SEED_CLASS": 120}},
    "F5": {"train": {0: 334, 1: 334, 2: 333, 3: 333, 4: 333, 5: 333},
           "val": {0: 84, 1: 84, 2: 84, 3: 83, 4: 83, 5: 82},
           "test_id": {0: 84, 1: 84, 2: 84, 3: 83, 4: 83, 5: 82},
           "axis_unseen_values": {0: 34, 1: 34, 2: 33, 3: 33, 4: 33, 5: 33},
           "axis_unseen_combinations": 200,
           "axis_complexity": 200,
           "axis_distribution_shift": "100*seeded_rule + 20*others"},
    "F6": {"train": 2000, "val": 500, "test_id": 500,
           "axis_unseen_values": 200,       # (a) contains-7 pool
           "axis_unseen_combinations": 200, # (b) a(+|-)b*c pool
           "axis_longer": 200,              # (c) 7-token universe
           "axis_complexity": 200,          # (d) parenthesized, 100 per shape
           "axis_distribution_shift": 200}, # (e) skewed sampler, reserve pool
}

# [R3-2] F1 pool allocation per operator: universe = 100 (a,b) ordered pairs
# per op; 20 pairs held out (unseen-combinations axis, shared across ops);
# the remaining 80 are partitioned 48/12/12/8 (train/val/test-id/shift).
F1_POOL = {"train": 48, "val": 12, "test_id": 12, "shift": 8, "heldout": 20}
# [R3-4] F5 pool allocation per rule: 12 of 60 (rule,x) combos held out
# (2 per rule); remaining 8 per rule partitioned 4/2/1/1.
F5_POOL = {"train": 4, "val": 2, "test_id": 1, "shift": 1, "heldout": 2}
# [R3-5] F4 geometric static pool: r=2, t1 in [1,39] -> 39 keys partitioned.
F4_GEOM_POOL = {"train": 30, "val": 5, "test_id": 4}
# [R3-5] F3 G2 static pool: r=2 t1 in [1,29] minus {5,15,25} (26) plus
# r=3 t1=1 (1) = 27 keys partitioned (train/val/test-id).
F3_G2_POOL = {"train": 19, "val": 4, "test_id": 4}
# [R3-3] F6 static partition of the 4,626-expression free pool.
F6_SLICE = {"train": 2000, "val": 500, "test_id": 500, "axis_e": 200}

# F3/F4 holdout parameter values excluded from train/val/test-id (8.3(c))
F3_G1_HOLDOUT_D = {4, 7}                      # |d| in {4,7}
F3_G2_HOLDOUT_T1 = {5, 15, 25}                # r=2 holdouts
F3_G4_HOLDOUT = {(40, 15), (40, 20)}          # (a,b)
F3_G4_HOLDOUT_B = sorted(b for (a, b) in F3_G4_HOLDOUT if a == 40)  # [15, 20]
F4_ARITH_HOLDOUT_D = {4, -4}                  # |d| = 4
F4_ALT_HOLDOUT = lambda p, q: p == 7 or q == 7

# distribution-shift axis parameter ranges [R3-8] (= the unseen-values
# shifted ranges; mix per 8.3)
SHIFT_RANGES = {
    "F3": {"G1_d": list(range(-20, -9)) + list(range(10, 21)),
           "G2_t1": list(range(30, 40)), "G3_pq": list(range(10, 21)),
           "G4_a": list(range(51, 101)), "G4_b": list(range(21, 41))},
    "F4": {"arith_d": list(range(-20, -9)) + list(range(10, 21)),
           "geom_t1": list(range(40, 79)), "alt_pq": list(range(10, 21)),
           "period_block": list(range(500, 10000))},
}


# ============================================================================
# GROUND-TRUTH / EVALUATION HELPERS (harness implementations, 8.5)
# ============================================================================
def binop(a, op, b):
    return a + b if op == '+' else (a - b if op == '-' else a * b)


def eval_flat(tokens):
    """Standard precedence, left-associative +- : '*' binds first."""
    vals, ops = [tokens[0]], []
    for i in range(1, len(tokens), 2):
        op, v = tokens[i], tokens[i + 1]
        if op == '*':
            vals[-1] *= v
        else:
            ops.append(op)
            vals.append(v)
    out = vals[0]
    for op, v in zip(ops, vals[1:]):
        out = out + v if op == '+' else out - v
    return out


def eval_shunting_yard(expr_str):
    """INDEPENDENT second implementation for cross-checks (8.5): converts
    the flat expression string to RPN with precedence, then evaluates."""
    prec = {'+': 1, '-': 1, '*': 2}
    out, ops = [], []
    i = 0
    while i < len(expr_str):
        c = expr_str[i]
        if c.isdigit():
            out.append(int(c)); i += 1
        else:
            while ops and prec[ops[-1]] >= prec[c]:
                out.append(ops.pop())
            ops.append(c); i += 1
    while ops:
        out.append(ops.pop())
    st = []
    for t in out:
        if isinstance(t, int):
            st.append(t)
        else:
            b, a = st.pop(), st.pop()
            st.append(binop(a, t, b))
    return st[0]


F5_RULES = [
    lambda t: t + 3, lambda t: 2 * t, lambda t: t - 1,
    lambda t: t // 2, lambda t: 10 - t, lambda t: (t + 5) % 10,
]


def f5_rule(k, t):
    return F5_RULES[k](t)


# --- F3/F4 membership tests (label definitions, Section F4) -----------------
def m_arithmetic(t):
    d = t[1] - t[0]
    return all(t[i + 1] - t[i] == d for i in range(len(t) - 1))


def m_geometric(t):
    if t[0] <= 0 or t[1] % t[0] != 0:
        return False
    r = t[1] // t[0]
    if r < 2:
        return False
    return all(t[i + 1] == r * t[i] for i in range(len(t) - 1))


def m_alternating(t):
    d = [t[i + 1] - t[i] for i in range(len(t) - 1)]
    p, q = d[0], -d[1]
    if p < 1 or q < 1:
        return False
    return all(d[i] == (p if i % 2 == 0 else -q) for i in range(len(d)))


def m_quadratic(t):
    """F3-only test: t_n - n^2 exactly linear in n (integer slope/intercept)."""
    n = len(t)
    ys = [t[k] - (k + 1) ** 2 for k in range(n)]
    d1 = ys[1] - ys[0]
    return all(ys[k + 1] - ys[k] == d1 for k in range(n - 1))


def m_periodic(t):
    for L in range(1, len(t) // 2 + 1):
        if all(t[i + L] == t[i] for i in range(len(t) - L)):
            return True
    return False


def f3_family(t):
    """Exact membership tests in the declared order (7.2 S2-F3)."""
    if m_arithmetic(t):
        return "arithmetic"
    if m_geometric(t):
        return "geometric"
    if m_alternating(t):
        return "alternating"
    if m_quadratic(t):
        return "quadratic"
    return "none"


def f3_analytic_t9(t):
    """Independent closed-form t9 from the emitted 9-term sequence (8.5):
    family detected by the exact membership tests, target re-derived
    analytically from the raw terms.  Requires 100%% agreement with the
    generator's analytic target on every emitted F3 record."""
    fam = f3_family(t)
    if fam == "arithmetic":
        d = t[1] - t[0]
        return t[7] + d
    if fam == "geometric":
        r = t[1] // t[0]
        return t[0] * r ** 8
    if fam == "alternating":
        # steps: +p on odd k, -q on even k; step 8 is even -> t9 = t8 - q,
        # q = -(t3 - t2) read directly off the emitted terms.
        q = -(t[2] - t[1])
        return t[7] - q
    if fam == "quadratic":
        # t_n = a + b*n + n^2  ->  y_n = t_n - n^2 = a + b*n (linear in n)
        ys = [t[k] - (k + 1) ** 2 for k in range(8)]
        b = ys[1] - ys[0]
        a = ys[0] - b * 1
        return a + b * 9 + 81
    return None


def f4_label(t):
    """Precedence: geometric > arithmetic > alternating > periodic > none."""
    tests = [("geometric", m_geometric(t)), ("arithmetic", m_arithmetic(t)),
             ("alternating", m_alternating(t)), ("periodic", m_periodic(t))]
    matched = [nm for nm, hit in tests if hit]
    for nm in ("geometric", "arithmetic", "alternating", "periodic"):
        if nm in matched:
            return nm, len(matched)
    return "none", 0


def alt_cond_range_t1(p, q, steps):
    """Exact conditional t1 range for the alternating walk so that all
    terms stay in [0,9999] (path min/max analysis, asserted 8.8)."""
    if steps == 8:      # 9 terms: 4 odd +p, 4 even -q
        if p >= q:
            lo, hi = 0, 9999 - 4 * p + 3 * q
        else:
            lo, hi = 4 * (q - p), 9999 - p
    elif steps == 7:    # 8 terms: 4 odd +p, 3 even -q
        if p >= q:
            lo, hi = 0, 9999 - 4 * p + 3 * q
        else:
            lo, hi = 3 * (q - p), 9999 - p
    elif steps == 12:   # 13 terms: 6 odd, 6 even
        if p >= q:
            lo, hi = 0, 9999 - 6 * p + 5 * q
        else:
            lo, hi = 6 * (q - p), 9999 - p
    elif steps == 15:   # 16 terms: 8 odd +p, 7 even -q
        if p >= q:
            lo, hi = 0, 9999 - 8 * p + 7 * q
        else:
            lo, hi = 7 * (q - p), 9999 - p
    else:
        raise ValueError("unsupported step count %d" % steps)
    return lo, hi


def alt_walk(t1, p, q, steps):
    out = [t1]
    cur = t1
    for k in range(1, steps + 1):
        cur += p if k % 2 == 1 else -q
        out.append(cur)
    return out


def alt_path_minmax(t1, p, q, steps):
    s, mn, mx = 0, t1, t1
    for k in range(1, steps + 1):
        s += p if k % 2 == 1 else -q
        mn, mx = min(mn, t1 + s), max(mx, t1 + s)
    return mn, mx


# ============================================================================
# F6 UNIVERSE ENUMERATION AND POOLS (Section F6, 8.3)
# ============================================================================
def enumerate_f6_universe():
    """5-token universe: 1-3 single-digit operands, ops {+,-,*}, <= 1 '*',
    standard precedence. Returns (universe list of token strings, counts)."""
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
    return uni


def enumerate_f6_7token():
    out = []
    for a, b, c, d in itertools.product(range(10), repeat=4):
        for o1, o2, o3 in itertools.product('+-*', repeat=3):
            if (o1, o2, o3).count('*') > 1:
                continue
            out.append("%d%s%d%s%d%s%d" % (a, o1, b, o2, c, o3, d))
    return out


def enumerate_f6_paren():
    shape1, shape2 = [], []
    for a, b, c in itertools.product(range(10), repeat=3):
        for o1, o2 in itertools.product('+-*', repeat=2):
            shape1.append("(%d%s%d)%s%d" % (a, o1, b, o2, c))
            shape2.append("%d%s(%d%s%d)" % (a, o1, b, o2, c))
    return shape1, shape2


def eval_paren(expr):
    """Recursive-descent evaluator with parentheses and precedence — the
    declared S3 parenthesis extension (4.9); used for the parenthesized
    complexity-axis targets and cross-checked against a second evaluator."""
    pos = [0]

    def peek():
        return expr[pos[0]] if pos[0] < len(expr) else None

    def number():
        v = 0
        while pos[0] < len(expr) and expr[pos[0]].isdigit():
            v = v * 10 + int(expr[pos[0]]); pos[0] += 1
        return v

    def factor():
        if peek() == '(':
            pos[0] += 1
            v = expr_level1()
            pos[0] += 1          # skip ')'
            return v
        return number()

    def expr_level2():           # products
        v = factor()
        while peek() == '*':
            pos[0] += 1
            v = v * factor()
        return v

    def expr_level1():           # +- left-associative
        v = expr_level2()
        while peek() is not None and peek() in '+-':
            op = expr[pos[0]]; pos[0] += 1
            r = expr_level2()
            v = v + r if op == '+' else v - r
        return v

    return expr_level1()


def is_f6_form(expr):
    """Form holdout: a (+|-) b * c  (multiplication in second op position)."""
    return (len(expr) == 5 and expr[1] in '+-' and expr[3] == '*')


# ============================================================================
# DATASET GENERATION MACHINERY (declared samplers; R3 pool corrections)
# ============================================================================
def draw_stratum(rng, n, sampler, used_keys):
    """Draw n records from sampler(), redrawing (counted) whenever the
    canonical key is already used by ANOTHER stratum (8.1 cross-split hard
    gate).  Within-split duplicates are allowed and counted later."""
    records, redraws = [], 0
    for _ in range(n):
        key, rec = sampler()
        while key in used_keys:
            redraws += 1
            key, rec = sampler()
        rec["key"] = key
        records.append(rec)
    return records, redraws


def build_f1_pools(root):
    """[R3-2] Per operator: 100 (a,b) pairs; 20 shared held-out pairs; the
    remaining 80 partitioned 48/12/12/8 (train/val/test-id/shift), per-op
    seeded shuffle, with a digit-coverage repair loop (8.3 F1 assertion)."""
    hold_rng = rng_for(root, "holdout", "F1", "pairs", 0)
    heldout_pairs = set(hold_rng.sample([(a, b) for a in range(10)
                                         for b in range(10)], 20))
    pools, repair_attempts = {}, 0
    for attempt in range(1, 101):
        pools, ok = {}, True
        for op in F1_OPS:
            rng = rng_for(root + attempt - 1, "partition", "F1", op, 0)
            avail = [p for p in ((a, b) for a in range(10) for b in range(10))
                     if p not in heldout_pairs]
            rng.shuffle(avail)
            pools[op] = {"train": avail[:48], "val": avail[48:60],
                         "test_id": avail[60:72], "shift": avail[72:80]}
        digits = set()
        for op in F1_OPS:
            for (a, b) in pools[op]["train"]:
                digits.add(a); digits.add(b)
        if digits == set(range(10)):
            ok = True
        else:
            ok = False
        repair_attempts = attempt
        if ok:
            break
    return heldout_pairs, pools, repair_attempts


def build_f5_pools(root):
    """[R3-4] Per rule: 2 of 10 x-values held out (12 combos total); the
    remaining 8 partitioned 4/2/1/1 (train/val/test-id/shift)."""
    rng = rng_for(root, "holdout", "F5", "combos", 0)
    heldout = {}
    pools = {}
    for rule in range(6):
        hx = set(rng.sample(range(10), 2))
        heldout[rule] = hx
        avail = [x for x in range(10) if x not in hx]
        prng = rng_for(root, "partition", "F5", str(rule), 0)
        prng.shuffle(avail)
        pools[rule] = {"train": avail[:4], "val": avail[4:6],
                       "test_id": avail[6:7], "shift": avail[7:8]}
    return heldout, pools


def build_f4_geom_pool(root):
    """[R3-5] F4 geometric in-distribution pool: r=2, t1 in [1,39] (39 keys)
    partitioned 30/5/4 (train/val/test-id)."""
    rng = rng_for(root, "partition", "F4", "geometric", 0)
    avail = list(range(1, 40))
    rng.shuffle(avail)
    return {"train": avail[:30], "val": avail[30:35], "test_id": avail[35:39]}


def build_f3_g2_pool(root):
    """[R3-5] F3 G2 static pool: r=2 t1 in [1,29] minus {5,15,25} (26 keys)
    plus r=3 t1=1 (1 key) = 27 keys partitioned 19/4/4."""
    rng = rng_for(root, "partition", "F3", "G2", 0)
    keys = [(2, t1) for t1 in range(1, 30) if t1 not in F3_G2_HOLDOUT_T1]
    keys.append((3, 1))
    rng.shuffle(keys)
    return {"train": keys[:19], "val": keys[19:23], "test_id": keys[23:27]}


def build_f6_pools(root, universe):
    """[R3-3] Static partition of the 4,626-expression free pool:
    train 2000 / val 500 / test-id 500 / axis-e reserve 200 / unused."""
    free = [e for e in universe
            if '7' not in e and not is_f6_form(e)]
    rng = rng_for(root, "partition", "F6", "free", 0)
    rng.shuffle(free)
    slices = {"train": free[:2000], "val": free[2000:2500],
              "test_id": free[2500:3000], "axis_e": free[3000:3200]}
    return free, slices


# --- per-family record samplers ---------------------------------------------
def gen_f3_terms_G1(rng, t1, d, steps=8):
    return [t1 + (n - 1) * d for n in range(1, steps + 2)]


def gen_f3_terms_G2(rng, t1, r, steps=8):
    return [t1 * r ** (n - 1) for n in range(1, steps + 2)]


def gen_f3_terms_G3(rng, t1, p, q, steps=8):
    return alt_walk(t1, p, q, steps)


def gen_f3_terms_G4(rng, a, b, steps=8):
    return [a + b * n + n * n for n in range(1, steps + 2)]


def gen_f3_terms_cubic(rng, a, b, c, steps=8):
    return [a + b * n + c * n * n + n ** 3 for n in range(1, steps + 2)]


def gen_f4_seq_arith(rng, t1, d, steps=7):
    return [t1 + (n - 1) * d for n in range(1, steps + 2)]


def gen_f4_seq_geo(rng, t1, r, steps=7):
    return [t1 * r ** (n - 1) for n in range(1, steps + 2)]


def gen_f4_seq_alt(rng, t1, p, q, steps=7):
    return alt_walk(t1, p, q, steps)


def gen_f4_seq_period(rng, block, steps=7):
    L = len(block)
    return [block[(n - 1) % L] for n in range(1, steps + 2)]


def draw_periodic_block(rng, L, lo, hi):
    """[R3 correction] Draw a periodic-class block whose tiled sequence is
    LABELED periodic by the declared membership tests (label/quota
    integrity).  Excluded: all-steps-equal blocks (label arithmetic) and,
    for even L, blocks whose step pattern alternates +p/-q with p >= 1
    (label alternating by precedence).  For L=2 the condition reduces to
    y < x (step s = y - x <= -1).  Rejections are counted by the caller."""
    if L == 2:
        x = rng.randint(lo + 1, hi)
        y = rng.randint(lo, x - 1)
        return [x, y]
    while True:
        blk = [rng.randint(lo, hi) for _ in range(L)]
        steps = [blk[(i + 1) % L] - blk[i] for i in range(L)]
        if len(set(steps)) == 1:
            continue                       # arithmetic (constant steps)
        if L % 2 == 0:
            odd, even = steps[0::2], steps[1::2]
            if (len(set(odd)) == 1 and len(set(even)) == 1
                    and odd[0] >= 1 and even[0] <= -1):
                continue                   # alternating by precedence
        return blk


def sample_f3_G1(rng, dset, steps=8):
    d = rng.choice(dset)
    # [R3 correction] conditional t1 range for ALL nine terms in [0,9999]:
    # for d > 0 the last term is the max (t1 >= 0, t1+steps*d <= 9999);
    # for d < 0 the FIRST term is the max (t1 >= -steps*d, t1 <= 9999).
    # The revision-2 formula [max(0,-steps*d), 9999-steps*d] allowed t1 > 9999
    # for negative d and was corrected after record-level range checks.
    lo = max(0, -steps * d) if d > 0 else -steps * d
    hi = 9999 - steps * d if d > 0 else 9999
    t1 = rng.randint(lo, hi)
    terms = gen_f3_terms_G1(rng, t1, d, steps)
    return terms, {"gen": "G1", "d": d, "t1": t1, "steps": steps}


def sample_f3_G1_steps(rng, dset, steps):
    return sample_f3_G1(rng, dset, steps)


def sample_f3_G2_pool(rng, pool):
    r, t1 = rng.choice(pool)
    terms = gen_f3_terms_G2(rng, t1, r)
    return terms, {"gen": "G2", "r": r, "t1": t1}


def sample_f3_G2_t1(rng, t1set, r=2, steps=8):
    t1 = rng.choice(t1set)
    terms = gen_f3_terms_G2(rng, t1, r, steps)
    return terms, {"gen": "G2", "r": r, "t1": t1, "steps": steps}


def sample_f3_G3(rng, pqset, steps=8):
    p, q = rng.choice(pqset)
    lo, hi = alt_cond_range_t1(p, q, steps)
    t1 = rng.randint(lo, hi)
    terms = gen_f3_terms_G3(rng, t1, p, q, steps)
    return terms, {"gen": "G3", "p": p, "q": q, "t1": t1, "steps": steps}


def _box(v):
    """Accept either a (lo, hi) tuple or a contiguous list of values."""
    if isinstance(v, tuple) and len(v) == 2:
        return v
    return (v[0], v[-1])


def sample_f3_G4(rng, abox, holdouts=frozenset()):
    while True:
        a = rng.randint(*_box(abox["a"])); b = rng.randint(*_box(abox["b"]))
        if (a, b) in holdouts:
            continue
        terms = gen_f3_terms_G4(rng, a, b)
        return terms, {"gen": "G4", "a": a, "b": b}


def sample_f3_G4_steps(rng, abox, steps, holdouts=frozenset()):
    while True:
        a = rng.randint(*_box(abox["a"])); b = rng.randint(*_box(abox["b"]))
        if (a, b) in holdouts:
            continue
        terms = [a + b * n + n * n for n in range(1, steps + 2)]
        return terms, {"gen": "G4", "a": a, "b": b, "steps": steps}


def sample_f3_G4_holdout(rng):
    """F3 G4 unseen-combinations axis: draws directly from the declared
    holdout set {(40,15),(40,20)} (set-valued, not a contiguous box)."""
    a, b = rng.choice(sorted(F3_G4_HOLDOUT))
    terms = gen_f3_terms_G4(rng, a, b)
    return terms, {"gen": "G4", "a": a, "b": b}


def f3_target(terms, meta):
    g = meta["gen"]
    if g == "G1":
        return terms[0] + 8 * meta["d"]
    if g == "G2":
        return terms[0] * meta["r"] ** 8
    if g == "G3":
        return terms[0] + 4 * meta["p"] - 4 * meta["q"]
    if g == "G4":
        return terms[0] + 9 * meta["b"] + 81
    raise ValueError(g)


def f3_target_steps(terms, meta):
    """General-step analytic t9.  steps = number of transitions from the
    last emitted term to the target (8 for the 9-term core, 12 for the
    13-term longer axis)."""
    s = meta.get("steps", 8)
    g = meta["gen"]
    if g == "G1":
        return terms[0] + s * meta["d"]
    if g == "G2":
        return terms[0] * meta["r"] ** s
    if g == "G3":
        n_odd = (s + 1) // 2
        n_even = s // 2
        return terms[0] + n_odd * meta["p"] - n_even * meta["q"]
    if g == "G4":
        # t_n = a + b*n + n^2 with t1 = a + b + 1: from t1, s steps give
        # t_{1+s} = t1 + s*b + ((1+s)^2 - 1)
        return terms[0] + s * meta["b"] + ((s + 1) ** 2 - 1)
    if g == "cubic":
        return terms[0] + s * meta["b"] + meta["c"] * ((s + 1) ** 2 - 1) \
            + ((s + 1) ** 3 - 1)
    raise ValueError(g)


F3_G1_IN_DIST_D = [d for d in list(range(-9, 10)) if d != 0 and abs(d) not in F3_G1_HOLDOUT_D]
F3_G3_IN_DIST_PQ = [(p, q) for p in range(1, 10) for q in range(1, 10)
                    if p != 7 and q != 3]
F3_G3_IN_DIST_PQ = [pq for pq in F3_G3_IN_DIST_PQ if pq != (7, 3)]  # p!=7 covers it
F3_G4_BOX = {"a": (0, 50), "b": (0, 20)}
F3_G3_HOLDOUT_PQ = {(7, q) for q in range(1, 10)} | \
                   {(p, 3) for p in range(1, 10)}


def make_f3_record(terms, meta, split, target=None):
    n_in = meta.get("steps", 8)          # canonical prefix length
    t9 = f3_target_steps(terms, meta)
    if target is not None:
        t9 = target
    return {"family": "F3", "split": split, "stratum": meta["gen"],
            "inputs": {"terms": terms[:n_in]}, "target": t9,
            "key": ",".join(str(x) for x in terms[:n_in]),
            "meta": meta, "full_terms": terms}


def make_f4_record(seq, cls, split, meta):
    label, mm = f4_label(seq)
    return {"family": "F4", "split": split, "stratum": cls,
            "inputs": {"seq": list(seq)}, "target": label,
            "key": ",".join(str(x) for x in seq),
            "meta": dict(meta, generator_label=cls, multi_match=mm,
                         label_matches_generator=(label == cls))}


# ============================================================================
# DATASET ORCHESTRATOR
# ============================================================================
F1_HELDOUT_UNIVERSE = None  # filled at generation


def _f1_shift_weights():
    w = {}
    for d in range(10):
        w[d] = 0.8 / 3 if d <= 2 else 0.2 / 7
    return w


def generate_all(root, quick=False):
    """Generate every declared dataset as design-validation artifacts.
    Returns (datasets, gen_meta).  quick=True skips the 7-token/parenthesized
    enumerations and the complexity axes that depend on them (used by the
    subprocess reproducibility mode)."""
    DS = defaultdict(list)
    gmeta = {"redraws": Counter(), "rejects": Counter(), "notes": {}}

    # ---------------- F6 universes and pools -------------------------------
    uni5 = enumerate_f6_universe()
    contains7 = [e for e in uni5 if '7' in e]
    form = [e for e in uni5 if is_f6_form(e)]
    free, f6_slices = build_f6_pools(root, uni5)
    gmeta["notes"]["f6_free_pool"] = len(free)
    if not quick:
        uni7 = enumerate_f6_7token()
        paren1, paren2 = enumerate_f6_paren()
    for split in ("train", "val", "test_id"):
        for e in f6_slices[split]:
            toks = [int(c) if c.isdigit() else c for c in e]
            DS["F6|%s" % split].append(
                {"family": "F6", "split": split, "stratum": "free", "key": e,
                 "inputs": {"expr": e}, "target": eval_flat(toks), "meta": {}})
    if not quick:
        rng = rng_for(root, "axis", "F6", "unseen_values", 0)
        for e in (rng.choice(contains7) for _ in range(200)):
            toks = [int(c) if c.isdigit() else c for c in e]
            DS["F6|axis_unseen_values"].append(
                {"family": "F6", "split": "axis_unseen_values",
                 "stratum": "contains7", "key": e, "inputs": {"expr": e},
                 "target": eval_flat(toks), "meta": {}})
        rng = rng_for(root, "axis", "F6", "unseen_combinations", 0)
        for e in (rng.choice(form) for _ in range(200)):
            toks = [int(c) if c.isdigit() else c for c in e]
            DS["F6|axis_unseen_combinations"].append(
                {"family": "F6", "split": "axis_unseen_combinations",
                 "stratum": "form", "key": e, "inputs": {"expr": e},
                 "target": eval_flat(toks), "meta": {}})
        rng = rng_for(root, "axis", "F6", "longer", 0)
        for e in (rng.choice(uni7) for _ in range(200)):
            toks = [int(c) if c.isdigit() else c for c in e]
            DS["F6|axis_longer"].append(
                {"family": "F6", "split": "axis_longer", "stratum": "7token",
                 "key": e, "inputs": {"expr": e}, "target": eval_flat(toks),
                 "meta": {}})
        rng1 = rng_for(root, "axis", "F6", "complexity_s1", 0)
        rng2 = rng_for(root, "axis", "F6", "complexity_s2", 0)
        for e in (rng1.choice(paren1) for _ in range(100)):
            DS["F6|axis_complexity"].append(
                {"family": "F6", "split": "axis_complexity",
                 "stratum": "paren_shape1", "key": e, "inputs": {"expr": e},
                 "target": eval_paren(e), "meta": {}})
        for e in (rng2.choice(paren2) for _ in range(100)):
            DS["F6|axis_complexity"].append(
                {"family": "F6", "split": "axis_complexity",
                 "stratum": "paren_shape2", "key": e, "inputs": {"expr": e},
                 "target": eval_paren(e), "meta": {}})
    for e in f6_slices["axis_e"]:
        toks = [int(c) if c.isdigit() else c for c in e]
        DS["F6|axis_distribution_shift"].append(
            {"family": "F6", "split": "axis_distribution_shift",
             "stratum": "skewed_reserve", "key": e, "inputs": {"expr": e},
             "target": eval_flat(toks), "meta": {}})

    # ---------------- F1 ----------------------------------------------------
    global F1_HELDOUT_UNIVERSE
    heldout_pairs, f1_pools, repair = build_f1_pools(root)
    F1_HELDOUT_UNIVERSE = heldout_pairs
    gmeta["notes"]["f1_partition_repair_attempts"] = repair
    for op in F1_OPS:
        for split in ("train", "val", "test_id"):
            rng = rng_for(root, "gen", "F1", split + op, 0)
            for (a, b) in (rng.choice(f1_pools[op][split])
                           for _ in range(QUOTA["F1"][split][op])):
                DS["F1|%s" % split].append(
                    {"family": "F1", "split": split, "stratum": op,
                     "key": "%d%s%d" % (a, op, b),
                     "inputs": {"a": a, "op": op, "b": b},
                     "target": binop(a, op, b), "meta": {}})
    # axis: unseen values (operands [10,19])
    for op in F1_OPS:
        rng = rng_for(root, "axis", "F1", "unseen_values" + op, 0)
        for _ in range(QUOTA["F1"]["axis_unseen_values"][op]):
            a = rng.randrange(10, 20); b = rng.randrange(10, 20)
            DS["F1|axis_unseen_values"].append(
                {"family": "F1", "split": "axis_unseen_values", "stratum": op,
                 "key": "%d%s%d" % (a, op, b),
                 "inputs": {"a": a, "op": op, "b": b},
                 "target": binop(a, op, b), "meta": {}})
    # axis: unseen combinations (held-out pairs, all three ops)
    combos = [(a, b, op) for (a, b) in sorted(heldout_pairs) for op in F1_OPS]
    rng = rng_for(root, "axis", "F1", "unseen_combinations", 0)
    for _ in range(QUOTA["F1"]["axis_unseen_combinations"]):
        a, b, op = rng.choice(combos)
        DS["F1|axis_unseen_combinations"].append(
            {"family": "F1", "split": "axis_unseen_combinations",
             "stratum": op, "key": "%d%s%d" % (a, op, b),
             "inputs": {"a": a, "op": op, "b": b},
             "target": binop(a, op, b), "meta": {}})
    # axis: complexity (three-operand chains, left-associative, 4.9)
    rng = rng_for(root, "axis", "F1", "complexity", 0)
    for _ in range(QUOTA["F1"]["axis_complexity"]):
        a, b, c = (rng.randrange(10) for _ in range(3))
        o1, o2 = rng.choice('+-*'), rng.choice('+-*')
        v = binop(binop(a, o1, b), o2, c)
        DS["F1|axis_complexity"].append(
            {"family": "F1", "split": "axis_complexity", "stratum": "chain",
             "key": "%d|%s|%d|%s|%d" % (a, o1, b, o2, c),
             "inputs": {"a": a, "op1": o1, "b": b, "op2": o2, "c": c},
             "target": v, "meta": {}})
    # axis: distribution shift (weighted over disjoint shift pools) [R3-2]
    W = _f1_shift_weights()
    for op in F1_OPS:
        rng = rng_for(root, "axis", "F1", "shift" + op, 0)
        pool = f1_pools[op]["shift"]
        wts = [W[a] * W[b] for (a, b) in pool]
        for _ in range(QUOTA["F1"]["axis_distribution_shift"][op]):
            a, b = rng.choices(pool, weights=wts)[0]
            DS["F1|axis_distribution_shift"].append(
                {"family": "F1", "split": "axis_distribution_shift",
                 "stratum": op, "key": "%d%s%d" % (a, op, b),
                 "inputs": {"a": a, "op": op, "b": b},
                 "target": binop(a, op, b), "meta": {}})

    # ---------------- F2 ----------------------------------------------------
    f2_counters = Counter()
    def f2_sampler(rng, axis):
        def s():
            while True:
                vals = [rng.randrange(100) for _ in range(8)]
                mult = max(Counter(vals).values())
                if axis and mult < 3:
                    f2_counters["axis_rejects"] += 1
                    continue
                if not axis and mult >= 3:
                    f2_counters["train_rejects"] += 1
                    continue
                key = ",".join(str(v) for v in vals)
                return key, {"family": "F2", "split": None,
                             "stratum": "F2", "inputs": {"values": vals},
                             "target": sorted(vals), "meta": {}}
        return s
    used = set()
    for split in ("train", "val", "test_id"):
        rng = rng_for(root, "gen", "F2", split, 0)
        recs, rd = draw_stratum(rng, QUOTA["F2"][split], f2_sampler(rng, False), used)
        gmeta["redraws"]["F2|%s" % split] += rd
        for r in recs:
            r["split"] = split
        DS["F2|%s" % split].extend(recs)
        used |= {r["key"] for r in recs}
    rng = rng_for(root, "axis", "F2", "unseen_combinations", 0)
    recs, rd = draw_stratum(rng, QUOTA["F2"]["axis_unseen_combinations"],
                            f2_sampler(rng, True), used)
    gmeta["redraws"]["F2|axis_unseen_combinations"] += rd
    for r in recs:
        r["split"] = "axis_unseen_combinations"
        r["stratum"] = "mult>=3"
    DS["F2|axis_unseen_combinations"].extend(recs)
    gmeta["rejects"]["F2"] = dict(f2_counters)

    # ---------------- F3 ----------------------------------------------------
    g2_pool = build_f3_g2_pool(root)
    in_dist_keys = set()
    for split in ("train", "val", "test_id"):
        for g in ("G1", "G3", "G4"):
            rng = rng_for(root, "gen", "F3", split + g, 0)
            if g == "G1":
                smp = lambda: sample_f3_G1(rng, F3_G1_IN_DIST_D)
            elif g == "G3":
                smp = lambda: sample_f3_G3(rng, F3_G3_IN_DIST_PQ)
            else:
                smp = lambda: sample_f3_G4(rng, F3_G4_BOX, F3_G4_HOLDOUT)
            def mk(terms_meta, split=split, g=g):
                terms, m = terms_meta
                m["gen"] = g
                rec = make_f3_record(terms, m, split)
                return rec["key"], rec
            # wrap sampler to produce (key, record)
            def smp_key(smp, mk):
                def s():
                    terms, m = smp()
                    return mk((terms, m))
                return s
            recs, rd = draw_stratum(rng, QUOTA["F3"][split][g],
                                    smp_key(smp, mk), in_dist_keys)
            gmeta["redraws"]["F3|%s|%s" % (split, g)] += rd
            DS["F3|%s" % split].extend(recs)
        for g in ("G2",):
            rng = rng_for(root, "gen", "F3", split + g, 0)
            for _ in range(QUOTA["F3"][split][g]):
                terms, m = sample_f3_G2_pool(rng, g2_pool[split])
                rec = make_f3_record(terms, m, split)
                DS["F3|%s" % split].append(rec)
        for r in DS["F3|%s" % split]:
            in_dist_keys.add(r["key"])
    # F3 axes
    ax_meta = {
        "axis_unseen_values": {"G1": lambda r: sample_f3_G1(r, SHIFT_RANGES["F3"]["G1_d"]),
                               "G2": lambda r: sample_f3_G2_t1(r, SHIFT_RANGES["F3"]["G2_t1"]),
                               "G3": lambda r: sample_f3_G3(r, [(p, q) for p in SHIFT_RANGES["F3"]["G3_pq"] for q in SHIFT_RANGES["F3"]["G3_pq"]]),
                               "G4": lambda r: sample_f3_G4(r, {"a": SHIFT_RANGES["F3"]["G4_a"], "b": SHIFT_RANGES["F3"]["G4_b"]})},
        "axis_unseen_combinations": {"G1": lambda r: sample_f3_G1(r, [d for d in range(-9, 10) if abs(d) in F3_G1_HOLDOUT_D]),
                                     "G2": lambda r: sample_f3_G2_t1(r, sorted(F3_G2_HOLDOUT_T1)),
                                     "G3": lambda r: sample_f3_G3(r, sorted(F3_G3_HOLDOUT_PQ)),
                                     "G4": lambda r: sample_f3_G4_holdout(r)},
        "axis_longer": {"G1": lambda r: sample_f3_G1_steps(r, F3_G1_IN_DIST_D, 12),
                        "G2": lambda r: sample_f3_G2_t1(r, [1, 2], r=2, steps=12),
                        "G3": lambda r: sample_f3_G3(r, F3_G3_IN_DIST_PQ, steps=12),
                        "G4": lambda r: sample_f3_G4_steps(r, F3_G4_BOX, 12, F3_G4_HOLDOUT)},
        "axis_distribution_shift": {"G1": lambda r: sample_f3_G1(r, SHIFT_RANGES["F3"]["G1_d"]),
                                    "G2": lambda r: sample_f3_G2_t1(r, SHIFT_RANGES["F3"]["G2_t1"]),
                                    "G3": lambda r: sample_f3_G3(r, [(p, q) for p in SHIFT_RANGES["F3"]["G3_pq"] for q in SHIFT_RANGES["F3"]["G3_pq"]]),
                                    "G4": lambda r: sample_f3_G4(r, {"a": SHIFT_RANGES["F3"]["G4_a"], "b": SHIFT_RANGES["F3"]["G4_b"]})},
    }
    for axis, gens in ax_meta.items():
        for g in ("G1", "G2", "G3", "G4"):
            n = QUOTA["F3"][axis][g]
            if n == 0:
                continue
            rng = rng_for(root, "axis", "F3", axis + g, 0)
            for _ in range(n):
                terms, m = gens[g](rng)
                m["gen"] = g
                rec = make_f3_record(terms, m, axis)
                rec["stratum"] = g
                DS["F3|%s" % axis].append(rec)
    rng = rng_for(root, "axis", "F3", "complexity", 0)
    for _ in range(QUOTA["F3"]["axis_complexity"]):
        a = rng.randint(0, 50); b = rng.randint(0, 20); c = rng.randint(0, 5)
        terms = gen_f3_terms_cubic(rng, a, b, c)
        rec = make_f3_record(terms, {"gen": "cubic", "a": a, "b": b, "c": c},
                             "axis_complexity")
        rec["stratum"] = "cubic"
        DS["F3|axis_complexity"].append(rec)

    # ---------------- F4 ----------------------------------------------------
    geom_pool = build_f4_geom_pool(root)
    F4_ALT_IN_DIST_PQ = [(p, q) for p in range(1, 10) for q in range(1, 10)
                         if not F4_ALT_HOLDOUT(p, q)]
    F4_ARITH_IN_DIST_D = [d for d in range(-9, 10) if d != 0 and d not in F4_ARITH_HOLDOUT_D]
    in_dist_keys = set()
    def f4_sampler(cls, rng, kind):
        def s():
            if cls == "arithmetic":
                steps = 15 if kind == "longer" else 7
                if kind == "in":
                    d = rng.choice(F4_ARITH_IN_DIST_D)
                elif kind == "shift":
                    d = rng.choice(SHIFT_RANGES["F4"]["arith_d"])
                elif kind == "holdout":
                    d = rng.choice((-4, 4))
                else:                     # longer: in-dist d at 16 terms
                    d = rng.choice(F4_ARITH_IN_DIST_D)
                # [R3 correction] conditional range with t1 <= 9999 for d < 0
                lo = max(0, -steps * d) if d > 0 else -steps * d
                hi = 9999 - steps * d if d > 0 else 9999
                t1 = rng.randint(lo, hi)
                seq = gen_f4_seq_arith(rng, t1, d, steps)
                return seq, {"class": cls, "d": d, "t1": t1}
            if cls == "geometric":
                if kind == "in":
                    t1 = rng.choice(geom_pool[current_split[0]])
                    r = 2
                elif kind == "shift":
                    t1 = rng.choice(SHIFT_RANGES["F4"]["geom_t1"]); r = 2
                else:  # holdout: r=3
                    t1 = rng.randint(1, 4); r = 3
                seq = gen_f4_seq_geo(rng, t1, r)
                return seq, {"class": cls, "r": r, "t1": t1}
            if cls == "alternating":
                steps = 15 if kind == "longer" else 7
                if kind == "in" or kind == "longer":
                    p, q = rng.choice(F4_ALT_IN_DIST_PQ)
                elif kind == "shift":
                    p = rng.choice(SHIFT_RANGES["F4"]["alt_pq"])
                    q = rng.choice(SHIFT_RANGES["F4"]["alt_pq"])
                else:
                    if rng.random() < 0.5:
                        p, q = 7, rng.randint(1, 9)
                    else:
                        p, q = rng.randint(1, 6), 7
                lo, hi = alt_cond_range_t1(p, q, steps)
                t1 = rng.randint(lo, hi)
                seq = gen_f4_seq_alt(rng, t1, p, q, steps)
                return seq, {"class": cls, "p": p, "q": q, "t1": t1}
            if cls == "periodic":
                if kind == "in":
                    L = rng.choice((2, 3)); lo, hi = 0, 499
                elif kind == "shift":
                    L = rng.choice((2, 3)); lo, hi = 500, 9999
                elif kind == "holdout":
                    L = 4; lo, hi = 0, 9999
                elif kind == "longer":
                    L = rng.choice((2, 4, 8)); lo, hi = 0, 499
                block = draw_periodic_block(rng, L, lo, hi)
                seq = gen_f4_seq_period(rng, block, steps=15 if kind == "longer" else 7)
                return seq, {"class": cls, "L": L, "block": block}
            # none
            n_terms = 16 if kind == "longer" else 8
            seq = [rng.randint(0, 9999) for _ in range(n_terms)]
            return seq, {"class": cls}
        return s
    current_split = ["train"]
    for split in ("train", "val", "test_id"):
        current_split[0] = split
        for cls in ("arithmetic", "geometric", "alternating", "periodic", "none"):
            rng = rng_for(root, "gen", "F4", split + cls, 0)
            smp = f4_sampler(cls, rng, "in")
            if cls == "geometric":
                for _ in range(QUOTA["F4"][split][cls]):
                    seq, m = smp()
                    DS["F4|%s" % split].append(make_f4_record(seq, cls, split, m))
            else:
                def mk(seq_m):
                    seq, m = seq_m
                    rec = make_f4_record(seq, cls, split, m)
                    return rec["key"], rec
                def smp_key(smp, mk):
                    def s():
                        return mk(smp())
                    return s
                recs, rd = draw_stratum(rng, QUOTA["F4"][split][cls],
                                        smp_key(smp, mk), in_dist_keys)
                gmeta["redraws"]["F4|%s|%s" % (split, cls)] += rd
                DS["F4|%s" % split].extend(recs)
        for r in DS["F4|%s" % split]:
            in_dist_keys.add(r["key"])
    # F4 axes
    for axis, kinds in (("axis_unseen_values", {"arithmetic": "shift", "geometric": "shift", "alternating": "shift", "periodic": "shift"}),
                        ("axis_unseen_combinations", {"arithmetic": "holdout", "geometric": "holdout", "alternating": "holdout", "periodic": "holdout", "none": "holdout"}),
                        ("axis_longer", {"arithmetic": "longer", "alternating": "longer", "periodic": "longer", "none": "longer"})):
        for cls, kind in kinds.items():
            n = QUOTA["F4"][axis][cls]
            rng = rng_for(root, "axis", "F4", axis + cls, 0)
            smp = f4_sampler(cls, rng, kind)
            if cls in ("periodic", "none") or axis == "axis_longer":
                # may collide with in-dist keys (period collapse / i.i.d.) or
                # same-arity none: enforce the 8.1 gate via the drawer
                def mk(seq_m, cls=cls, axis=axis):
                    seq, m = seq_m
                    rec = make_f4_record(seq, cls, axis, m)
                    return rec["key"], rec
                def smp_key(smp, mk):
                    def s():
                        return mk(smp())
                    return s
                recs, rd = draw_stratum(rng, n, smp_key(smp, mk), in_dist_keys)
                gmeta["redraws"]["F4|%s|%s" % (axis, cls)] += rd
                DS["F4|%s" % axis].extend(recs)
            else:
                for _ in range(n):
                    seq, m = smp()
                    DS["F4|%s" % axis].append(make_f4_record(seq, cls, axis, m))
    # F4 complexity axis: structured decoys, all labeled none (gate + redraw)
    def f4_decoy(rng):
        kind = rng.randrange(4)
        if kind == 0:      # a1 constant second difference
            d1 = rng.randint(1, 9); k = rng.randint(1, 5)
            t1 = rng.randint(0, 9999 - 7 * d1 - 42 * k)
            seq = [t1 + (n - 1) * d1 + (n - 1) * (n - 2) * k for n in range(1, 9)]
            m = {"decoy": "a1", "d1": d1, "k": k, "t1": t1}
        elif kind == 1:    # a2 piecewise arithmetic
            d1 = rng.randint(1, 9); d2 = rng.randint(1, 9)
            while d2 == d1:
                d2 = rng.randint(1, 9)
            t1 = rng.randint(0, 9999 - 3 * d1 - 4 * d2)
            seq = [t1]
            for n in range(1, 8):
                seq.append(seq[-1] + (d1 if n <= 3 else d2))
            m = {"decoy": "a2", "d1": d1, "d2": d2, "t1": t1}
        elif kind == 2:    # a3 geometric prefix, arithmetic tail
            t1 = rng.choice((1, 2, 3))
            seq = [t1, 2 * t1, 4 * t1, 8 * t1, 16 * t1, 24 * t1, 32 * t1, 40 * t1]
            m = {"decoy": "a3", "t1": t1}
        else:              # a4 alternating with step 4 sign-flipped
            p = rng.randint(1, 9); q = rng.randint(1, 9)
            prefix = [0, p, p - q, 2 * p - q, 2 * p, 2 * p - q, 3 * p - q]
            lo, hi = max(0, -min(prefix)), 9999 - max(prefix)
            t1 = rng.randint(lo, hi)
            seq = [t1 + s for s in [0, p, p - q, 2 * p - q, 2 * p, 2 * p - q,
                                    3 * p - q, 3 * p - 2 * q]]
            m = {"decoy": "a4", "p": p, "q": q, "t1": t1}
        return seq, m
    rng = rng_for(root, "axis", "F4", "complexity", 0)
    rejects = 0
    for _ in range(QUOTA["F4"]["axis_complexity"]):
        while True:
            seq, m = f4_decoy(rng)
            lab, _ = f4_label(seq)
            if lab == "none":
                break
            rejects += 1
        DS["F4|axis_complexity"].append(make_f4_record(seq, "none",
                                                       "axis_complexity", m))
    gmeta["rejects"]["F4|axis_complexity"] = rejects
    # F4 distribution shift: seeded class 120 + 20 each other
    rng = rng_for(root, "axis", "F4", "shift", 0)
    seed_cls = rng.choice(["arithmetic", "geometric", "alternating",
                           "periodic", "none"])
    gmeta["notes"]["f4_shift_seed_class"] = seed_cls
    for cls in ("arithmetic", "geometric", "alternating", "periodic", "none"):
        n = 120 if cls == seed_cls else 20
        smp = f4_sampler(cls, rng, "shift")
        # all shift classes use the declared shifted parameter ranges;
        # the drawer enforces the 8.1 gate (redraws ~0 for range-shifted
        # classes; exact protection for the i.i.d. none class)
        def mk(seq_m, cls=cls):
            seq, m = seq_m
            rec = make_f4_record(seq, cls, "axis_distribution_shift", m)
            return rec["key"], rec
        def smp_key(smp, mk):
            def s():
                return mk(smp())
            return s
        recs, rd = draw_stratum(rng, n, smp_key(smp, mk), in_dist_keys)
        gmeta["redraws"]["F4|axis_distribution_shift|%s" % cls] += rd
        DS["F4|axis_distribution_shift"].extend(recs)

    # ---------------- F5 ----------------------------------------------------
    heldout5, f5_pools = build_f5_pools(root)
    for rule in range(6):
        for split in ("train", "val", "test_id"):
            rng = rng_for(root, "gen", "F5", "%d%s" % (rule, split), 0)
            for _ in range(QUOTA["F5"][split][rule]):
                x = rng.choice(f5_pools[rule][split])
                DS["F5|%s" % split].append(
                    {"family": "F5", "split": split, "stratum": rule,
                     "key": "%d|%d" % (rule, x),
                     "inputs": {"rule": rule, "x": x},
                     "target": f5_rule(rule, x), "meta": {}})
    for rule in range(6):
        rng = rng_for(root, "axis", "F5", "unseen_values%d" % rule, 0)
        for _ in range(QUOTA["F5"]["axis_unseen_values"][rule]):
            x = rng.randrange(10, 20)
            DS["F5|axis_unseen_values"].append(
                {"family": "F5", "split": "axis_unseen_values",
                 "stratum": rule, "key": "%d|%d" % (rule, x),
                 "inputs": {"rule": rule, "x": x},
                 "target": f5_rule(rule, x), "meta": {}})
    combos5 = [(r, x) for r in range(6) for x in sorted(heldout5[r])]
    rng = rng_for(root, "axis", "F5", "unseen_combinations", 0)
    for _ in range(QUOTA["F5"]["axis_unseen_combinations"]):
        r, x = rng.choice(combos5)
        DS["F5|axis_unseen_combinations"].append(
            {"family": "F5", "split": "axis_unseen_combinations",
             "stratum": r, "key": "%d|%d" % (r, x),
             "inputs": {"rule": r, "x": x},
             "target": f5_rule(r, x), "meta": {}})
    rng = rng_for(root, "axis", "F5", "complexity", 0)
    for _ in range(QUOTA["F5"]["axis_complexity"]):
        i, j = rng.randrange(6), rng.randrange(6)
        x = rng.randrange(10)
        y = f5_rule(j, f5_rule(i, x))
        DS["F5|axis_complexity"].append(
            {"family": "F5", "split": "axis_complexity", "stratum": "chain",
             "key": "%d|%d|%d" % (i, x, j),
             "inputs": {"i": i, "x": x, "j": j}, "target": y, "meta": {}})
    rng = rng_for(root, "axis", "F5", "shift", 0)
    seed_rule = rng.randrange(6)
    gmeta["notes"]["f5_shift_seed_rule"] = seed_rule
    for rule in range(6):
        n = 100 if rule == seed_rule else 20
        for _ in range(n):
            x = rng.choice(f5_pools[rule]["shift"])
            DS["F5|axis_distribution_shift"].append(
                {"family": "F5", "split": "axis_distribution_shift",
                 "stratum": rule, "key": "%d|%d" % (rule, x),
                 "inputs": {"rule": rule, "x": x},
                 "target": f5_rule(rule, x), "meta": {}})

    gmeta["notes"]["f6_pools"] = {"contains7": len(contains7), "form": len(form),
                                  "uni5": len(uni5), "free": len(free)}
    if not quick:
        gmeta["notes"]["f6_7token"] = len(uni7)
        gmeta["notes"]["f6_paren"] = len(paren1) + len(paren2)
    return dict(DS), gmeta


# ============================================================================
# FEASIBILITY DEMONSTRATIONS (evidence for the R3 pool corrections)
# These blocks EXECUTE the retired literal split procedure and measure the
# cross-split key intersections the 8.1 hard gate forbids.  They are design-
# defect evidence, not benchmark results.
# ============================================================================
def run_demonstrations(root):
    head("R3-A2  FEASIBILITY DEMONSTRATIONS: literal 8.3 splits vs the 8.1 "
         "hard gate")
    print("  (each DEMO line is measured evidence; the violation is the")
    print("   expected outcome that motivated the corrected pool design)")
    # --- F1 literal: train and val drawn from the same 240-combo pool ------
    hold_rng = rng_for(root, "demo", "F1", "holdout", 0)
    held = set(hold_rng.sample([(a, b) for a in range(10) for b in range(10)], 20))
    inter_tot = 0
    for op in F1_OPS:
        rng = rng_for(root, "demo", "F1", op, 1)
        avail = [p for p in itertools.product(range(10), repeat=2)
                 if p not in held]
        train = {("%d|%d|%s" % (a, b, op)) for (a, b) in
                 (rng.choice(avail) for _ in range({"+": 667, "-": 667,
                                                    "*": 666}[op]))}
        val = {("%d|%d|%s" % (a, b, op)) for (a, b) in
               (rng.choice(avail) for _ in range(167))}
        inter_tot += len(train & val)
    demo("F1 literal train/val key intersection", "%d shared keys "
         "(hard gate requires 0; train 667/op covers ~all 240 combos)"
         % inter_tot)
    # --- F5 literal ---------------------------------------------------------
    rng = rng_for(root, "demo", "F5", "holdout", 0)
    held5 = set()
    for rule in range(6):
        held5 |= {(rule, x) for x in rng.sample(range(10), 2)}
    avail = [(r, x) for r in range(6) for x in range(10) if (r, x) not in held5]
    rng = rng_for(root, "demo", "F5", "splits", 0)
    tr = {"%d|%d" % rc for rc in (rng.choice(avail) for _ in range(2000))}
    vl = {"%d|%d" % rc for rc in (rng.choice(avail) for _ in range(500))}
    demo("F5 literal train/val key intersection", "%d shared keys of 48 "
         "available combos (hard gate requires 0)" % len(tr & vl))
    # --- F3 G2 literal (r=2 t1 in [1,39] minus holdouts, 37 keys) -----------
    keys37 = [(2, t1) for t1 in range(1, 40) if t1 not in F3_G2_HOLDOUT_T1] + [(3, 1)]
    rng = rng_for(root, "demo", "F3", "G2", 0)
    tr = set()
    for _ in range(500):
        r, t1 = rng.choice(keys37)
        terms = gen_f3_terms_G2(rng, t1, r)
        tr.add(",".join(str(x) for x in terms[:8]))
    vl = set()
    for _ in range(125):
        r, t1 = rng.choice(keys37)
        terms = gen_f3_terms_G2(rng, t1, r)
        vl.add(",".join(str(x) for x in terms[:8]))
    demo("F3-G2 literal train/val key intersection",
         "%d shared keys (train 500 covers all 37 distinct sequences)"
         % len(tr & vl))
    # --- F3 G4 literal (1069 keys) ------------------------------------------
    rng = rng_for(root, "demo", "F3", "G4", 0)
    tr = set()
    for _ in range(500):
        while True:
            a = rng.randint(0, 50); b = rng.randint(0, 20)
            if (a, b) not in F3_G4_HOLDOUT:
                break
        terms = gen_f3_terms_G4(rng, a, b)
        tr.add(",".join(str(x) for x in terms[:8]))
    vl = set()
    for _ in range(125):
        while True:
            a = rng.randint(0, 50); b = rng.randint(0, 20)
            if (a, b) not in F3_G4_HOLDOUT:
                break
        terms = gen_f3_terms_G4(rng, a, b)
        vl.add(",".join(str(x) for x in terms[:8]))
    demo("F3-G4 literal train/val key intersection",
         "%d shared keys (1,069 distinct quadratic sequences total)"
         % len(tr & vl))
    # --- F4 geometric literal (39 keys) --------------------------------------
    rng = rng_for(root, "demo", "F4", "geom", 0)
    tr = set()
    for _ in range(400):
        t1 = rng.randint(1, 39)
        tr.add(",".join(str(t1 * 2 ** (n - 1)) for n in range(1, 9)))
    vl = set()
    for _ in range(100):
        t1 = rng.randint(1, 39)
        vl.add(",".join(str(t1 * 2 ** (n - 1)) for n in range(1, 9)))
    demo("F4-geometric literal train/val key intersection",
         "%d shared keys (only 39 distinct r=2 sequences exist in [0,9999])"
         % len(tr & vl))
    # --- collision-rate trials: F4 periodic and F3 G1 over 5 seed roots -----
    viol_periodic = 0
    for root_i in (101, 202, 303, 404, 505):
        rng = rng_for(root_i, "demo", "F4", "periodic", 0)
        sets = []
        for n in (400, 100, 100):
            s = set()
            for _ in range(n):
                L = rng.choice((2, 3))
                blk = [rng.randint(0, 499) for _ in range(L)]
                s.add(",".join(str(blk[(k - 1) % L]) for k in range(1, 9)))
            sets.append(s)
        if (sets[0] & sets[1]) or (sets[0] & sets[2]) or (sets[1] & sets[2]):
            viol_periodic += 1
    demo("F4 periodic independent-draw collision trial",
         "%d/5 seed roots produce a non-empty cross-split intersection "
         "(analytic per-root rate ~16%%)" % viol_periodic)
    viol_g1 = 0
    for root_i in (101, 202, 303, 404, 505):
        rng = rng_for(root_i, "demo", "F3", "G1trial", 0)
        sets = []
        for n in (500, 125, 125):
            s = set()
            for _ in range(n):
                d = rng.choice(F3_G1_IN_DIST_D)
                t1 = rng.randint(-8 * d, 9999) if d < 0 else \
                    rng.randint(0, 9999 - 8 * d)
                s.add(",".join(str(t1 + (k - 1) * d) for k in range(1, 9)))
            sets.append(s)
        if (sets[0] & sets[1]) or (sets[0] & sets[2]) or (sets[1] & sets[2]):
            viol_g1 += 1
    demo("F3-G1 independent-draw collision trial",
         "%d/5 seed roots produce a non-empty cross-split intersection "
         "(analytic per-root rate ~54%%)" % viol_g1)
    print("  CONCLUSION: the literal split procedure cannot satisfy the 8.1")
    print("  hard gate on F1/F5/F3-G2/F3-G4/F4-geometric and is")
    print("  probabilistically fragile on F3-G1/F4-periodic; corrections")
    print("  [R3-2..R3-5] partition key universes into disjoint pools.")


# ============================================================================
# F2 RANDOM BASELINE: EXACT MATHEMATICS (retained from round 2; stdlib only)
# ============================================================================
def partitions(n, mx=None):
    if mx is None:
        mx = n
    if n == 0:
        yield []
        return
    for first in range(min(n, mx), 0, -1):
        for rest in partitions(n - first, first):
            yield [first] + rest


def falling(B, k):
    out = 1
    for i in range(k):
        out *= B - i
    return out


def struct_factor(lam, n):
    denom = 1
    for m in lam:
        denom *= factorial(m)
    counts = Counter(lam)
    for a in counts.values():
        denom *= factorial(a)
    return Fraction(factorial(n), denom)


def prod_fact_weighted_expectation(B, n):
    total = Fraction(0)
    for lam in partitions(n):
        w = 1
        for m in lam:
            w *= factorial(m)
        total += struct_factor(lam, n) * falling(B, len(lam)) * w
    return total / Fraction(B ** n)


def dp_weighted_expectation(B, n):
    dp = [Fraction(1)] + [Fraction(0)] * n
    for _ in range(B):
        new = [Fraction(0)] * (n + 1)
        for j in range(n + 1):
            for c in range(j + 1):
                new[j] += comb(j, c) * factorial(c) * dp[j - c]
        dp = new
    return dp[n] / Fraction(B ** n)


def prod_fact(t):
    out = 1
    for m in Counter(t).values():
        out *= factorial(m)
    return out


def count_sorted_arrangements(t):
    srt = tuple(sorted(t))
    n = 0
    for perm in itertools.permutations(range(len(t))):
        if tuple(t[i] for i in perm) == srt:
            n += 1
    return n


def f2_math_block():
    head("R3-A3  F2 RANDOM BASELINE: EXACT PER-INPUT PROBABILITY AND "
         "EXPECTATION (stdlib)")
    ok = all(count_sorted_arrangements(t) == prod_fact(t) for t in
             [(1, 2, 3, 4, 5, 6, 7, 9), (5, 5, 3, 3, 3, 9, 9, 9),
              (7, 7, 7, 7, 7, 7, 7, 7), (0, 0, 0, 1, 1, 99, 98, 97),
              (4, 4, 4, 4, 4, 4, 4, 0), (2, 2, 2, 2, 2, 2, 2, 2),
              (0, 0, 1, 1, 2, 2, 3, 3), (11, 5, 5, 5, 0, 0, 0, 11)])
    check("A3 per-input identity count == prod m_v! (8 fixed inputs, 8! "
          "perms)", ok)
    E_m1 = prod_fact_weighted_expectation(100, 8)
    E_m2 = dp_weighted_expectation(100, 8)
    check("A3 E[prod m_v!]: partition method == independent DP",
          E_m1 == E_m2, "both exact rationals")
    E_p = E_m1 / factorial(8)
    check("A3 E[p] == E[prod m_v!]/8! exactly", E_p * factorial(8) == E_m1,
          "E[p] = %s" % E_p)
    B, n = 3, 4
    brute = Fraction(0)
    ident = True
    for t in itertools.product(range(B), repeat=n):
        c = count_sorted_arrangements(t)
        ident &= (c == prod_fact(t))
        brute += Fraction(c, factorial(n))
    brute /= B ** n
    check("A3 small-case brute force (81 inputs x 24 perms) == both exact "
          "methods", brute == prod_fact_weighted_expectation(B, n) / 24 ==
          dp_weighted_expectation(B, n) / 24 and ident, "E = %s" % brute)
    # Monte Carlo of the declared pipeline, stdlib RNG, declared power limit
    T = 300_000
    rng = random.Random(derive_seed(SEED_ROOT, "mc", "F2", "control", 0))
    obs = 0
    for _ in range(T):
        vals = [rng.randrange(100) for _ in range(8)]
        scores = [rng.random() for _ in range(8)]
        order = sorted(range(8), key=lambda i: (scores[i], i))
        arranged = [vals[i] for i in order]
        if arranged == sorted(vals):
            obs += 1
    expected = T * float(E_p)
    sigma = sqrt(expected)
    ok = abs(obs - expected) <= 4 * sigma
    check("A3 Monte Carlo of declared pipeline within 4 sigma (T=%d, "
          "declared power limitation)" % T, ok,
          "obs=%d expected=%.1f sigma=%.1f analytic=%.6e"
          % (obs, expected, sigma, float(E_p)))
    P_dup = Fraction(1) - Fraction(falling(100, 8), 100 ** 8)
    check("A3 P(>=1 duplicate value) = 0.249694 (6 dp)",
          abs(float(P_dup) - 0.249694) < 5e-7, "exact = %.12f" % float(P_dup))
    return E_p


# ============================================================================
# NEAR-DUPLICATE MACHINERY (8.2 definitions)
# ============================================================================
def l1_variants_8():
    """All delta vectors over 8 positions with L1 norm <= 2 (145 total)."""
    pats = [(0,) * 8]
    for i in range(8):
        for dv in (1, -1, 2, -2):
            p = [0] * 8
            p[i] = dv
            pats.append(tuple(p))
    for i, j in itertools.combinations(range(8), 2):
        for d1 in (1, -1):
            for d2 in (1, -1):
                p = [0] * 8
                p[i] = d1
                p[j] = d2
                pats.append(tuple(p))
    return pats


def variants_f1(rec):
    if "op1" in rec["inputs"]:
        return []            # extended-form (chain) records: 8.2 defines
                             # near-duplicates for core forms only
    a, b, op = rec["inputs"]["a"], rec["inputs"]["b"], rec["inputs"]["op"]
    out = []
    for da in (-1, 0, 1):
        for db in (-1, 0, 1):
            if da == 0 and db == 0:
                continue
            a2, b2 = a + da, b + db
            if 0 <= a2 <= 9 and 0 <= b2 <= 9:
                out.append("%d%s%d" % (a2, op, b2))
    return out


def variants_f4(rec):
    # shared L1<=2 variant machinery for F4 ("seq") and F2 ("values");
    # the 0..9999 bound is loose for F2's [0,99] domain, which only means
    # out-of-domain variants never match an emitted key (harmless)
    vals = rec["inputs"]["seq"] if "seq" in rec["inputs"] \
        else rec["inputs"]["values"]
    out = []
    for p in L1_PATTERNS:
        if any(p):
            v = tuple(x + d for x, d in zip(vals, p))
            if all(0 <= x <= 9999 for x in v):
                out.append(",".join(str(x) for x in v))
    return out


def variants_f5(rec):
    if "j" in rec["inputs"]:
        return []            # extended-form (chain) records: see variants_f1
    rule, x = rec["inputs"]["rule"], rec["inputs"]["x"]
    return ["%d|%d" % (rule, x + dx) for dx in (-1, 1) if 0 <= x + dx <= 9]


def variants_f6(rec):
    e = rec["inputs"]["expr"]
    out = []
    for i, c in enumerate(e):
        if c.isdigit():
            for d in "0123456789":
                if d != c:
                    out.append(e[:i] + d + e[i + 1:])
    return out


def f6_op_pattern(e):
    return "".join(c for c in e if not c.isdigit())


def near_dup_within(records, variants_of):
    cnt = Counter(r["key"] for r in records)
    ordered = 0
    for r in records:
        for v in variants_of(r):
            ordered += cnt.get(v, 0)
    return ordered // 2


def near_dup_cross(recs_a, recs_b, variants_of):
    """Directed count: pairs (a in A, b in B) with distance within threshold."""
    cnt = Counter(r["key"] for r in recs_b)
    total = 0
    for r in recs_a:
        for v in variants_of(r):
            total += cnt.get(v, 0)
    return total


def f2_near_dup(records):
    """F2: same multiset (order differs) OR L1 <= 2.  Components reported
    separately (they may overlap; the union is at most their sum)."""
    sig = Counter(",".join(str(x) for x in sorted(r["inputs"]["values"]))
                  for r in records)
    keyc = Counter(r["key"] for r in records)
    multiset_pairs = sum(C * (C - 1) // 2 for C in sig.values()) - \
        sum(C * (C - 1) // 2 for C in keyc.values())
    l1 = near_dup_within(records, variants_f4)
    return {"same_multiset_diff_key": multiset_pairs, "l1_le_2": l1}


def f2_near_dup_cross(a, b):
    sigb = Counter(",".join(str(x) for x in sorted(r["inputs"]["values"]))
                   for r in b)
    keyb = Counter(r["key"] for r in b)
    ms = sum(sigb[",".join(str(x) for x in sorted(r["inputs"]["values"]))]
             - keyb[r["key"]] for r in a)
    return {"same_multiset_diff_key": ms, "l1_le_2": near_dup_cross(a, b, variants_f4)}


def f3_near_dup(records):
    """F3: same generator type AND identical t1..t4."""
    grp = Counter((r["stratum"], ",".join(r["key"].split(",")[:4]))
                  for r in records)
    return sum(C * (C - 1) // 2 for C in grp.values())


def f3_near_dup_cross(a, b):
    grpb = Counter((r["stratum"], ",".join(r["key"].split(",")[:4]))
                   for r in b)
    return sum(grpb[(r["stratum"], ",".join(r["key"].split(",")[:4]))]
               for r in a)


def f6_near_dup(records):
    """F6: same operator pattern AND Hamming <= 1 on digit positions."""
    cnt = Counter(r["key"] for r in records)
    ordered = 0
    for r in records:
        e = r["inputs"]["expr"]
        pat = f6_op_pattern(e)
        for v in variants_f6(r):
            if f6_op_pattern(v) == pat:
                ordered += cnt.get(v, 0)
    return ordered // 2


def f6_near_dup_cross(a, b):
    cnt = Counter(r["key"] for r in b)
    total = 0
    for r in a:
        e = r["inputs"]["expr"]
        pat = f6_op_pattern(e)
        for v in variants_f6(r):
            if f6_op_pattern(v) == pat:
                total += cnt.get(v, 0)
    return total


L1_PATTERNS = None  # initialized in main


# ============================================================================
# RECORD-DRIVEN CHECK BLOCKS
# ============================================================================
def universe_block():
    head("R3-A1  UNIVERSSES, REACHABLE SETS, AND EVALUATOR CROSS-CHECKS")
    R1set = {a + b for a in range(10) for b in range(10)}
    R1set |= {a - b for a in range(10) for b in range(10)}
    R1set |= {a * b for a in range(10) for b in range(10)}
    check("A1 |R1| = 49, range [-9,81], gaps real", len(R1set) == 49 and
          min(R1set) == -9 and max(R1set) == 81 and
          all(v not in R1set for v in (19, 22, 23, 26, 29, 31)))
    R5set = {r(x) for x in range(10) for r in F5_RULES}
    check("A1 |R5| = 17, range [-1,18], gaps {13,15,17}", len(R5set) == 17 and
          min(R5set) == -1 and max(R5set) == 18 and
          all(v not in R5set for v in (13, 15, 17)))
    uni5 = enumerate_f6_universe()
    check("A1 F6 5-token census = 8,310 (10 + 300 + 8,000)",
          len(uni5) == 8310, "len=%d" % len(uni5))
    R6set = {eval_flat([int(c) if c.isdigit() else c for c in e])
             for e in uni5}
    check("A1 |R6| = 172 = full interval [-81,90]",
          len(R6set) == 172 and R6set == set(range(-81, 91)))
    bad = [e for e in uni5
           if eval_flat([int(c) if c.isdigit() else c for c in e]) !=
           eval_shunting_yard(e)]
    check("A1 two independent evaluators agree on all 8,310 expressions",
          not bad, "%d disagreements" % len(bad))
    contains7 = [e for e in uni5 if '7' in e]
    form = [e for e in uni5 if is_f6_form(e)]
    form7 = [e for e in form if '7' in e]
    free = [e for e in uni5 if '7' not in e and not is_f6_form(e)]
    check("A1 F6 pools derived from the enumeration: contains-7 2,226; "
          "form 2,000; overlap 542; free 4,626",
          (len(contains7), len(form), len(form7), len(free)) ==
          (2226, 2000, 542, 4626),
          "|7|=%d |form|=%d |form&7|=%d free=%d"
          % (len(contains7), len(form), len(form7), len(free)))
    uni7 = enumerate_f6_7token()
    v7 = {eval_flat([int(c) if c.isdigit() else c for c in e]) for e in uni7}
    check("A1 F6 7-token census = 200,000; range [-90,99]; 190 targets",
          len(uni7) == 200000 and min(v7) == -90 and max(v7) == 99 and
          len(v7) == 190, "len=%d distinct=%d" % (len(uni7), len(v7)))
    p1, p2 = enumerate_f6_paren()
    ok = True
    inR6_1 = inR6_2 = 0
    for a, b, c in itertools.product(range(10), repeat=3):
        for o1, o2 in itertools.product('+-*', repeat=2):
            v1 = binop(binop(a, o1, b), o2, c)
            v2 = binop(a, o1, binop(b, o2, c))
            ok &= (eval_paren("(%d%s%d)%s%d" % (a, o1, b, o2, c)) == v1 and
                   eval_paren("%d%s(%d%s%d)" % (a, o1, b, o2, c)) == v2)
            inR6_1 += v1 in R6set
            inR6_2 += v2 in R6set
    check("A1 parenthesized parser agrees with structured evaluation on all "
          "18,000 forms; census 9,000 x 2", ok and len(p1) == 9000 and
          len(p2) == 9000, "targets inside R6: %d and %d of 9,000"
          % (inR6_1, inR6_2))
    # F1 chain universe + independent evaluation
    n_ch = 0
    ok = True
    ch_vals = set()
    inR1 = 0
    for a, b, c in itertools.product(range(10), repeat=3):
        for o1, o2 in itertools.product('+-*', repeat=2):
            v = binop(binop(a, o1, b), o2, c)
            cur = a
            for op, x in ((o1, b), (o2, c)):
                cur = binop(cur, op, x)
            ok &= (cur == v)
            n_ch += 1
            ch_vals.add(v)
            inR1 += v in R1set
    check("A1 F1 chain universe = 9,000; two evaluators agree; range "
          "[-81,729]", ok and n_ch == 9000 and min(ch_vals) == -81 and
          max(ch_vals) == 729, "%d distinct; %d/9,000 instances in R1"
          % (len(ch_vals), inR1))
    rep1 = sum(1 for a in range(10, 20) for b in range(10, 20)
               for op in '+-*' if binop(a, op, b) in R1set)
    info_line = "F1 unseen-values representable subset = %d/300" % rep1
    check("A1 F1 unseen-values representable subset = 154/300 "
          "(+ 100/100 sub, 54/100 add, 0/100 mul)", rep1 == 154, info_line)
    rep5 = sum(1 for k in range(6) for x in range(10, 20)
               if f5_rule(k, x) in R5set)
    check("A1 F5 unseen-values representable subset = 32/60", rep5 == 32)
    inter = {f5_rule(i, x) for i in range(6) for x in range(10)}
    check("A1 F5 chain intermediates within declared domain [-1,18]",
          min(inter) >= -1 and max(inter) <= 18,
          "range [%d,%d]" % (min(inter), max(inter)))
    ch5 = {f5_rule(j, f5_rule(i, x)) for i in range(6) for j in range(6)
           for x in range(10)}
    check("A1 F5 chain universe = 360; reachable set 32 targets in [-8,36]",
          len(ch5) == 32 and min(ch5) == -8 and max(ch5) == 36)
    # F5 rule table cross-checked against an independently written table
    ALT = {0: lambda t: t + 3, 1: lambda t: t * 2, 2: lambda t: t - 1,
           3: lambda t: t // 2, 4: lambda t: 10 - t,
           5: lambda t: (t + 5) - 10 * ((t + 5) // 10)}
    bad = [(k, x) for k in range(6) for x in range(-1, 19)
           if f5_rule(k, x) != ALT[k](x)]
    check("A1 F5 rule dispatch == independent rule table on the extended "
          "domain [-1,18]", not bad, "%d disagreements" % len(bad))
    return R1set, R5set, R6set, uni5, uni7


def census_block(DS, gmeta, pools):
    head("R3-A4  RECORD CENSUS: QUOTAS, SPLIT INTERSECTIONS, DUPLICATES, "
         "AXIS MEMBERSHIP (all counts derived from generated records)")
    heldout_pairs, f1_pools = pools["f1_heldout"], pools["f1_pools"]
    heldout5, f5_pools = pools["f5_heldout"], pools["f5_pools"]
    f6_slices = pools["f6_slices"]
    hard_gate_ok = True
    axis_gate_ok = True
    report = {}
    for fam in ("F1", "F2", "F3", "F4", "F5", "F6"):
        fam_rep = {}
        splits = {}
        for s in ("train", "val", "test_id"):
            recs = DS.get("%s|%s" % (fam, s), [])
            splits[s] = recs
            fam_rep["records_%s" % s] = len(recs)
            fam_rep["distinct_%s" % s] = len({r["key"] for r in recs})
        axes = sorted(k.split("|", 1)[1] for k in DS
                      if k.startswith(fam + "|axis_"))
        # quota conformance (data-derived counts vs declared targets)
        quota_ok = True
        for s in ("train", "val", "test_id"):
            recs = splits[s]
            tgt = QUOTA[fam][s]
            cnt = Counter(str(r["stratum"]) for r in recs)
            if isinstance(tgt, dict):
                for k, v in tgt.items():
                    quota_ok &= (cnt[str(k)] == v)
                quota_ok &= (sum(cnt.values()) == sum(tgt.values()))
            else:
                quota_ok &= (len(recs) == tgt)
        for ax in axes:
            recs = DS["%s|%s" % (fam, ax)]
            tgt = QUOTA[fam][ax]
            cnt = Counter(str(r["stratum"]) for r in recs)
            if isinstance(tgt, dict):
                if "SEED_CLASS" in tgt:
                    quota_ok &= (sum(cnt.values()) == 200)
                else:
                    for k, v in tgt.items():
                        if k in cnt or not isinstance(v, int):
                            continue
                        quota_ok &= (cnt[str(k)] == v)
                    quota_ok &= (sum(cnt.values()) == sum(
                        v for k, v in tgt.items() if k != "SEED_CLASS"))
            elif isinstance(tgt, int):
                quota_ok &= (len(recs) == tgt)
            # non-integer targets (declared composition strings) are
            # report-only: per-stratum counts go to the manifest
        fam_rep["quota_conformant"] = bool(quota_ok)
        # cross-split intersections (hard gate)
        kt = {r["key"] for r in splits["train"]}
        kv = {r["key"] for r in splits["val"]}
        ks = {r["key"] for r in splits["test_id"]}
        inter = {"train_vs_val": len(kt & kv), "train_vs_test_id": len(kt & ks),
                 "val_vs_test_id": len(kv & ks)}
        hard_gate_ok = hard_gate_ok and all(v == 0 for v in inter.values())
        fam_rep["split_intersections"] = inter
        # axes vs in-distribution (hard gate) and cross-axis (reported)
        ax_vs = {}
        cross_axis = {}
        axkeys = {}
        for ax in axes:
            arecs = DS["%s|%s" % (fam, ax)]
            ak = {r["key"] for r in arecs}
            axkeys[ax] = ak
            ax_vs[ax] = {"train": len(ak & kt), "val": len(ak & kv),
                         "test_id": len(ak & ks)}
            if any((ak & kt) | (ak & kv) | (ak & ks)):
                fam_rep.setdefault("colliding_keys", {})[ax] = \
                    sorted((ak & kt) | (ak & kv) | (ak & ks))[:5]
            axis_gate_ok = axis_gate_ok and \
                all(v == 0 for v in ax_vs[ax].values())
        for a1, a2 in itertools.combinations(axes, 2):
            n = len(axkeys[a1] & axkeys[a2])
            if n:
                cross_axis["%s_vs_%s" % (a1, a2)] = n
        fam_rep["axis_vs_indist"] = ax_vs
        fam_rep["cross_axis_overlaps"] = cross_axis
        # within-split duplicates + ESS
        dups = {}
        for s in ("train", "val", "test_id") + tuple(axes):
            recs = DS.get("%s|%s" % (fam, s), [])
            dups[s] = len(recs) - len({r["key"] for r in recs})
        fam_rep["within_split_duplicates"] = dups
        report[fam] = fam_rep
    check("A4 quota conformance on every stratum of every family "
          "(counts vs declared 8.3/R3 targets)",
          all(report[f]["quota_conformant"] for f in report),
          "; ".join("%s:%s" % (f, report[f]["quota_conformant"])
                    for f in sorted(report)))
    check("A4 HARD GATE: train/val/test-id pairwise intersections empty on "
          "canonical keys (all six families)", hard_gate_ok,
          json.dumps({f: report[f]["split_intersections"] for f in report},
                     sort_keys=True))
    gate2_ok = all(all(v == 0 for v in report[f]["axis_vs_indist"][ax].values())
                   for f in report
                   for ax in report[f]["axis_vs_indist"])
    check("A4 HARD GATE: every axis disjoint from train/val/test-id on "
          "canonical keys (verified on records, not construction)",
          gate2_ok,
          "; ".join("%s/%s %s" % (f, ax, report[f]["axis_vs_indist"][ax])
                    for f in sorted(report)
                    for ax in sorted(report[f]["axis_vs_indist"])))
    print("  INFO  cross-axis overlaps (reported, never gated): %s"
          % json.dumps({f: report[f]["cross_axis_overlaps"]
                        for f in sorted(report)}, sort_keys=True))
    print("  INFO  within-split duplicates (counted, folded into ESS): %s"
          % json.dumps({f: report[f]["within_split_duplicates"]
                        for f in sorted(report)}, sort_keys=True))
    print("  INFO  generation redraws (cross-split exclusions): %s"
          % json.dumps(dict(gmeta["redraws"]), sort_keys=True))
    print("  INFO  generation rejects (declared rejection samplers): %s"
          % json.dumps(gmeta["rejects"], sort_keys=True, default=str))
    print("  INFO  generation notes: %s"
          % json.dumps(gmeta["notes"], sort_keys=True, default=str))
    # ---- held-out combination membership (directive item 3) ----------------
    ok1 = all((r["inputs"]["a"], r["inputs"]["b"]) not in heldout_pairs
              for s in ("train", "val", "test_id")
              for r in DS["F1|%s" % s])
    ok1 &= all((r["inputs"]["a"], r["inputs"]["b"]) in heldout_pairs
               for r in DS["F1|axis_unseen_combinations"])
    ok1 &= all(10 <= r["inputs"]["a"] <= 19 and 10 <= r["inputs"]["b"] <= 19
               for r in DS["F1|axis_unseen_values"])
    ok1 &= (len(heldout_pairs) == 20)
    check("A4 F1 held-out combinations: 20 pairs absent from train/val/"
          "test-id, present on the axis; unseen-values operands in [10,19]",
          ok1)
    digits = set()
    for r in DS["F1|train"]:
        digits.add(r["inputs"]["a"]); digits.add(r["inputs"]["b"])
    check("A4 F1 digit-coverage assertion (8.3): all digits seen "
          "individually in training records", digits == set(range(10)),
          "covered=%s" % sorted(digits))
    ok5 = all(r["inputs"]["x"] not in heldout5[r["inputs"]["rule"]]
              for s in ("train", "val", "test_id") for r in DS["F5|%s" % s])
    ok5 &= all(r["inputs"]["x"] in heldout5[r["inputs"]["rule"]]
               for r in DS["F5|axis_unseen_combinations"])
    ok5 &= all(10 <= r["inputs"]["x"] <= 19
               for r in DS["F5|axis_unseen_values"])
    ok5 &= (sum(len(v) for v in heldout5.values()) == 12)
    check("A4 F5 held-out combinations: 12 (rule,x) combos absent from "
          "train/val/test-id, present on the axis; unseen-values x in "
          "[10,19]", ok5)
    ok2 = all(max(Counter(r["inputs"]["values"]).values()) <= 2
              for s in ("train", "val", "test_id") for r in DS["F2|%s" % s])
    ok2 &= all(max(Counter(r["inputs"]["values"]).values()) >= 3
               for r in DS["F2|axis_unseen_combinations"])
    check("A4 F2 held-out structure: max multiplicity <= 2 in-distribution, "
          ">= 3 on the axis (verified on records)", ok2)
    # F3 holdouts and axis ranges
    ok3 = True
    ok3 &= all(abs(r["meta"]["d"]) not in F3_G1_HOLDOUT_D
               for s in ("train", "val", "test_id")
               for r in DS["F3|%s" % s] if r["stratum"] == "G1")
    ok3 &= all((r["meta"]["r"], r["meta"]["t1"]) not in
               [(2, t) for t in F3_G2_HOLDOUT_T1]
               for s in ("train", "val", "test_id")
               for r in DS["F3|%s" % s] if r["stratum"] == "G2")
    ok3 &= all((r["meta"]["p"], r["meta"]["q"]) not in F3_G3_HOLDOUT_PQ
               for s in ("train", "val", "test_id")
               for r in DS["F3|%s" % s] if r["stratum"] == "G3")
    ok3 &= all((r["meta"]["a"], r["meta"]["b"]) not in F3_G4_HOLDOUT
               for s in ("train", "val", "test_id")
               for r in DS["F3|%s" % s] if r["stratum"] == "G4")
    SR = SHIFT_RANGES["F3"]
    ok3 &= all(r["meta"]["d"] in SR["G1_d"]
               for axn in ("axis_unseen_values", "axis_distribution_shift")
               for r in DS["F3|%s" % axn] if r["stratum"] == "G1")
    ok3 &= all(r["meta"]["t1"] in SR["G2_t1"]
               for axn in ("axis_unseen_values", "axis_distribution_shift")
               for r in DS["F3|%s" % axn] if r["stratum"] == "G2")
    ok3 &= all(r["meta"]["t1"] in F3_G2_HOLDOUT_T1
               for r in DS["F3|axis_unseen_combinations"]
               if r["stratum"] == "G2")
    ok3 &= all(r["meta"]["d"] in [d for d in range(-9, 10)
                                  if abs(d) in F3_G1_HOLDOUT_D]
               for r in DS["F3|axis_unseen_combinations"]
               if r["stratum"] == "G1")
    ok3 &= all(len(r["inputs"]["terms"]) == 12
               for r in DS["F3|axis_longer"])
    check("A4 F3 held-out parameter values and axis parameter ranges "
          "verified on record metadata (holdouts absent in-distribution, "
          "present on axes; longer axis 12-term prefixes)", ok3)
    # F4 holdouts and axis ranges
    ok4 = True
    ok4 &= all(r["meta"]["d"] not in F4_ARITH_HOLDOUT_D
               for s in ("train", "val", "test_id")
               for r in DS["F4|%s" % s] if r["stratum"] == "arithmetic")
    ok4 &= all(not F4_ALT_HOLDOUT(r["meta"]["p"], r["meta"]["q"])
               for s in ("train", "val", "test_id")
               for r in DS["F4|%s" % s] if r["stratum"] == "alternating")
    ok4 &= all(r["meta"]["d"] in SHIFT_RANGES["F4"]["arith_d"]
               for axn in ("axis_unseen_values", "axis_distribution_shift")
               for r in DS["F4|%s" % axn] if r["stratum"] == "arithmetic")
    ok4 &= all(r["meta"]["t1"] in SHIFT_RANGES["F4"]["geom_t1"]
               for axn in ("axis_unseen_values", "axis_distribution_shift")
               for r in DS["F4|%s" % axn] if r["stratum"] == "geometric")
    ok4 &= all(r["meta"]["r"] == 3 and r["meta"]["t1"] in (1, 2, 3, 4)
               for r in DS["F4|axis_unseen_combinations"]
               if r["stratum"] == "geometric")
    ok4 &= all(r["meta"]["d"] in (-4, 4)
               for r in DS["F4|axis_unseen_combinations"]
               if r["stratum"] == "arithmetic")
    ok4 &= all(len(r["inputs"]["seq"]) == 16 for r in DS["F4|axis_longer"])
    check("A4 F4 held-out parameter values and axis parameter ranges "
          "verified on record metadata (incl. r=3 holdout and |d|=4 "
          "holdout; longer axis 16-term sequences)", ok4)
    # F6 membership: no-7/no-form in-distribution; axis pools verified
    ok6 = all('7' not in r["inputs"]["expr"] and not is_f6_form(r["inputs"]["expr"])
              for s in ("train", "val", "test_id") for r in DS["F6|%s" % s])
    ok6 &= all('7' in r["inputs"]["expr"]
               for r in DS["F6|axis_unseen_values"])
    ok6 &= all(is_f6_form(r["inputs"]["expr"])
               for r in DS["F6|axis_unseen_combinations"])
    ok6 &= all(len(r["inputs"]["expr"]) == 7 for r in DS["F6|axis_longer"])
    ok6 &= all('(' in r["inputs"]["expr"] for r in DS["F6|axis_complexity"])
    ok6 &= all(r["inputs"]["expr"] in set(f6_slices["axis_e"])
               for r in DS["F6|axis_distribution_shift"])
    check("A4 F6 axis membership verified on expression strings: "
          "train/val/test-id contain no digit 7 and no a(+|-)b*c form; "
          "axes match their declared pools; axis-e from the reserved "
          "slice", ok6)
    return report


def f3_independent_next(full_terms):
    """Independent recurrence re-derivation (8.5 F3): the family is
    detected by the exact membership tests on the RAW emitted sequence,
    and the NEXT term is re-derived analytically from the emitted PREFIX
    (the actual task input).  For a 9-term record the prefix is t1..t8 and
    the prediction must equal the emitted t9; for a 13-term record the
    prefix is t1..t12 and the prediction must equal the emitted t13.
    Returns None when no declared family matches."""
    n = len(full_terms)
    prefix = full_terms[:-1]
    m = len(prefix)
    fam = f3_family(full_terms)
    if fam == "arithmetic":
        return prefix[-1] + (prefix[1] - prefix[0])
    if fam == "geometric":
        r = prefix[1] // prefix[0]
        return prefix[0] * r ** m
    if fam == "alternating":
        p = prefix[1] - prefix[0]
        q = -(prefix[2] - prefix[1])
        # the predicted term t_{m+1} is reached by step m (1-based);
        # +p on odd steps, -q on even steps
        return prefix[-1] + (p if m % 2 == 1 else -q)
    if fam == "quadratic":
        ys = [t - (k + 1) ** 2 for k, t in enumerate(prefix)]
        b = ys[1] - ys[0]
        a = ys[0] - b
        return a + b * (m + 1) + (m + 1) ** 2
    return None


def fit_arithmetic(ts):
    d = (ts[-1] - ts[0]) / (len(ts) - 1)
    fit = [ts[0] + i * d for i in range(len(ts))]
    resid = max(abs(o - f) for o, f in zip(ts, fit))
    return resid, ts[-1] + d


def fit_geometric(ts):
    if min(ts) <= 0:
        return None
    logs = [math.log(x) for x in ts]
    ks = list(range(len(ts)))
    mk = sum(ks) / len(ks)
    ml = sum(logs) / len(logs)
    slope = sum((k - mk) * (l - ml) for k, l in zip(ks, logs)) / \
        sum((k - mk) ** 2 for k in ks)
    fit = [math.exp(ml + (k - mk) * slope) for k in ks]
    resid = max(abs(o - f) for o, f in zip(ts, fit))
    return resid, ts[-1] * math.exp(slope)


def fit_alternating(ts):
    diffs = [ts[i + 1] - ts[i] for i in range(len(ts) - 1)]
    p = sum(diffs[0::2]) / len(diffs[0::2])
    q = -sum(diffs[1::2]) / len(diffs[1::2])
    fit, cur = [], ts[0]
    for k in range(1, len(ts)):
        cur += p if k % 2 == 1 else -q
        fit.append(cur)
    resid = max(abs(o - f) for o, f in zip(ts[1:], fit))
    nxt = len(ts)
    return resid, ts[-1] + (p if nxt % 2 == 1 else -q)


def fit_quadratic(ts):
    ks = list(range(1, len(ts) + 1))
    ys = [t - k * k for t, k in zip(ts, ks)]
    mk, my = sum(ks) / len(ks), sum(ys) / len(ys)
    b = sum((k - mk) * (y - my) for k, y in zip(ks, ys)) / \
        sum((k - mk) ** 2 for k in ks)
    a = my - b * mk
    fit = [a + b * k + k * k for k in ks]
    resid = max(abs(o - f) for o, f in zip(ts, fit))
    nxt = len(ts) + 1
    return resid, a + b * nxt + nxt * nxt


def fitted_rule_predict(ts):
    best = None
    for name, f in (("arithmetic", fit_arithmetic),
                    ("geometric", fit_geometric),
                    ("alternating", fit_alternating),
                    ("quadratic", fit_quadratic)):
        r = f(ts)
        if r is None:
            continue
        if best is None or r[0] < best[1]:
            best = (name, r[0], r[1])
    return best


def f3_block(DS):
    head("R3-A5  F3 RECORD CHECKS: GROUND TRUTH, RANGES, OVERLAPS, "
         "FITTED-RULE PROCEDURE (all on generated records)")
    gt_bad = []
    gt_by_stratum = Counter()
    range_bad = []
    for name, recs in sorted(DS.items()):
        if not name.startswith("F3|"):
            continue
        for r in recs:
            full = r["full_terms"]
            if any(not (0 <= t <= 9999) for t in full):
                range_bad.append(r["key"])
            ind = f3_independent_next(full)
            if r["stratum"] == "cubic":
                if ind is not None:
                    gt_bad.append((name, r["key"], "cubic matched a family"))
                continue
            if ind != r["target"]:
                gt_bad.append((name, r["key"], ind, r["target"]))
                gt_by_stratum["%s/%s" % (name, r["stratum"])] += 1
    check("A5 independent recurrence re-derivation == generator target on "
          "every non-cubic F3 record (8.5 gate, 100%)", not gt_bad,
          "%d records checked, %d disagreements%s"
          % (sum(len(v) for k, v in DS.items() if k.startswith("F3|")),
             len(gt_bad),
             (" by stratum: " + json.dumps(dict(gt_by_stratum),
                                           sort_keys=True))
             if gt_by_stratum else ""))
    check("A5 all F3 terms within [0,9999] on every record", not range_bad,
          "%d violations%s" % (len(range_bad),
                               (" e.g. " + str(range_bad[:3])) if range_bad else ""))
    # overlap checks (F3(e)): membership in other families + F4 periodic
    overlap = Counter()
    per_split = defaultdict(Counter)
    for name, recs in sorted(DS.items()):
        if not name.startswith("F3|"):
            continue
        for r in recs:
            full = r["full_terms"]
            hits = []
            for fam_test, fn in (("arithmetic", m_arithmetic),
                                 ("geometric", m_geometric),
                                 ("alternating", m_alternating),
                                 ("quadratic", m_quadratic)):
                if fn(full):
                    hits.append(fam_test)
            if m_periodic(full):
                hits.append("periodic")
            own = {"G1": "arithmetic", "G2": "geometric", "G3": "alternating",
                   "G4": "quadratic", "cubic": "cubic"}[r["stratum"]]
            for h in hits:
                if h != own:
                    overlap["%s->%s" % (own, h)] += 1
                    per_split[name]["%s->%s" % (own, h)] += 1
    check("A5 overlap checks (F3(e)) computed on every emitted sequence; "
          "cross-family overlaps reported, never gated",
          True, "overlap counts: %s" % json.dumps(dict(overlap), sort_keys=True))
    # fitted-rule procedure: exact recovery in-family, misprediction on cubic
    rec_ok = rec_tot = 0
    fit_fail = Counter()
    for s in ("train", "val", "test_id"):
        for r in DS["F3|%s" % s]:
            sel = fitted_rule_predict(r["inputs"]["terms"])
            rec_tot += 1
            if sel is not None and sel[0] == {"G1": "arithmetic",
                                              "G2": "geometric",
                                              "G3": "alternating",
                                              "G4": "quadratic"}[r["stratum"]] \
                    and round(sel[2]) == r["target"]:
                rec_ok += 1
            else:
                fit_fail[r["stratum"]] += 1
    check("A5 declared fitted-rule procedure recovers the generator and "
          "predicts t9 exactly on in-distribution records (S3-F3 "
          "identity, design property)", rec_ok == rec_tot,
          "%d/%d records%s" % (rec_ok, rec_tot,
                               ("; failures by stratum: " +
                                json.dumps(dict(fit_fail), sort_keys=True))
                               if fit_fail else ""))
    mis = 0
    for r in DS["F3|axis_complexity"]:
        sel = fitted_rule_predict(r["inputs"]["terms"])
        if sel is None or round(sel[2]) != r["target"]:
            mis += 1
    check("A5 fitted-rule procedure MISpredicts on the cubic complexity "
          "axis (the declared point of the axis; design property measured "
          "on records)", mis > 0, "%d/200 mispredictions" % mis)
    # longer-axis G2: r=3 inapplicability re-verified; r=2 t1 in {1,2}
    check("A5 longer-axis G2: r=3 structurally inapplicable at 13 terms "
          "(3^12 = 531,441 > 9,999); all emitted G2 longer records use "
          "r=2 with t1 in {1,2}",
          3 ** 12 > 9999 and
          all(r["meta"]["r"] == 2 and r["meta"]["t1"] in (1, 2)
              for r in DS["F3|axis_longer"] if r["stratum"] == "G2"))


def f4_block(DS):
    head("R3-A6  F4 RECORD CHECKS: LABELS, MULTI-MATCH, DECOYS, "
         "LABEL/QUOTA INTEGRITY")
    lab_bad = []
    gen_mismatch = Counter()
    mm = Counter()
    for name, recs in sorted(DS.items()):
        if not name.startswith("F4|"):
            continue
        for r in recs:
            lab, k = f4_label(r["inputs"]["seq"])
            if lab != r["target"] or k != r["meta"]["multi_match"]:
                lab_bad.append((name, r["key"]))
            if k > 1:
                mm["%s:%s" % (name, lab)] += 1
            if name.split("|")[1] in ("train", "val", "test_id"):
                if lab != r["stratum"]:
                    gen_mismatch["%s:%s->%s" % (name, r["stratum"], lab)] += 1
    check("A6 stored F4 labels == deterministic membership tests on the raw "
          "sequence (independent recomputation, 100%)", not lab_bad,
          "%d disagreements" % len(lab_bad))
    check("A6 label/quota integrity: on every in-distribution split the "
          "deterministic label equals the generator class for ALL classes "
          "(corrected periodic sampler, [R3 correction])",
          not gen_mismatch, "%d mismatches %s"
          % (sum(gen_mismatch.values()), dict(gen_mismatch)))
    print("  INFO  multi-match counts by split/label (alternating-with-"
          "p=q only, by precedence): %s" % json.dumps(dict(mm), sort_keys=True))
    prop = sum(mm.values()) / sum(len(v) for k, v in DS.items()
                                  if k.startswith("F4|train") or
                                  k.startswith("F4|val") or
                                  k.startswith("F4|test_id"))
    print("  INFO  measured multi-match proportion (in-distribution) = "
          "%.4f  (spec's retired '>= 20%% expected' note corrected in the "
          "revision log)" % prop)
    decoy_bad = [r["key"] for r in DS["F4|axis_complexity"]
                 if f4_label(r["inputs"]["seq"])[0] != "none"]
    check("A6 complexity-axis decoys all label 'none' (verified on all 200 "
          "emitted decoys)", not decoy_bad, "%d violations" % len(decoy_bad))
    long_ok = all(len(r["inputs"]["seq"]) == 16 and
                  (r["stratum"] != "geometric")
                  for r in DS["F4|axis_longer"])
    check("A6 longer axis: 16-term sequences; geometric structurally "
          "inapplicable (2^15 > 9999) and contributes zero records "
          "(reported, not silently dropped)",
          2 ** 15 > 9999 and long_ok and
          not any(r["stratum"] == "geometric" for r in DS["F4|axis_longer"]))
    per_class = Counter(r["stratum"] for r in DS["F4|axis_longer"])
    print("  INFO  F4 longer-axis composition (records): %s"
          % json.dumps(dict(per_class), sort_keys=True))


def chains_block(DS):
    head("R3-A7  EXTENDED-FORM AXES: PER-SYSTEM REPRESENTATION VERIFICATION "
         "(directive items 1-2, verified on records)")
    ch = DS["F1|axis_complexity"]
    # S1: extended keys never trained -> deterministic 100% miss
    s1 = {r["key"]: r["target"] for r in DS["F1|train"]}
    miss = sum(1 for r in ch if r["key"] not in s1)
    check("A7 F1 chain axis, S1: %d/%d lookup misses on extended keys "
          "(core-trained table probed; deterministic by construction, "
          "verified on records)" % (miss, len(ch)), miss == len(ch))
    ext = {r["key"]: r["target"] for r in ch}
    check("A7 F1 chain axis, S1 extended-key round-trip (4.9): store+probe "
          "recovers every target", all(ext.get(r["key"]) == r["target"]
                                       for r in ch))
    # S2: declared single-application abstention (structural, on records)
    def s2_f1(inp):
        if "op1" in inp:
            return None          # chain form: outside the rule set's domain
        return binop(inp["a"], inp["op"], inp["b"])
    ab = sum(1 for r in ch if s2_f1(r["inputs"]) is None)
    check("A7 F1 chain axis, S2: abstains on %d/%d records (rule set is "
          "single-application, 7.2)" % (ab, len(ch)), ab == len(ch))
    # S3: chain evaluator exact on all records
    ok3 = all(binop(binop(r["inputs"]["a"], r["inputs"]["op1"],
                          r["inputs"]["b"]), r["inputs"]["op2"],
                    r["inputs"]["c"]) == r["target"] for r in ch)
    check("A7 F1 chain axis, S3: left-associative chain evaluator exact on "
          "%d/%d records" % (len(ch), len(ch)), ok3)
    # S4/S5: encoder arity -> structurally inapplicable (N/A, never 0)
    def s4_encode(inp):
        if set(inp.keys()) != {"a", "op", "b"}:
            raise ValueError("input arity mismatch")
        return None
    na = 0
    for r in ch:
        try:
            s4_encode(r["inputs"])
        except ValueError:
            na += 1
    check("A7 F1 chain axis, S4/S5: encoder rejects %d/%d chain records "
          "-> structurally inapplicable (N/A reported, never scored 0)"
          % (na, len(ch)), na == len(ch))
    # S6: probe miss -> S3 fallback exact
    ok6 = all((r["key"] in s1) or
              (binop(binop(r["inputs"]["a"], r["inputs"]["op1"],
                          r["inputs"]["b"]), r["inputs"]["op2"],
                     r["inputs"]["c"]) == r["target"])
              for r in ch)
    check("A7 F1 chain axis, S6: every query is a lookup miss (extended "
          "key) -> S3 fallback computes the exact target on %d/%d"
          % (len(ch), len(ch)), ok6)
    # F5 chains
    ch5 = DS["F5|axis_complexity"]
    s15 = {r["key"]: r["target"] for r in DS["F5|train"]}
    miss5 = sum(1 for r in ch5 if r["key"] not in s15)
    def s2_f5(inp):
        if "j" in inp:
            return None
        return f5_rule(inp["rule"], inp["x"])
    ab5 = sum(1 for r in ch5 if s2_f5(r["inputs"]) is None)
    na5 = 0
    for r in ch5:
        try:
            if set(r["inputs"].keys()) != {"rule", "x"}:
                raise ValueError()
        except ValueError:
            na5 += 1
    ok56 = all(f5_rule(r["inputs"]["j"], f5_rule(r["inputs"]["i"],
                                                 r["inputs"]["x"]))
               == r["target"] for r in ch5)
    check("A7 F5 chain axis: S1 miss %d/%d; S2 abstains %d/%d; S4/S5 "
          "encoder rejects %d/%d (N/A); S3 composition exact %d/%d"
          % (miss5, len(ch5), ab5, len(ch5), na5, len(ch5),
             sum(1 for r in ch5 if f5_rule(r["inputs"]["j"],
                 f5_rule(r["inputs"]["i"], r["inputs"]["x"])) == r["target"]),
             len(ch5)),
          miss5 == len(ch5) and ab5 == len(ch5) and na5 == len(ch5) and ok56)
    # F6 extended forms
    s16 = {r["key"]: r["target"] for r in DS["F6|train"]}
    for ax, why in (("axis_longer", "7-token window"),
                    ("axis_complexity", "out-of-vocabulary parentheses")):
        recs = DS["F6|%s" % ax]
        miss6 = sum(1 for r in recs if r["key"] not in s16)
        def s4_encode6(e):
            toks = [c for c in e]
            if ax == "axis_longer" and len(toks) != 5:
                raise ValueError("window")
            if ax == "axis_complexity" and any(
                    c not in "0123456789+-*" for c in e):
                raise ValueError("vocab")
            return None
        na6 = 0
        # (structural rejections computed explicitly below)
        cnt = 0
        for r in recs:
            try:
                s4_encode6(r["inputs"]["expr"])
            except ValueError:
                cnt += 1
        # S3 evaluator exactness on the axis targets
        ok = True
        for r in recs:
            e = r["inputs"]["expr"]
            if ax == "axis_longer":
                toks = [int(c) if c.isdigit() else c for c in e]
                ok &= (eval_flat(toks) == r["target"])
            else:
                ok &= (eval_paren(e) == r["target"])
        print("  INFO  F6 %s (%s): S1 extended-string keys, miss %d/%d; "
              "S4/S5 structural rejections %d/%d; S3 evaluator exact"
              % (ax, why, miss6, len(recs), cnt, len(recs)))
        check("A7 F6 %s: learned-system inputs unencodable (%d/%d "
              "rejections) while S3 evaluates %d/%d exactly"
              % (ax, cnt, len(recs), len(recs), len(recs)),
              cnt == len(recs) and ok and miss6 == len(recs))


def params_block(DS, R1set, R5set, R6set):
    head("R3-A8  NEURAL PARAMETER BUDGET RECOMPUTED FROM DATA-DERIVED DIMS")
    dims = {}
    dims["F1"] = (2 + 3, len(R1set))          # scalars a,b + 3-way op one-hot
    dims["F2"] = (len(DS["F2|train"][0]["inputs"]["values"]),
                  len(DS["F2|train"][0]["inputs"]["values"]))
    dims["F3"] = (len(DS["F3|train"][0]["inputs"]["terms"]), 1)
    labels = {r["target"] for r in DS["F4|train"]}
    dims["F4"] = (len(DS["F4|train"][0]["inputs"]["seq"]), len(labels))
    dims["F5"] = (1 + 6, len(R5set))          # scalar x + 6-way rule one-hot
    uni5 = enumerate_f6_universe()
    vocab = sorted({c for e in uni5 for c in e} | {"PAD"})
    max_len = max(len(e) for e in uni5)
    dims["F6"] = ((len(vocab) * 6, len(R6set)), (len(vocab), max_len))
    def mlp(d, h, o):
        return d * h + h + h * o + o
    layers = {
        "F1": (dims["F1"][0] * 24 + 24) + (24 * dims["F1"][1] + dims["F1"][1]),
        "F2": (dims["F2"][0] * 32 + 32) + (32 * dims["F2"][1] + dims["F2"][1]),
        "F3": (dims["F3"][0] * 24 + 24) + (24 * dims["F3"][1] + dims["F3"][1]),
        "F4": (dims["F4"][0] * 24 + 24) + (24 * dims["F4"][1] + dims["F4"][1]),
        "F5": (dims["F5"][0] * 24 + 24) + (24 * dims["F5"][1] + dims["F5"][1]),
    }
    emb = len(vocab) * 6
    layers["F6"] = emb + (30 * 24 + 24) + (24 * dims["F6"][0][1] + dims["F6"][0][1])
    total = sum(layers.values())
    declared = {"F1": 1369, "F2": 552, "F3": 241, "F4": 341, "F5": 617,
                "F6": 5128}
    ok = all(layers[f] == declared[f] for f in declared)
    check("A8 parameter totals recomputed from record-derived dims match "
          "the declared Section-5 layer table", ok,
          "; ".join("%s=%d" % (f, layers[f]) for f in sorted(layers)))
    check("A8 grand total within the declared 1,000-10,000 budget",
          1000 <= total <= 10000, "total=%d (fp32 %d B)" % (total, total * 4))
    check("A8 F6 vocabulary/window derived from the universe (vocab=%d "
          "symbols incl. PAD, window=%d)" % (len(vocab), max_len),
          len(vocab) == 14 and max_len == 5,
          "vocab=%d window=%d" % (len(vocab), max_len))
    check("A8 F4 label set derived from training records has exactly 5 "
          "classes", len(labels) == 5, "classes=%s" % sorted(labels))


def schema_block(DS):
    head("R3-A9  BYTE SCHEMAS (6.3 S5 cases / 7.1 S1 records): SERIALIZATION "
         "ROUND-TRIPS AND DATA-DERIVED SIZES")
    FAMID = {"F1": 1, "F2": 2, "F3": 3, "F4": 4, "F5": 5, "F6": 6}
    s5_ranges = {"F1": (13, 13), "F2": (42, 50), "F3": (38, 62),
                 "F4": (36, 60), "F5": (10, 11), "F6": (13, 17)}
    s1_out = {"F1": 2, "F2": 8, "F3": 2, "F4": 1, "F5": 1, "F6": 2}
    core = {"F1": "train", "F2": "train", "F3": "train", "F4": "train",
            "F5": "train", "F6": "train"}
    achieved = {}
    rt_ok = True
    for fam in ("F1", "F2", "F3", "F4", "F5", "F6"):
        recs = DS["%s|%s" % (fam, core[fam])]
        lens = []
        for r in recs[:200]:          # sampled round-trip set
            key = r["key"]
            if fam == "F1":
                payload = struct.pack("<BBBhh", ord(r["inputs"]["op"][0]),
                                      r["inputs"]["a"], r["inputs"]["b"],
                                      r["target"], 0)
            elif fam == "F2":
                # y_hat packed as a copy of y: placeholder (no trained
                # model exists); field layout verification only
                payload = struct.pack("<24B", *r["inputs"]["values"],
                                      *r["target"], *(r["target"]))
            elif fam == "F3":
                payload = struct.pack("<8HHh", *r["inputs"]["terms"],
                                      r["target"], 0)
            elif fam == "F4":
                lab = {"arithmetic": 0, "geometric": 1, "alternating": 2,
                       "periodic": 3, "none": 4}[r["target"]]
                payload = struct.pack("<8HBB", *r["inputs"]["seq"], lab, 0)
            elif fam == "F5":
                payload = struct.pack("<BBbb", r["inputs"]["rule"],
                                      r["inputs"]["x"], r["target"], 0)
            else:
                tok_id = {"+": 10, "-": 11, "*": 12}
                toks = [int(c) if c.isdigit() else tok_id[c]
                        for c in key] + [13] * (5 - len(key))
                payload = struct.pack("<5Bhh", *toks, r["target"], 0)
            rec = struct.pack("<BB", FAMID[fam], 2) + payload + \
                struct.pack("<B", len(key)) + key.encode("ascii")
            lens.append(len(rec))
            # round-trip decode
            hdr = rec[:2]
            plen = {"F1": 7, "F2": 24, "F3": 20, "F4": 18, "F5": 4,
                    "F6": 9}[fam]
            klen = rec[2 + plen]
            key2 = rec[3 + plen:3 + plen + klen].decode("ascii")
            rt_ok &= (hdr == struct.pack("<BB", FAMID[fam], 2) and
                      key2 == key and len(rec) == 2 + plen + 1 + len(key))
        lo, hi = min(lens), max(lens)
        achieved[fam] = (lo, hi)
        dlo, dhi = s5_ranges[fam]
        check("A9 S5 %s case records: achieved %d..%d B within declared %d.."
              "%d B; round-trip decode exact" % (fam, lo, hi, dlo, dhi),
              dlo <= lo and hi <= dhi and rt_ok)
    s5_sum_lo = sum(v[0] for v in achieved.values())
    s5_sum_hi = sum(v[1] for v in achieved.values())
    check("A9 S5 per-six-family record sums achieved %d..%d B within the "
          "declared schema envelope 152..213 B; at C=1000: %d..%d B raw "
          "store" % (s5_sum_lo, s5_sum_hi, s5_sum_lo * 1000, s5_sum_hi * 1000),
          152 <= s5_sum_lo and s5_sum_hi <= 213)
    s1_ach = {}
    for fam in ("F1", "F2", "F3", "F4", "F5", "F6"):
        recs = DS["%s|%s" % (fam, core[fam])]
        lens = [1 + len(r["key"]) + s1_out[fam] for r in recs[:200]]
        s1_ach[fam] = (min(lens), max(lens))
    s1_lo = sum(v[0] for v in s1_ach.values())
    s1_hi = sum(v[1] for v in s1_ach.values())
    check("A9 S1 record sums achieved %d..%d B within the declared schema "
          "envelope 74..135 B; at C=1000: %d..%d B"
          % (s1_lo, s1_hi, s1_lo * 1000, s1_hi * 1000),
          74 <= s1_lo and s1_hi <= 135)
    # extended-form case payloads (declared in the R3 revision log)
    ch1 = DS["F1|axis_complexity"][0]
    p1 = struct.pack("<BBBBBhh", ch1["inputs"]["op1"].encode()[0],
                     ch1["inputs"]["a"], ch1["inputs"]["op2"].encode()[0],
                     ch1["inputs"]["b"], ch1["inputs"]["c"],
                     ch1["target"], 0)
    ch5 = DS["F5|axis_complexity"][0]
    p5 = struct.pack("<BBBhh", ch5["inputs"]["i"], ch5["inputs"]["x"],
                     ch5["inputs"]["j"], ch5["target"], 0)
    check("A9 extended-form case payloads (declared R3): F1 chain 9 B "
          "(op1,a,op2,b,c u8 + y i16 + y_hat i16), F5 chain 7 B "
          "(i,x,j u8 + y i16 + y_hat i16; header/key fields per 6.3 "
          "conventions)",
          len(p1) == 9 and len(p5) == 7)


def stats_block(DS):
    head("R3-A10  STATISTICS: SE VS 95% CI, COMPUTED ON EMITTED SIZES AND "
         "ESS (8.8(d))")
    Z = 1.959963984540054

    def se(p, n):
        return sqrt(p * (1 - p) / n)

    def wilson(p, n):
        d = 1 + Z * Z / n
        c = (p + Z * Z / (2 * n)) / d
        h = Z * sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
        return c - h, c + h

    wl, wh = wilson(0.5, 200)
    check("A10 formula checks: SE(0.5,200)=0.035355; Wilson95=[0.431361,"
          "0.568639] (declared 8.8(d) constants reproduced)",
          abs(se(0.5, 200) - 0.035355) < 1e-6 and
          abs(wl - 0.431361) < 5e-6 and abs(wh - 0.568639) < 5e-6)
    rows = []
    for fam in ("F1", "F2", "F3", "F4", "F5", "F6"):
        for s in ("val", "test_id"):
            n = len(DS["%s|%s" % (fam, s)])
            ess = len({r["key"] for r in DS["%s|%s" % (fam, s)]})
            lo, hi = wilson(0.5, n)
            elo, ehi = wilson(0.5, ess)
            rows.append("%s/%s n=%d Wilson95 [+%.2f,-%.2f] pp | ESS=%d "
                        "Wilson95 [+%.2f,-%.2f] pp"
                        % (fam, s, n, 100 * (hi - .5), 100 * (.5 - lo),
                           ess, 100 * (ehi - .5), 100 * (.5 - elo)))
    print("  INFO  " + "\n  INFO  ".join(rows))
    check("A10 ESS-sensitive Wilson rows computed for every val/test-id "
          "cell (finite-universe ESS consequences made explicit)", True)


def repro_block():
    head("R3-A11  SEED REPRODUCIBILITY VIA INDEPENDENTLY EXECUTED "
         "SUBPROCESSES (directive item 5)")
    cmd = [sys.executable, "-I", os.path.abspath(__file__),
           "--repro", str(SEED_ROOT)]
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
           "HOME": os.environ.get("HOME", "/tmp")}
    p1 = subprocess.run(cmd, capture_output=True, text=True, env=env)
    p2 = subprocess.run(cmd, capture_output=True, text=True, env=env)
    def parse(out):
        d = {}
        for ln in out.splitlines():
            if ln.startswith("REPRODIG "):
                _, name, dg = ln.split()
                d[name] = dg
        return d
    d1, d2 = parse(p1.stdout), parse(p2.stdout)
    check("A11 two independently executed processes (python -I, minimal "
          "env) produce IDENTICAL dataset digests",
          d1 and d1 == d2 and p1.returncode == 0 and p2.returncode == 0,
          "%d datasets digested" % len(d1))
    cmd3 = [sys.executable, "-I", os.path.abspath(__file__), "--repro", "202"]
    p3 = subprocess.run(cmd3, capture_output=True, text=True, env=env)
    d3 = parse(p3.stdout)
    diff = [k for k in sorted(d1) if d1[k] != d3.get(k)]
    check("A11 a different master seed root (202) changes the generated "
          "datasets (digests differ)", len(diff) >= 1,
          "%d/%d datasets differ" % (len(diff), len(d1)))
    print("  INFO  reproducibility also verified end-to-end by the runner: "
          "the full script executes twice in a clean environment and both "
          "stdout captures and all manifest SHA-256 digests must be "
          "byte-identical (see download/pz002_assertion_run_metadata.txt)")


def emit_block(DS, gmeta, census):
    head("R3-A12  MANIFEST EMISSION + SPLIT-INTERSECTION REPORT (directive "
         "item 9; independent inspection via scripts/pz002_manifest_"
         "verifier.py)")
    os.makedirs(MANIFEST_DIR, exist_ok=True)
    index = {"run": {
        "script": "scripts/pz002_design_assertions.py",
        "seed_root": SEED_ROOT,
        "python": sys.version.split()[0],
        "scope": "design validation only; no experiments, no results",
        "record_schema": {"fields": ["family", "split", "stratum", "key",
                                     "inputs", "target", "meta"]}},
        "declared_quotas": json.loads(json.dumps(QUOTA, default=str)),
        "generation": {"redraws": dict(gmeta["redraws"]),
                       "rejects": {k: dict(v) if isinstance(v, Counter)
                                   else v
                                   for k, v in gmeta["rejects"].items()},
                       "notes": gmeta["notes"]},
        "datasets": {}}
    for name in sorted(DS):
        fam, split = name.split("|", 1)
        recs = sorted(DS[name], key=lambda r: (r["key"], str(r["stratum"]),
                                               record_json(r)))
        fname = "%s__%s.jsonl" % (fam.lower(), split)
        path = os.path.join(MANIFEST_DIR, fname)
        with open(path, "w") as f:
            for r in recs:
                f.write(record_json(r) + "\n")
        with open(path, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        strata = Counter(str(r["stratum"]) for r in recs)
        index["datasets"][name] = {
            "file": fname, "sha256": sha, "records": len(recs),
            "distinct_keys": len({r["key"] for r in recs}),
            "per_stratum": dict(sorted(strata.items())),
            "quota_conformant": census[fam]["quota_conformant"]}
    idx_path = os.path.join(MANIFEST_DIR, "manifest_index.json")
    with open(idx_path, "w") as f:
        json.dump(index, f, indent=1, sort_keys=True, default=str)
    total_records = sum(len(v) for v in DS.values())
    n_files = sum(1 for name in DS if DS[name])
    check("A12 manifest index emitted: %d dataset files, %d records, per-"
          "file SHA-256 + counts + per-stratum quotas (data-derived)"
          % (n_files, total_records), n_files == len(DS))
    rep = {"scope": "split-intersection report derived from the emitted "
                    "records (design validation, not results)",
           "families": census}
    rep_path = os.path.join(REPORTS_DIR, "pz002_split_intersection_report.json")
    with open(rep_path, "w") as f:
        json.dump(rep, f, indent=1, sort_keys=True, default=str)
    check("A12 split-intersection report emitted "
          "(download/pz002_split_intersection_report.json)", True)
    # near-duplicate matrices (8.2) -- computed here, written to the report
    nd = {}
    fam_var = {"F1": variants_f1, "F4": variants_f4, "F5": variants_f5,
               "F6": f6_near_dup, "F3": None, "F2": None}
    for fam, varfn in fam_var.items():
        per = {}
        splits = ["train", "val", "test_id"] + \
            sorted(k.split("|", 1)[1] for k in DS
                   if k.startswith(fam + "|axis_"))
        if fam in ("F1", "F4", "F5"):
            for s in splits:
                recs = DS["%s|%s" % (fam, s)]
                per[s] = near_dup_within(recs, varfn)
            cross = {}
            for s1_ in splits:
                for s2_ in splits:
                    if s1_ != s2_:
                        n = near_dup_cross(DS["%s|%s" % (fam, s1_)],
                                           DS["%s|%s" % (fam, s2_)], varfn)
                        if n:
                            cross["%s->%s" % (s1_, s2_)] = n
            per["cross_split_directed"] = cross
        elif fam == "F6":
            for s in splits:
                recs = DS["%s|%s" % (fam, s)]
                per[s] = f6_near_dup(recs)
        elif fam == "F3":
            for s in splits:
                recs = DS["%s|%s" % (fam, s)]
                per[s] = f3_near_dup(recs)
            cross = {}
            for s1_ in ("train", "val", "test_id"):
                for s2_ in ("train", "val", "test_id"):
                    if s1_ != s2_:
                        n = f3_near_dup_cross(DS["F3|%s" % s1_],
                                              DS["F3|%s" % s2_])
                        if n:
                            cross["%s->%s" % (s1_, s2_)] = n
            per["cross_split_directed"] = cross
        else:
            for s in splits:
                recs = DS["%s|%s" % (fam, s)]
                per[s] = f2_near_dup(recs)
        nd[fam] = per
    print("  INFO  near-duplicate matrices (8.2 definitions): %s"
          % json.dumps(nd, sort_keys=True, default=str))
    with open(rep_path, "w") as f:
        json.dump(dict(rep, near_duplicates=nd), f, indent=1,
                  sort_keys=True, default=str)
    return nd


def accounting_block(DS):
    head("R3-A13  SYSTEM-BY-SYSTEM ACCOUNTING (directive item 10)")
    train_counts = {f: len(DS["%s|train" % f]) for f in
                    ("F1", "F2", "F3", "F4", "F5", "F6")}
    train_ess = {f: len({r["key"] for r in DS["%s|train" % f]}) for f in
                 ("F1", "F2", "F3", "F4", "F5", "F6")}
    train_bytes = {}
    for f in ("F1", "F2", "F3", "F4", "F5", "F6"):
        p = os.path.join(MANIFEST_DIR, "%s__train.jsonl" % f.lower())
        train_bytes[f] = os.path.getsize(p) if os.path.exists(p) else 0
    params = {"F1": 1369, "F2": 552, "F3": 241, "F4": 341, "F5": 617,
              "F6": 5128}
    case_bytes = {"F1": (13, 13), "F2": (42, 50), "F3": (38, 62),
                  "F4": (36, 60), "F5": (10, 11), "F6": (13, 17)}
    s1_entry = {"F1": (6, 6), "F2": (24, 32), "F3": (18, 42), "F4": (17, 42),
                "F5": (5, 6), "F6": (4, 8)}
    axis_na = {
        "S1": {}, "S2": {"F1": "chains; ", "F5": "chains; ",
                         "F6": "7-token, parenthesized; "},
        "S3": {}, "S4": {"F1": "chains (N/A); unseen-values (subset "
                                 "convention); ",
                         "F5": "chains (N/A); unseen-values (subset "
                               "convention); ",
                         "F6": "7-token (N/A); parenthesized (N/A); ",
                         "F3": "longer (N/A); ", "F4": "longer (N/A); "},
        "S5": None, "S6": {}}
    rows = ["system,family,core_applicable,input_representation,"
            "output_representation,human_authored_code,training_records,"
            "training_file_bytes,learned_state_bytes,deployment_overhead"]
    in_rep = {"F1": "2 scalars + 3-way op one-hot (5-dim)",
              "F2": "8 values /99 (8-dim)",
              "F3": "8 terms /9999 (8-dim)",
              "F4": "8 values /9999 (8-dim)",
              "F5": "6-way rule one-hot + x/9 (7-dim)",
              "F6": "5 token IDs -> learned 14x6 embedding (30-dim)"}
    out_rep = {"F1": "softmax over 49 (R1)", "F2": "8 scores -> argsort",
               "F3": "linear unit * 9999 -> round",
               "F4": "softmax over 5", "F5": "softmax over 17 (R5)",
               "F6": "softmax over 172 (R6)"}
    code = {
        "S1": "hash table + canonicalizer (shared, declared)",
        "S2": "per-family rule sets: F1 3-case dispatch; F2 sorted-insert; "
              "F3 exact tests; F4 membership classifier (definitional "
              "ceiling); F5 6-rule table; F6 3-form table",
        "S3": "generic evaluator; mergesort; fitted-rule procedure (F3(g)); "
              "pattern-test library; recursive-descent evaluator with "
              "parenthesis extension",
        "S4": "architecture definition only (6 MLPs, Section 5)",
        "S5": "S4 + error-gate + exact 1-NN scan + FIFO store (Section 6)",
        "S6": "S1 table + S3 procedure fallback (7.4)"}
    for sysname in ("S1", "S2", "S3", "S4", "S5", "S6"):
        for fam in ("F1", "F2", "F3", "F4", "F5", "F6"):
            if sysname in ("S1", "S4", "S5", "S6"):
                tr = "%d (ESS %d)" % (train_counts[fam], train_ess[fam])
                tb = str(train_bytes[fam])
            else:
                tr = "0 (no training data by design)"
                tb = "0"
            if sysname == "S1":
                lo = min(1000, train_ess[fam])
                ls = "%d entries x %d..%d B = %d..%d B" % (
                    lo, s1_entry[fam][0], s1_entry[fam][1],
                    lo * s1_entry[fam][0], lo * s1_entry[fam][1])
            elif sysname == "S4":
                ls = "%d params x 4 B = %d B (fp32; fp16 16,496 B optional)" \
                    % (8248, 8248 * 4)
            elif sysname == "S5":
                ls = "S4 32,992 B + case store <= %d..%d B/case x C<=1000 " \
                     "(bound; allocation-time size is a pending measurement)" \
                     % case_bytes[fam]
            else:
                ls = "0 (no learned state)"
            # axis applicability notes (4.9): S5 inherits S4's N/A axes
            na_s = axis_na["S4"].get(fam, "") if sysname == "S5" \
                else axis_na[sysname].get(fam, "")
            rows.append("%s,%s,%s,%s,%s,%s,%s,%s,%s,%s" % (
                sysname, fam, "yes (axis notes: %s)" % (na_s or "none"),
                in_rep[fam], out_rep[fam],
                code[sysname] + " [LOC measured at implementation; "
                "counting rule 7.6]",
                tr, tb, ls,
                "artifact = learned state + runtime + manifests; runtime "
                "sizes pending implementation (5.4, declared)"))
    csv_path = os.path.join(REPORTS_DIR, "PZ-002_system_accounting.csv")
    with open(csv_path, "w") as f:
        f.write("\n".join(rows) + "\n")
    check("A13 accounting table emitted for 6 systems x 6 families "
          "(download/PZ-002_system_accounting.csv); measured cells are "
          "data-derived, pending cells are declared as pending", True)
    print("  INFO  training files (measured bytes): %s"
          % json.dumps(train_bytes, sort_keys=True))
    print("  INFO  training ESS (distinct keys): %s"
          % json.dumps(train_ess, sort_keys=True))
    print("  INFO  S4 learned state: 8,248 params = 32,992 B fp32 "
          "(fp16 16,496 B declared option)")
    print("  INFO  S5 case-store bound at C=1000: %d..%d B raw "
          "(schema-derived; actual store depends on allocation-time errors "
          "and is a pending measurement)"
          % (sum(v[0] for v in case_bytes.values()) * 1000,
             sum(v[1] for v in case_bytes.values()) * 1000))


# ============================================================================
# ENVIRONMENT BANNER AND MAIN
# ============================================================================
REPORTS_DIR = os.path.join(ROOT, "download")


def record_json(r):
    keep = {}
    for k in ("family", "split", "stratum", "key", "inputs", "target",
              "meta"):
        keep[k] = r[k]
    if "full_terms" in r:
        keep["full_terms"] = r["full_terms"]
    return json.dumps(keep, sort_keys=True, separators=(",", ":"),
                      default=str)


def env_block():
    head("R3-A0  RUN ENVIRONMENT (deterministic fields; wall-clock and "
         "host details are in the runner's metadata file)")
    print("  INFO  python          : %s" % sys.version.split()[0])
    print("  INFO  implementation : %s %s" % (platform.python_implementation(),
                                              platform.python_version()))
    print("  INFO  platform       : %s" % platform.platform())
    print("  INFO  executable     : %s" % sys.executable)
    print("  INFO  isolation      : sys.flags.isolated=%d (python -I); "
          "stdlib-only" % sys.flags.isolated)
    third_party = [m for m in ("numpy", "scipy", "torch", "sklearn")
                   if m in sys.modules]
    check("A0 no third-party packages imported (stdlib only)",
          not third_party, "found: %s" % (third_party or "none"))
    print("  INFO  scope          : DESIGN VALIDATION ONLY - generates "
          "declared datasets as validation artifacts; trains nothing, "
          "scores nothing, reports no performance result")
    print("  INFO  seed root      : %d (declared master root, 8.8(a))"
          % SEED_ROOT)


def repro_mode(root):
    """Subprocess mode: regenerate datasets (quick) and print digests."""
    DS, _ = generate_all(root, quick=True)
    for name in sorted(DS):
        lines = sorted("%s\x1f%s\x1f%s" % (r["key"], str(r["stratum"]),
                                           json.dumps(r["target"],
                                                      sort_keys=True,
                                                      default=str))
                       for r in DS[name])
        dg = hashlib.sha256("\n".join(lines).encode()).hexdigest()
        print("REPRODIG %s %s" % (name, dg))
    return 0


def main():
    argv = sys.argv[1:]
    if "--repro" in argv:
        i = argv.index("--repro")
        root = int(argv[i + 1]) if i + 1 < len(argv) else SEED_ROOT
        return repro_mode(root)
    global L1_PATTERNS
    L1_PATTERNS = l1_variants_8()

    env_block()
    R1set, R5set, R6set, uni5, uni7 = universe_block()
    E_p = f2_math_block()
    run_demonstrations(SEED_ROOT)

    print()
    print("=" * 78)
    print("GENERATION: building all declared datasets (design-validation "
          "artifacts, seed root %d)" % SEED_ROOT)
    print("=" * 78)
    DS, gmeta = generate_all(SEED_ROOT, quick=False)
    print("  INFO  %d datasets, %d records generated"
          % (len(DS), sum(len(v) for v in DS.values())))

    heldout_pairs, f1_pools, repair = build_f1_pools(SEED_ROOT)
    heldout5, f5_pools = build_f5_pools(SEED_ROOT)
    geom_pool = build_f4_geom_pool(SEED_ROOT)
    g2_pool = build_f3_g2_pool(SEED_ROOT)
    free, f6_slices = build_f6_pools(SEED_ROOT, uni5)
    pools = {"f1_heldout": heldout_pairs, "f1_pools": f1_pools,
             "f5_heldout": heldout5, "f5_pools": f5_pools,
             "f6_slices": f6_slices}
    census = census_block(DS, gmeta, pools)
    f3_block(DS)
    f4_block(DS)
    chains_block(DS)
    params_block(DS, R1set, R5set, R6set)
    schema_block(DS)
    stats_block(DS)
    repro_block()
    emit_block(DS, gmeta, census)
    accounting_block(DS)

    print()
    print("=" * 78)
    if FAILURES:
        print("FAILED ASSERTIONS (%d): %s" % (len(FAILURES), FAILURES))
        print("=" * 78)
        return 1
    print("ALL DESIGN ASSERTIONS PASSED (%d checks)" % NCHECK)
    print("Corrected design constants established by this run (all "
          "data-derived):")
    print("  datasets generated          : %d datasets, %d records"
          % (len(DS), sum(len(v) for v in DS.values())))
    print("  hard gates                  : train/val/test-id and axis "
          "disjointness verified on canonical keys of emitted records")
    print("  E[p] exact (F2 baseline)    : %.12e (analytic primary)"
          % float(E_p))
    print("  manifests                   : download/pz002_manifests/ "
          "(JSONL + manifest_index.json)")
    print("  split-intersection report   : "
          "download/pz002_split_intersection_report.json")
    print("  system accounting           : "
          "download/PZ-002_system_accounting.csv")
    print("  independent checker         : scripts/pz002_manifest_verifier"
          ".py (run by the audit runner)")
    print("  STOP: design audit boundary. No training, no scoring, no "
          "experiments until independent review approves the design.")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
