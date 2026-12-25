# Executable Specification: Fused-Ring Molecular Transport Kernel

This executable specification binds [src/marcus_kernel.py](../src/marcus_kernel.py) to the Marcus-Einstein hopping derivation in [docs/theory.md](./theory.md) and the gradual-channel OFET saturation scaling.

## Bound Module & Interfaces

- `is_nonadiabatic_regime(j_ev, lam_ev)`: returns `True` strictly when $\lvert J \rvert / \lambda < 0.25$ (`NONADIABATIC_RATIO_MAX`).
- `marcus_transfer_rate(j_ev, lam_ev, temp_k, delta_g_ev=0.0)`: computes $k_{\mathrm{ET}}$ in $\mathrm{s^{-1}}$ using `HBAR_EV_S` and `KB_EV_K`.
- `marcus_einstein_mobility(j_ev, lam_ev, a_nm, temp_k, dim=1)`: maps $k_{\mathrm{ET}}$ to zero-field hopping mobility $\mu$ in $\mathrm{cm^{2}\,V^{-1}\,s^{-1}}$ via $1\,\mathrm{nm} = 10^{-7}\,\mathrm{cm}$.
- `ofet_saturation_current(w_um, l_um, c_i_f_m2, mu_cm2_vs, v_g_v, v_th_v)`: computes gradual-channel saturation drain current magnitude $\lvert I_{D,\mathrm{sat}} \rvert$ in $\mathrm{A}$.

## Physical Constants & Signs

- `E_CHARGE_C = 1.602176634e-19` ($\mathrm{C}$)
- `HBAR_EV_S = 6.582119569e-16` ($\mathrm{eV}\cdot\mathrm{s}$)
- `KB_EV_K = 8.617333262e-5` ($\mathrm{eV\,K^{-1}}$)
- `NONADIABATIC_RATIO_MAX = 0.25` (dimensionless validity ceiling)

All rate, mobility, and saturation current outputs are strictly non-negative magnitudes.

<details>
<summary>Machine-Readable Contract (amc-spec)</summary>

```amc-spec
{
  "schema": "amc.spec/v1",
  "tier": "spec",
  "authority": "executable",
  "modules": [
    {
      "path": "src/marcus_kernel.py",
      "callables": [
        "is_nonadiabatic_regime",
        "marcus_transfer_rate",
        "marcus_einstein_mobility",
        "ofet_saturation_current"
      ]
    }
  ],
  "symbols": [
    {
      "name": "e",
      "value": "1.602176634e-19",
      "unit": "C",
      "code": "E_CHARGE_C"
    },
    {
      "name": "hbar",
      "value": "6.582119569e-16",
      "unit": "eV*s",
      "code": "HBAR_EV_S"
    },
    {
      "name": "k_B",
      "value": "8.617333262e-5",
      "unit": "eV/K",
      "code": "KB_EV_K"
    },
    {
      "name": "nonadiabatic_max",
      "value": "0.25",
      "unit": "1",
      "code": "NONADIABATIC_RATIO_MAX"
    }
  ],
  "signs": [
    {
      "name": "positive_transport_magnitudes",
      "convention": "k_ET, mu, and |I_D,sat| are returned as non-negative scalar magnitudes."
    }
  ],
  "acceptance": [
    {
      "id": "otdv-sidecar-pass",
      "criterion": "scripts/falsify_marcus.py exits 0 with all 5 checks marked falsify-pass, including negative control rejection."
    }
  ]
}
```

</details>
