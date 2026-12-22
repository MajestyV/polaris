"""Optional advisory writing diagnostics for `amc_mdspec`."""

from __future__ import annotations

import re

from . import Finding
from .lex import LexedDoc

_THROAT_CLEARING: tuple[str, ...] = (
    "it is important to note that",
    "it is worth mentioning that",
    "in the realm of",
    "in today's rapidly evolving",
    "it goes without saying",
    "at the end of the day",
    "serves as a testament to",
    "as a matter of fact",
)

_VAGUE_INTENSIFIERS: tuple[str, ...] = (
    "delve",
    "tapestry",
    "groundbreaking",
    "cutting-edge",
    "synergy",
)

_ACRONYM_ALLOWLIST: frozenset[str] = frozenset(
    {
        "CPU", "GPU", "TPU", "RAM", "VRAM", "API", "CLI", "JSON", "YAML", "UTF",
        "PDF", "URL", "DOI", "HTML", "CSS", "HTTP", "HTTPS", "SSH", "UTC", "ISO",
        "POSIX", "ASCII", "CJK", "WSL", "MIT", "AST", "SDE", "ODE", "PDE", "DFT",
        "MD", "MCMC", "HMC", "ELBO", "MLP", "CNN", "GNN", "RNN", "LSTM", "LLM",
        "VAE", "GAN", "PINN", "MLFF", "RMSD", "MAE", "RMSE", "MSE", "PSNR", "FID",
        "SOTA", "OOD", "IID", "CUDA", "JAX", "WKB", "KCL", "NVT", "NPT", "NVE",
        "PBC", "SCF", "BFGS", "SGD", "EMA", "CFG", "DDPM", "DDIM", "HPC", "FP16",
        "FP32", "FP64", "BF16", "INT8", "DNA", "RNA", "TODO", "NOTE", "WARN",
        "ERR", "EOF", "CRLF",
        "MOSFET", "CMOS", "FINFET", "GAAFET", "TCAD", "RTL", "STA", "DRC", "LVS",
        "PPA", "SPICE", "HDL", "FPGA", "ASIC", "SRAM", "DRAM", "RRAM", "MRAM",
        "NVM", "EDA", "PVT", "ESD", "SOC", "AGI", "RLHF", "VHDL", "IEEE", "IEDM",
        "ISSCC", "VLSI", "JSSC", "TED", "EDL", "APL", "JAP", "PRX", "PRL", "PRB",
        "PRA", "BJT", "IGBT", "HEMT", "LED", "OLED", "MEMS", "STEM", "NIST",
        "SIAM", "DLMF", "KVL", "FFT", "FEM", "FVM", "FDTD", "BEM", "SVD", "PCA",
        "SNN", "NPU", "DMA", "ECC", "PLL", "ADC", "DAC", "DSP", "ALU", "ISA",
        "RISC", "SIMD", "SIMT", "HBM", "DDR", "PDK", "GDS", "OPC", "EUV", "DUV",
        "ALD", "CVD", "PVD", "CMP", "FIB", "SEM", "TEM", "AFM", "STM", "XPS",
        "XRD", "EELS", "NMR", "ESR", "EPR", "SQUID", "BEC", "QED", "QCD", "QFT",
        "BSM", "CMB",
    }
)

_ACRONYM_RE = re.compile(r"\b([A-Z]{3,6})\b")
_INLINE_MATH_RE = re.compile(r"\$[^$\n]+\$")
_DISPLAY_INLINE_RE = re.compile(r"\$\$.*?\$\$")


def _strip_code_and_math(code_masked_space: str) -> str:
    text = _DISPLAY_INLINE_RE.sub(lambda m: " " * len(m.group(0)), code_masked_space)
    return _INLINE_MATH_RE.sub(lambda m: " " * len(m.group(0)), text)


def _defined_acronyms(prose_chunks: list[str]) -> set[str]:
    defined: set[str] = set()
    joined = "\n".join(prose_chunks)
    for m in re.finditer(r"\(([A-Z]{3,6})\)", joined):
        defined.add(m.group(1))
    for m in re.finditer(r"（[^）]*?([A-Z]{3,6})）", joined):
        defined.add(m.group(1))
    return defined


def check_writing(lexed: LexedDoc, *, rel_path: str) -> list[Finding]:
    """Emit advisory writing warnings. All findings use `severity="warning"`."""
    findings: list[Finding] = []
    stripped_lines: list[tuple[int, str]] = []

    for pl in lexed.prose_lines:
        if pl.is_heading:
            continue
        stripped_lines.append((pl.line_no, _strip_code_and_math(pl.math_scan_line)))

    acronym_counts: dict[str, int] = {}
    first_line: dict[str, int] = {}
    prose_chunks = [text for _, text in stripped_lines]
    defined = _defined_acronyms(prose_chunks)

    for line_no, text in stripped_lines:
        low = text.lower()
        for phrase in _THROAT_CLEARING:
            if phrase in low:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="warning",
                        rule_id="WRITING_THROAT_CLEARING",
                        message=f"Redundant filler opener `{phrase}` weakens the sentence.",
                    )
                )
        for word in _VAGUE_INTENSIFIERS:
            if re.search(rf"\b{re.escape(word)}\b", low):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="warning",
                        rule_id="WRITING_VAGUE_INTENSIFIER",
                        message=f"Vague intensifier `{word}` should be replaced with a concrete claim.",
                    )
                )
        for m in _ACRONYM_RE.finditer(text):
            token = m.group(1)
            acronym_counts[token] = acronym_counts.get(token, 0) + 1
            first_line.setdefault(token, line_no)

    for token, count in acronym_counts.items():
        if count < 2:
            continue
        if token in _ACRONYM_ALLOWLIST or token in defined:
            continue
        findings.append(
            Finding(
                file=rel_path,
                line=first_line[token],
                severity="warning",
                rule_id="WRITING_UNDEFINED_ACRONYM",
                message=f"Acronym `{token}` appears {count} times without a parenthetical definition such as `({token})`.",
            )
        )

    return findings
