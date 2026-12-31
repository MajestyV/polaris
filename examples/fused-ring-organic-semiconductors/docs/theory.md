# Non-Adiabatic Marcus-Einstein Transport Theory for Fused-Ring Molecular Semiconductors

## Conventions

1. **Units and domain**: Energies ($J$, $\lambda$, $\Delta G$, $k_{\mathrm{B}} T$) use $\mathrm{eV}$, reduced Planck constant uses $\hbar = 6.582119569 \times 10^{-16}\,\mathrm{eV}\cdot\mathrm{s}$, intermolecular center-to-center distance $a$ uses $\mathrm{cm}$ (converted from $\mathrm{nm}$ via $1\,\mathrm{nm} = 10^{-7}\,\mathrm{cm}$), and mobility $\mu$ uses $\mathrm{cm^{2}\,V^{-1}\,s^{-1}}$ in $d \in \{1, 2, 3\}$ spatial dimensions.
2. **Signs and conventions**: Self-exchange charge hopping between chemically identical fused-ring molecules obeys $\Delta G = 0$, with $\lambda > 0$, $T > 0$, and $k_{\mathrm{ET}} > 0$.
3. **Exact identities**: Under isotropic nearest-neighbor self-exchange hopping at zero field, the diffusivity satisfies $D = a^{2} k_{\mathrm{ET}} / (2 d)$ and the Einstein relation gives $\mu = e D / (k_{\mathrm{B}} T)$.
4. **Controlled approximations**: Non-adiabatic electron-transfer theory requires weak electronic coupling $\lvert J \rvert \ll \lambda$ and classical high-temperature vibrational modes ([Marcus, 1993](#ref-1); [Coropceanu, et al. 2007](#ref-2)). This demo adopts $\lvert J \rvert / \lambda < 0.25$ as an explicit operational numerical ceiling (`NONADIABATIC_RATIO_MAX`) rather than a universal cutoff claimed by those papers.
5. **Failure regimes**: This closed-form hopping scaling is **not** claimed in high-mobility ordered fused-ring crystals (e.g., rubrene or C8-BTBT where $\lvert J \rvert \sim \lambda$ or thermal intermolecular disorder drives transient localization and band-like $\mathrm{d}\mu / \mathrm{d}T < 0$) ([Fratini, et al. 2020](#ref-3)).

## Zero-Omission Deductive Spine

In the localized non-adiabatic limit ($\lvert J \rvert \ll \lambda$, $k_{\mathrm{B}} T \gtrsim \hbar \omega_{\mathrm{vib}}$), the self-exchange charge-transfer rate $k_{\mathrm{ET}}$ between adjacent fused-ring molecules follows Marcus theory ([Marcus, 1993](#ref-1); [Coropceanu, et al. 2007](#ref-2)).

$$
k_{\mathrm{ET}} = \frac{2\pi}{\hbar}\,\frac{\lvert J \rvert^{2}}{\sqrt{4\pi \lambda k_{\mathrm{B}} T}}\exp\!\left(-\frac{\lambda}{4 k_{\mathrm{B}} T}\right) \tag{1}
$$

Substituting the nearest-neighbor random-walk diffusivity $D = a^{2} k_{\mathrm{ET}} / (2 d)$ into the zero-field Einstein relation $\mu = e D / (k_{\mathrm{B}} T)$ yields the governing non-adiabatic hopping mobility scaling for fused-ring molecular semiconductors.

$$
{\color{#e53935}\boxed{\color{black} \mu = \frac{e a^{2}}{2 d k_{\mathrm{B}} T}\,\frac{2\pi}{\hbar}\,\frac{\lvert J \rvert^{2}}{\sqrt{4\pi \lambda k_{\mathrm{B}} T}}\exp\!\left(-\frac{\lambda}{4 k_{\mathrm{B}} T}\right)}} \tag{2}
$$

In Equation (2), minimizing intramolecular reorganization energy $\lambda$ through rigid fused-ring conjugation while maximizing intermolecular transfer integral $\lvert J \rvert$ via tight $\pi$-stacking increases predicted hopping mobility inside the demo's operational weak-coupling guard ($\lvert J \rvert / \lambda < 0.25$). Beyond weak coupling, dynamic intermolecular disorder produces transient localization rather than thermally activated hopping ([Fratini, et al. 2020](#ref-3)).

## Formulation Comparison

| Question | Non-adiabatic Marcus hopping (Eq. 2) | Transient localization theory |
| --- | --- | --- |
| Governing operator | Localized incoherent nearest-neighbor transfer rate $k_{\mathrm{ET}}$ | Coherent band propagation damped by thermal off-diagonal disorder |
| Small parameter | $\lvert J \rvert / \lambda \ll 1$ | Thermal fluctuation amplitude relative to bandwidth |
| Temperature trend | Activated ($\mathrm{d}\mu / \mathrm{d}T > 0$ at low $T$) | Band-like ($\mathrm{d}\mu / \mathrm{d}T < 0$) near room temperature |
| Primary design lever | Rigid fused core (lower $\lambda$) and larger $\lvert J \rvert$ | Isotropic 2D coupling with suppressed thermal sliding modes |
| Failure mode | Overestimates or mispredicts temperature slope in rubrene / C8-BTBT | Requires crystal phonon spectra and off-diagonal coupling variance |

This theory page derives Equation (2) as the analytically falsifiable baseline and explicitly hands off the $\lvert J \rvert / \lambda < 0.25$ guard to the executable specification in [spec.md](./spec.md).

## Claim Audit

| Ref | Cited claim in this page | Locator | Status |
| --- | --- | --- | --- |
| [1] | Non-adiabatic electron-transfer rate $k_{\mathrm{ET}}$ exponential barrier $-\lambda / (4 k_{\mathrm{B}} T)$ at $\Delta G = 0$ | `doi:10.1103/revmodphys.65.599#pp.599-610` | supported |
| [2] | Hopping transport mapping of $J$, $\lambda$, and Einstein mobility in organic molecular semiconductors | `doi:10.1021/cr050140x#section:charge-transfer-theory` | supported |
| [3] | Breakdown of localized hopping into dynamic-disorder transient localization in high-mobility crystals | `doi:10.1038/s41563-020-0647-2#section:transient-localization` | supported |

## References

<a id="ref-1"></a>[1] [Marcus, R. A. Electron transfer reactions in chemistry. Theory and experiment. *Rev. Mod. Phys.* **65**, 599–610 (1993), doi:10.1103/RevModPhys.65.599](https://doi.org/10.1103/RevModPhys.65.599)  
<a id="ref-2"></a>[2] [Coropceanu, V. et al. Charge Transport in Organic Semiconductors. *Chem. Rev.* **107**, 926–952 (2007), doi:10.1021/cr050140x](https://doi.org/10.1021/cr050140x)  
<a id="ref-3"></a>[3] [Fratini, S., Nikolka, M., Salleo, A., Schweicher, G. & Sirringhaus, H. Charge transport in high-mobility conjugated polymers and molecular semiconductors. *Nat. Mater.* **19**, 491–502 (2020), doi:10.1038/s41563-020-0647-2](https://doi.org/10.1038/s41563-020-0647-2)

<details>
<summary>Machine-Readable Contract (amc-spec)</summary>

```amc-spec
{
  "schema": "amc.spec/v1",
  "tier": "theory",
  "authority": "theory",
  "conventions": {
    "units_or_domain": "Energies J, lam, kbt in eV; hbar in eV*s; distance a in cm; dim in {1,2,3}; mobility mu in cm^2/(V*s) with e=1 in eV/V units.",
    "exact_identities": [
      "Isotropic nearest-neighbor diffusivity D = a^2 * k_ET / (2 * dim).",
      "Einstein relation mu = D / kbt (with kbt in eV and charge e = 1 e)."
    ],
    "approximations": [
      "Non-adiabatic Fermi golden rule and classical vibrational limit require weak coupling |J| << lam; demo operational guard sets |J| / lam < 0.25."
    ],
    "failure_regimes": [
      "Not claimed for band-like or transient-localization crystals where |J| / lam >= 0.25 or intermolecular thermal disorder dominates."
    ]
  },
  "symbols": [
    {
      "name": "J",
      "unit": "eV",
      "domain": "pos"
    },
    {
      "name": "lam",
      "unit": "eV",
      "domain": "pos"
    },
    {
      "name": "kbt",
      "unit": "eV",
      "domain": "pos"
    },
    {
      "name": "hbar",
      "unit": "eV*s",
      "domain": "pos"
    },
    {
      "name": "a",
      "unit": "cm",
      "domain": "pos"
    },
    {
      "name": "dim",
      "unit": "1",
      "domain": "pos"
    }
  ],
  "assumptions": [
    {
      "id": "A_nonadiabatic",
      "text": "Self-exchange charge transfer occurs in the weak-coupling non-adiabatic limit |J| / lam < 0.25 at delta_G = 0."
    },
    {
      "id": "A_einstein",
      "text": "Zero-field carrier mobility obeys the isotropic Einstein diffusion relation in dimension dim."
    }
  ],
  "derivation": {
    "sidecar": "scripts/falsify_marcus.py",
    "steps": [
      {
        "id": "S1",
        "kind": "definition",
        "tag": "1",
        "from": [],
        "uses_assumptions": [
          "A_nonadiabatic"
        ],
        "exactness": "approximate"
      },
      {
        "id": "S2",
        "kind": "identity",
        "tag": "2",
        "from": [
          "S1"
        ],
        "uses_assumptions": [
          "A_nonadiabatic",
          "A_einstein"
        ],
        "lhs": "(a**2 / (2 * dim * kbt)) * ((2 * pi / hbar) * (J**2 / sqrt(4 * pi * lam * kbt)) * exp(-lam / (4 * kbt)))",
        "rhs": "(pi * a**2 * J**2) / (dim * hbar * kbt * sqrt(4 * pi * lam * kbt)) * exp(-lam / (4 * kbt))",
        "exactness": "approximate"
      }
    ],
    "claims": [
      {
        "id": "C_marcus_einstein_mu",
        "depends_on": [
          "S2"
        ],
        "exactness": "approximate"
      }
    ]
  }
}
```

</details>
