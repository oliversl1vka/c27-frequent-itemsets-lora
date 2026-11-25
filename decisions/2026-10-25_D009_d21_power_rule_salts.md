# D009 — D-21 resolution rule (power-based) and salts escrow (2026-10-25 02:54 CET)

Rulings by Research under Oliver's standing order (parent message 02:54 CET). Written and committed **before** any power number at TEST = 568 is computed.
Already known when this was written (from D008, not outcome data): T = 568 with composition open 156 / DSLD 185 / FDC 227.
No TEST outcomes exist; none are used.

## PW — power rule (pre-registered)
- PW-1 **Formula.** The plan's own §2 Power: MDE = (z₀.₉₇₅ + z₀.₈)·σ_d/√n_eff. So power(δ, n) = Φ(δ·√n_eff/σ_d − z₀.₉₇₅).
  The plan's two-sided-0.025-equivalent critical value is kept: it is the H2 one-sided test after Holm at α = 0.05, worst case.
- PW-2 **Target.** Power ≥ 0.80 at δ* = **6.3 pp**. That is the MDE pre-registered and accepted for the floor (§2 Power, §3.6, D-29 accept 23 Oct).
  The 5 pp SESOI power is reported as a secondary figure and does not decide anything.
- PW-3 **Variance.** σ_d = √ψ with ψ = 0.4, the plan's assumption, which reproduces its 5.6 pp at n = 1,000 and 6.3 pp at n = 800.
  Sensitivity only, not deciding: σ_d = √(2·p(1−p)) with p = 0.516, P0 exact-match on 64 synthetic cases at 32k. That is the no-correlation bound for single draws, and it is conservative.
- PW-4 **Composition.** n_eff = n / deff, with Kish deff = n·Σ_s W_s²/n_s. W = the plan's target source shares 0.30 / 0.30 / 0.40 (DSLD / FDC / open) and n_s = realised quotas.
  This is the worst case for the stratum-weighted estimand. deff = 1 is also reported.
- PW-5 **Decision.**
  - If power(6.3 pp, n_eff at T = 568) ≥ 0.80, take **(a)**: floor lowered to 568 as a disclosed amendment, TEST frozen at 568.
  - Otherwise take **(d)**, wave-2, until power ≥ 0.80. The required n_req comes from PW-1 to PW-4. Under the 40 % cap, the open + DSLD quotas must reach 0.6·n_req.
- PW-6 **(d) scope.**
  - Sources: data.gov (catalog.data.gov) and data.europa.eu.
  - Same licence policy as H1a: CC0-1.0 or CC-BY-4.0. Public domain only when stated explicitly on the publisher page (D21-1).
  - Same screens: two-classifier licence audit, C26 all-refs blocklist (D007 MC rule), person-level screen, family union.
  - Amends §3.4(6): the open TEST stratum becomes OpenML + UCI + wave-2.
- PW-7 **"(d) plainly can't get there".**
  - Test: after automated pre-filters (licence field, tabular format, size, no person-level keywords), the candidate datasets number < 2× the families still needed.
  - Or: the D21-2 one-day time box ends with the target unmet.
  - Then fall back to **(c)**, the DSLD family floor ≥ 3, stating its leakage and quality cost. If (c) still misses the target, T = the largest feasible value, reported as under-powered.
- PW-8 **(b) rejected:** a 60 % FDC share would let one source dominate the confirmatory estimand.
- PW-9 Under (a), (d) runs only as headroom and never delays the freeze.

## SE — salts escrow
- SE-1 Research creates an `age` keypair on Oliver's Mac, in the background.
  - Private key: `~/.c27-escrow/age_key.txt`, mode 600, directory mode 700. Never printed, never copied off the Mac. Oliver holds the only copy and must back it up offline.
  - Public key: committed as `manifests/escrow_age_recipient.txt`.
- SE-2 `SALT_*` secrets are generated and set on c27-vault through gh without echoing. Each salt is also age-encrypted to the recipient on the Mac (`~/.c27-escrow/salts.age`, mode 600).
- SE-3 The vault `assign-split` workflow is created with the §7.1 actor guard. It is dispatched exactly once, only after the TEST freeze.

## PW outcome (computed after the rule above was committed in 82cf6ab; `src/power_d009.py` → `evidence/power_d009.json`)
- Check against the plan: the formula reproduces MDE 5.60 pp at n = 1,000 and 6.26 pp at n = 800 (plan: ≈5.6 / ≈6.3).
- Inputs: z₀.₉₇₅ = 1.960, z₀.₈ = 0.842, σ_d = √0.4 = 0.632. deff = 1.084 for quotas 156 / 185 / 227 (open / DSLD / FDC) with weights 0.40 / 0.30 / 0.30.
- **Power at T = 568, δ = 6.3 pp: 0.626** (0.661 with deff = 1). MDE = 7.74 pp. Power at the 5 pp SESOI: 0.440.
- Sensitivity with the P0 bound σ_d = 0.707: power 0.532 at 6.3 pp, n_req 1,071.
- **0.626 < 0.80 → (a) not taken; (d) wave-2 is taken.**
- Requirement under the 40 % cap, with DSLD fixed at 185 and FDC at its cap: **n = 834** (open 316 / DSLD 185 / FDC 333, deff 1.053, power 0.800).
  The open stratum then needs ≥ **617 eligible open families**, i.e. ≥ **311 more** than the 306 now. Matcher exclusions would raise this.

## PW-7 check: can (d) get there? (03:05 CET)
- data.europa.eu search API, datasets that have a CSV distribution: licence CC_BY_4_0 60,146; https://creativecommons.org/licenses/by/4.0/ 22,141; dcat-ap.de cc-zero 2,576.
  That is ≥ 84,863 licence-eligible CSV candidates against the 2 × 311 = 622 threshold, so (d) is **not** "plainly unable" and (c) is not triggered.
- data.gov: the CKAN API was retired (catalog update, 15 Apr 2026). The new v4 API (api.gsa.gov) carries a DCAT `license` field but needs an API key; DEMO_KEY is rate-limited. data.gov is used only if EU yield falls short.
- Expected yield is far below 100 %, because of series duplicates (union families), person-level data and non-itemset tables. The D21-2 time box applies.
