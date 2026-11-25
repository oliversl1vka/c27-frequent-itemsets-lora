# Options note for Oliver — attribute-row keying after brand units (D011-41 ruling 3). Executor draft; no option applied.
Measured in the NON-AUTHORITATIVE D011-41 dry run (local HEAD 6c7fc27; counts only). Every source is > 5 % at case level:
DSLD 58.1 % (attribute 97.6 %, transaction 12.8 %), FDC 52.4 % (attribute 93.6 %, transaction 4.0 %), open 15.0 % (80 cases).
Almost all of it is the ≥3-item row-content key (rk 87,180 of 94,526 drop reasons) on the attribute surface.
Of the distinct ≥3-item attribute rows, 19.8 % (DSLD, 877/4,427) and 7.7 % (FDC, 1,280/16,666) also occur in HOLD;
transaction rows: 0 % in HOLD for both. Each such row is a generic col=value triple shared by many products,
so one shared row removes every TRAIN case that contains it.

(a) Keep the strict rk on attribute rows (current; safe direction).
    TRAIN keeps DSLD attribute 630, FDC attribute 4,358, transactions 20,230 / 55,110, open 68.
    Leakage risk: lowest. Cost: attribute TRAIN is ~5 % of attribute candidates, so the attribute surface is under-trained.
(b) Exempt the attribute surface from rk; key DSLD/FDC attribute rows on product identity as plan §3.3 says.
    The G2 product filter (0.88 % DSLD / 0.02 % FDC) and the sh/ch/near-dup filters still apply.
    Would restore up to ~89k attribute candidates, less the sh/ch/near-dup drops (not split by surface in this run;
    needs one more dry run). Leakage risk: TRAIN would contain generic attribute triples that also appear in
    HOLD answers (19.8 % DSLD / 7.7 % FDC of distinct rows). These are not the same products, but the model could see
    HOLD-identical row strings. That inflates HOLD-side G2/H1 measurements, not TEST (TEST is vault-held and disjoint).
(c) A common-row exemption list: exempt from rk only the rows that occur in ≥ k distinct families on both TRAIN and HOLD sides
    (k pre-registered, e.g. k = 20), and keep rk for rarer rows. Middle ground: it keeps the rare, identifying rows out.
    Leakage risk: between (a) and (b). It needs the frequency table (counts only) and a new pre-registration and consult
    before use.
Executor recommendation: none binding. If the attribute surface matters for H1, (c) is the conservative way to recover it.
Otherwise keep (a) and disclose (LIMITATIONS L3).
