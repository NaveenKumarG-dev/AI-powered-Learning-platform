"""Exact independent score calculation matching original Technical & Product-Quality rubrics."""

# 1. Technical Readiness (exact original weights from docs/audits/technical_audit.md Section 12)
tech_domains = [
    ('Security & Access Control', 0.25, 62),
    ('Code Quality & Functional Correctness', 0.20, 56),
    ('Architecture & Maintainability', 0.15, 61),
    ('Performance & Reliability', 0.10, 58),
    ('Testing & QA', 0.10, 68),
    ('Deployment & Ops Readiness', 0.10, 38),
    ('AI/ML Engineering & Safety', 0.10, 71),
]
tech_exact = sum(w * s for _, w, s in tech_domains)
print(f'INDEPENDENT TECHNICAL READINESS: {tech_exact:.2f} -> {round(tech_exact)} / 100 (Reported: 84/100, Delta: {tech_exact - 84:.2f})')
for name, w, s in tech_domains:
    print(f'  {name:40s} w={w:.2f} s={s:3d} weighted={w*s:5.2f}')

# 2. Product Quality — exact 10-dim rubric (FC, AI, ED, RL, UX, PF, SC, MT, CT, CD)
# None = N/A (omitted from denominator, exactly matching baseline audit Section 3)
def mscore(dims):
    vals = [v for v in dims if v is not None]
    return round((sum(vals) / len(vals)) * 10.0, 2)

modules = {
    #  #   Name                                        FC    AI    ED    RL    UX    PF    SC    MT    CT    CD
    1:  ('Auth, Sessions & Settings',                 [8,   None, None, 8,    7,    8,    8,    8,    8,    5]),
    2:  ('Course Catalog & Discovery',                [8,   None, 7,    7,    7,    7,    8,    7,    8,    5]),
    3:  ('Adaptive Course Planning',                  [6,   7,    6,    4,    6,    5,    8,    6,    6,    6]),
    4:  ('Initial Diagnostic Pre-Assessment',         [8,   7,    6,    7,    7,    7,    8,    7,    8,    6]),
    5:  ('Personalized Syllabus & Roadmap',           [6,   7,    6,    5,    7,    6,    6,    6,    6,    6]),
    6:  ('AI Lesson Notes & QA Reviewer',             [7,   7,    7,    5,    8,    6,    5,    6,    6,    6]),
    7:  ('Grounded RAG AI Tutor',                     [8,   8,    7,    8,    8,    6,    7,    8,    7,    8]),
    8:  ('Topic Quizzes & Server Grading',            [6,   6,    6,    5,    7,    7,    5,    6,    7,    5]),
    9:  ('Targeted Remediation Notes',                [6,   7,    7,    5,    7,    6,    5,    6,    6,    6]),
    10: ('Coding Laboratory & Sample Code',           [6,   6,    7,    6,    8,    6,    7,    7,    7,    7]),
    11: ('Educational Video Generation',              [6,   6,    6,    5,    7,    5,    8,    6,    5,    7]),
    12: ('Podcast & Audio Learning',                  [6,   7,    6,    5,    8,    5,    8,    6,    6,    7]),
    13: ('Interactive Mind Maps',                     [7,   7,    7,    7,    7,    7,    7,    6,    7,    7]),
    14: ('Interactive Study Guide (ex-DynamicScript)',[7,   7,    7,    7,    7,    6,    7,    6,    6,    6]),
    15: ('Progress, Streaks & Achievements',          [6,   None, 6,    5,    7,    7,    6,    6,    8,    5]),
    16: ('Admin Analytics Dashboard',                 [8,   None, 7,    7,    7,    7,    9,    6,    8,    7]),
    17: ('Legacy Prototype Routes (Redirected)',      [None,None, None, None, None, None, None, None, None, None]),
    18: ('UI/UX, Mobile & Accessibility',             [7,   None, None, 7,    7,    7,    7,    6,    None, 6]),
}

print('\n=== MODULE SCORES ===')
ms = {}
for k, (name, dims) in modules.items():
    if all(v is None for v in dims):
        print(f'  #{k:2d} {name:46s}: REMOVED/REDIRECTED')
    else:
        sc = mscore(dims)
        ms[k] = sc
        print(f'  #{k:2d} {name:46s}: {sc:5.2f}  dims={dims}')

def avg(keys):
    return sum(ms[k] for k in keys) / len(keys)

cats_excl_17 = [
    ('Core Learning Loop (#4,#5,#6,#8,#9)', 0.35, [4, 5, 6, 8, 9]),
    ('Grounded RAG Tutor (#7)',             0.15, [7]),
    ('Multimedia — Video & Podcast (#11,#12)', 0.15, [11, 12]),
    ('Coding Laboratory (#10)',             0.10, [10]),
    ('Platform UX, Mobile, Catalog & Progress (#1,#2,#3,#15,#18)', 0.15, [1, 2, 3, 15, 18]),
    ('Secondary Tools (#13,#14,#16; #17 removed)', 0.10, [13, 14, 16]),
]
prod_excl_17 = sum(w * avg(ks) for _, w, ks in cats_excl_17)
print(f'\nINDEPENDENT PRODUCT QUALITY (excl. #17, matching Phases A-D): {prod_excl_17:.2f} -> {round(prod_excl_17)} / 100 (Reported: 76.51, Delta: {prod_excl_17 - 76.51:.2f})')
for nm, w, ks in cats_excl_17:
    a = avg(ks)
    print(f'  {nm:62s} w={w:.2f} avg={a:5.2f} weighted={w*a:5.2f}')

# Also compute comparable score keeping #17 = 100? No — baseline #17 was 23.8 (drag for fake pages); removing it is 0.10*avg([13,14,16]) vs keeping #17=0 in denominator (worst-case comparison)
sec_with_17_zero = (ms[13] + ms[14] + ms[16] + 0.0) / 4.0
prod_with_17_zero = sum(w * (sec_with_17_zero if 13 in ks else avg(ks)) for _, w, ks in cats_excl_17)
print(f'  (Sensitivity: if #17 scored 0 in 4-item Secondary avg -> {prod_with_17_zero:.2f})')
# Or if #17 stayed at baseline 23.8 in Secondary avg:
sec_with_17_base = (ms[13] + ms[14] + ms[16] + 23.8) / 4.0
prod_with_17_base = sum(w * (sec_with_17_base if 13 in ks else avg(ks)) for _, w, ks in cats_excl_17)
print(f'  (Sensitivity: if #17 kept at baseline 23.8 -> {prod_with_17_base:.2f})')
# Also check excluding both #17 and #14? No, #14 was consolidated into InteractiveGuidePanel, still an active feature!
