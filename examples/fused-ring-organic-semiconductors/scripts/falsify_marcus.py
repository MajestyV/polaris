#!/usr/bin/env python3
"""Isolated OTDV L2 numeric falsification sidecar for `docs/theory.md`.

Uses independent finite-difference scaling & Arrhenius-slope verification (not
just duplicating the kernel formula) plus a non-vacuous negative control:
  1. Centered finite-difference coupling elasticity d(ln k_ET)/d(ln |J|) == 2.
  2. Centered finite-difference Arrhenius activation slope -d(ln(sqrt(T)*k_ET))/d(1/k_BT) == lambda/4.
  3. Einstein-Marcus dimensional scaling: mu(2a)/mu(a) == 4 and mu(dim=2)/mu(dim=1) == 0.5.
  4. Non-vacuous negative control: dropping the factor of 4 in the Marcus barrier MUST fail.
  5. Operational non-adiabatic guard separation & OFET saturation current sanity.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

DEMO_ROOT = Path(__file__).resolve().parents[1]
if str(DEMO_ROOT) not in sys.path:
    sys.path.insert(0, str(DEMO_ROOT))

from src.marcus_kernel import (  # noqa: E402
    HBAR_EV_S,
    KB_EV_K,
    is_nonadiabatic_regime,
    marcus_einstein_mobility,
    marcus_transfer_rate,
    ofet_saturation_current,
)


def main() -> int:
    checks: list[dict[str, object]] = []
    j_ev = 0.030      # 30 meV transfer integral
    lam_ev = 0.140    # 140 meV intramolecular reorganization energy
    a_nm = 0.39       # 3.9 A intermolecular spacing
    temp_k = 300.0
    eps = 1.0e-5

    # 1. Independent centered finite-difference coupling elasticity: d(ln k_ET)/d(ln |J|) == 2
    kp = marcus_transfer_rate(j_ev * (1.0 + eps), lam_ev, temp_k)
    km = marcus_transfer_rate(j_ev * (1.0 - eps), lam_ev, temp_k)
    fd_j_slope = (math.log(kp) - math.log(km)) / (math.log(1.0 + eps) - math.log(1.0 - eps))
    err_j = abs(fd_j_slope - 2.0)
    checks.append(
        {
            "step_id": "S1",
            "obligation": "fd_coupling_elasticity",
            "status": "falsify-pass" if err_j < 1e-8 else "fail",
            "detail": f"d(ln k_ET)/d(ln |J|)={fd_j_slope:.10f}, err={err_j:.2e}",
        }
    )

    # 2. Independent centered finite-difference Arrhenius activation barrier: -d(ln(sqrt(T)*k_ET))/d(beta) == lam/4
    beta0 = 1.0 / (KB_EV_K * temp_k)
    db = beta0 * eps
    t_plus = 1.0 / (KB_EV_K * (beta0 + db))
    t_minus = 1.0 / (KB_EV_K * (beta0 - db))
    f_plus = math.log(math.sqrt(t_plus) * marcus_transfer_rate(j_ev, lam_ev, t_plus))
    f_minus = math.log(math.sqrt(t_minus) * marcus_transfer_rate(j_ev, lam_ev, t_minus))
    barrier_fd = -(f_plus - f_minus) / (2.0 * db)
    barrier_exact = lam_ev / 4.0
    err_b = abs(barrier_fd - barrier_exact) / barrier_exact
    checks.append(
        {
            "step_id": "S1",
            "obligation": "fd_arrhenius_activation_barrier",
            "status": "falsify-pass" if err_b < 1e-7 else "fail",
            "detail": f"E_a_fd={barrier_fd:.8f} eV vs lam/4={barrier_exact:.8f} eV, rel_err={err_b:.2e}",
        }
    )

    # 3. Independent Einstein-Marcus geometric & dimensionality scaling (a^2 and 1/dim) + monotonicity in lambda
    mu_1d = marcus_einstein_mobility(j_ev, lam_ev, a_nm, temp_k, dim=1)
    mu_2d = marcus_einstein_mobility(j_ev, lam_ev, a_nm, temp_k, dim=2)
    mu_2a = marcus_einstein_mobility(j_ev, lam_ev, 2.0 * a_nm, temp_k, dim=2)
    mu_soft = marcus_einstein_mobility(j_ev, 0.280, a_nm, temp_k, dim=2)
    err_dim = abs((mu_2d / mu_1d) - 0.5)
    err_a2 = abs((mu_2a / mu_2d) - 4.0)
    checks.append(
        {
            "step_id": "S2",
            "obligation": "einstein_scaling_and_monotonicity",
            "status": "falsify-pass" if (err_dim < 1e-12 and err_a2 < 1e-12 and mu_2d > mu_soft > 0.0) else "fail",
            "detail": f"mu_2d={mu_2d:.4f} cm^2/(V*s), dim_err={err_dim:.2e}, a2_err={err_a2:.2e}",
        }
    )

    # 4. Non-vacuous negative control: corrupted barrier (dropped factor of 4) MUST fail Arrhenius check
    kbt = KB_EV_K * temp_k
    k_true = marcus_transfer_rate(j_ev, lam_ev, temp_k)
    k_corrupt = (
        (2.0 * math.pi / HBAR_EV_S)
        * (j_ev ** 2)
        / math.sqrt(4.0 * math.pi * lam_ev * kbt)
        * math.exp(-lam_ev / kbt)
    )
    neg_err = abs(k_corrupt - k_true) / max(abs(k_true), 1e-30)
    checks.append(
        {
            "step_id": "S1",
            "obligation": "negative_control_barrier_factor",
            "status": "falsify-pass" if neg_err > 0.90 else "fail",
            "detail": f"corrupted barrier rejected with rel_err={neg_err:.4f}",
        }
    )

    # 5. Operational non-adiabatic guard & OFET saturation current sanity
    in_hopping = is_nonadiabatic_regime(0.025, 0.150)
    outside_hopping = not is_nonadiabatic_regime(0.090, 0.140)
    id_sat = ofet_saturation_current(w_um=500.0, l_um=50.0, c_i_f_m2=1.15e-4, mu_cm2_vs=mu_2d, v_g_v=-20.0, v_th_v=-2.0)
    checks.append(
        {
            "step_id": "S2",
            "obligation": "nonadiabatic_guard_and_ofet_sanity",
            "status": "falsify-pass" if (in_hopping and outside_hopping and id_sat > 0.0) else "fail",
            "detail": f"hopping_ok={in_hopping}, strong_coupling_flagged={outside_hopping}, I_Dsat={id_sat:.3e} A",
        }
    )

    all_pass = all(c["status"] == "falsify-pass" for c in checks)
    sys.stdout.write(json.dumps({"ok": all_pass, "checks": checks}, indent=2) + "\n")
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
