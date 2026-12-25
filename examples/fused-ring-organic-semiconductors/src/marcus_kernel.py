"""Pure-stdlib physical transport kernel for fused-ring molecular organic semiconductors.

Bound via `amc-spec` to `docs/spec.md` and falsified by `scripts/falsify_marcus.py`.
Zero third-party dependencies (Python >=3.10 stdlib only).
"""

from __future__ import annotations

import math

# Physical constants (SI / eV-exact CODATA 2018 values)
E_CHARGE_C = 1.602176634e-19      # Elementary charge (C)
HBAR_EV_S = 6.582119569e-16       # Reduced Planck constant (eV * s)
KB_EV_K = 8.617333262e-5          # Boltzmann constant (eV / K)
NONADIABATIC_RATIO_MAX = 0.25     # Guard ceiling for |J| / lambda hopping validity


def is_nonadiabatic_regime(j_ev: float, lam_ev: float) -> bool:
    """Return True when |J| / lambda stays inside the non-adiabatic hopping regime."""
    if lam_ev <= 0.0:
        raise ValueError("Reorganization energy lam_ev must be positive.")
    return abs(j_ev) / lam_ev < NONADIABATIC_RATIO_MAX


def marcus_transfer_rate(
    j_ev: float,
    lam_ev: float,
    temp_k: float,
    delta_g_ev: float = 0.0,
) -> float:
    """Compute non-adiabatic Marcus charge-transfer rate k_ET in s^-1."""
    if lam_ev <= 0.0:
        raise ValueError("Reorganization energy lam_ev must be positive.")
    if temp_k <= 0.0:
        raise ValueError("Temperature temp_k must be positive.")
    kbt = KB_EV_K * temp_k
    prefactor = (2.0 * math.pi / HBAR_EV_S) * (j_ev * j_ev) / math.sqrt(4.0 * math.pi * lam_ev * kbt)
    exponent = -((lam_ev + delta_g_ev) ** 2) / (4.0 * lam_ev * kbt)
    return prefactor * math.exp(exponent)


def marcus_einstein_mobility(
    j_ev: float,
    lam_ev: float,
    a_nm: float,
    temp_k: float,
    dim: int = 1,
) -> float:
    """Compute zero-field Einstein hopping mobility mu in cm^2 V^-1 s^-1 (self-exchange, dG=0)."""
    if a_nm <= 0.0:
        raise ValueError("Intermolecular hopping distance a_nm must be positive.")
    if dim not in (1, 2, 3):
        raise ValueError("Transport dimensionality dim must be 1, 2, or 3.")
    k_et = marcus_transfer_rate(j_ev=j_ev, lam_ev=lam_ev, temp_k=temp_k, delta_g_ev=0.0)
    a_cm = a_nm * 1.0e-7  # 1 nm = 1e-7 cm
    kbt_ev = KB_EV_K * temp_k
    # D = a^2 * k_ET / (2 * dim); mu = (e * D) / (k_B T) = D / (k_B T / e) = a_cm^2 * k_ET / (2 * dim * kbt_ev)
    return (a_cm * a_cm * k_et) / (2.0 * float(dim) * kbt_ev)


def ofet_saturation_current(
    w_um: float,
    l_um: float,
    c_i_f_m2: float,
    mu_cm2_vs: float,
    v_g_v: float,
    v_th_v: float,
) -> float:
    """Compute gradual-channel OFET saturation drain current magnitude |I_D,sat| in A."""
    if w_um <= 0.0 or l_um <= 0.0 or c_i_f_m2 <= 0.0 or mu_cm2_vs < 0.0:
        raise ValueError("Device geometry, capacitance, and mobility must be non-negative (L, W, Ci > 0).")
    overdrive = abs(v_g_v - v_th_v)
    mu_m2_vs = mu_cm2_vs * 1.0e-4  # 1 cm^2/(V*s) = 1e-4 m^2/(V*s)
    return 0.5 * (w_um / l_um) * mu_m2_vs * c_i_f_m2 * (overdrive * overdrive)
