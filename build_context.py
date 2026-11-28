"""
HydroCore-RO v1.0 — Standalone Workspace Context & Backup Compiler.
"""

from __future__ import annotations

import fnmatch
import sys
from datetime import datetime
from pathlib import Path

# ==============================================================================
# OPERATION MANUAL: TARGET PATHS
# - Use relative paths starting from the workspace root (use forward slashes "/").
# - DO NOT use leading slashes (e.g., "/engines") or trailing slashes (e.g., "engines/").
# - Comment ("#") or uncomment any path below to control what gets extracted.
# - Default is ["."] (Full Workspace Snapshot).
# - CLI override also supported: `python build_context.py engines views`
# ==============================================================================

TARGET_PATHS = [
    ".",
    # "engines",
    # "views",
    # "tests",
    # "main_app.py",
    # "engines/fluid_mechanics.py",
    # "engines/thermodynamics.py",
]

# ==============================================================================
# SYSTEM CONSTANTS & CORE SAFETY EXCLUSIONS
# ==============================================================================
OUTPUT_FILE = "HydroCore_Context.txt"
PROJECT_NAME = "HydroCore-RO v1.0 (CHE 598 Final Year Research Project)"

ALWAYS_EXCLUDED_DIRS = {".git", "__pycache__", "venv", ".venv", "env", "ENV"}
ALWAYS_EXCLUDED_FILES = {OUTPUT_FILE, "build_context.py", "secrets.toml", ".env"}


def _load_gitignore_patterns(root: Path) -> list[str]:
    """Dynamically read ignore rules from .gitignore as the single source of truth."""
    gitignore_path = root / ".gitignore"
    if not gitignore_path.is_file():
        return []
    patterns: list[str] = []
    for raw_line in gitignore_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        patterns.append(line)
    return patterns


def _matches_gitignore(rel_path: Path, is_dir: bool, patterns: list[str]) -> bool:
    posix_path = rel_path.as_posix()
    name = rel_path.name
    for pat in patterns:
        dir_only = pat.endswith("/")
        clean_pat = pat.strip("/")
        if not clean_pat:
            continue
        if dir_only and not is_dir:
            # Also match any file residing inside an ignored directory
            if any(fnmatch.fnmatch(part, clean_pat) for part in rel_path.parts[:-1]):
                return True
            continue
        if "/" in clean_pat:
            if fnmatch.fnmatch(posix_path, clean_pat):
                return True
        else:
            if fnmatch.fnmatch(name, clean_pat):
                return True
            if any(fnmatch.fnmatch(part, clean_pat) for part in rel_path.parts[:-1]):
                return True
    return False


def _is_binary_file(file_path: Path) -> bool:
    """Detect binary artifacts automatically so any text/code/config file is supported."""
    try:
        with file_path.open("rb") as f:
            chunk = f.read(4096)
        if b"\x00" in chunk:
            return True
        chunk.decode("utf-8")
        return False
    except UnicodeDecodeError:
        return True
    except OSError:
        return True


def _is_excluded(rel_path: Path, full_path: Path, patterns: list[str]) -> bool:
    for part in rel_path.parts[:-1]:
        if part in ALWAYS_EXCLUDED_DIRS:
            return True
    name = rel_path.name
    if name in ALWAYS_EXCLUDED_FILES or name.startswith(".env."):
        return True
    if _matches_gitignore(rel_path, is_dir=False, patterns=patterns):
        return True
    if _is_binary_file(full_path):
        return True
    return False


def _collect_files(root: Path, targets: list[str], patterns: list[str]) -> list[Path]:
    found: dict[str, Path] = {}
    effective_targets = [t.strip() for t in targets if t.strip()]
    if not effective_targets:
        effective_targets = ["."]

    for raw_target in effective_targets:
        target = (root / raw_target).resolve()
        try:
            rel_target = target.relative_to(root)
        except ValueError:
            print(f"[WARN] Target outside workspace blocked: {raw_target}", file=sys.stderr)
            continue

        if not target.exists():
            print(f"[WARN] Target path not found, skipping: {raw_target}", file=sys.stderr)
            continue

        if target.is_file():
            if not _is_excluded(rel_target, target, patterns):
                found[rel_target.as_posix()] = rel_target
        else:
            for item in target.rglob("*"):
                if item.is_file():
                    rel = item.relative_to(root)
                    if not _is_excluded(rel, item, patterns):
                        found[rel.as_posix()] = rel

    # Sort root-level files first, then subdirectories alphabetically
    return sorted(found.values(), key=lambda p: (len(p.parts) > 1, p.as_posix()))


def _render_tree(files: list[Path]) -> str:
    dirs: set[tuple[str, ...]] = set()
    for f in files:
        for i in range(1, len(f.parts)):
            dirs.add(f.parts[:i])

    entries: list[tuple[tuple[str, ...], bool]] = [(d, True) for d in dirs] + [
        (f.parts, False) for f in files
    ]
    entries.sort(key=lambda item: item[0])

    lines = ["hydrocore_ro_project/"]
    for parts, is_dir in entries:
        depth = len(parts) - 1
        indent = "  |   " * depth
        label = f"{parts[-1]}/" if is_dir else parts[-1]
        lines.append(f"{indent}  |-- {label}")
    return "\n".join(lines)


def build_context(cli_targets: list[str]) -> None:
    root = Path(__file__).resolve().parent
    patterns = _load_gitignore_patterns(root)
    active_targets = cli_targets if cli_targets else TARGET_PATHS
    files = _collect_files(root, active_targets, patterns)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    scope_label = ", ".join(active_targets) if active_targets else "Full Workspace Snapshot"

    out_lines: list[str] = [
        "################################################################################",
        f"PROJECT: {PROJECT_NAME}",
        "TITLE: Process Simulation and Multi-Variable Optimization of an Industrial Brackish Water Reverse Osmosis System",
        f"GENERATED: {timestamp}",
        f"EXTRACTION SCOPE: {scope_label}",
        "################################################################################",
        "STANDALONE ARCHITECTURE & ENGINEERING BRIEF:",
        "- ENVIRONMENT: Native Windows Python 3.11 (isolated venv) -> GitHub -> Streamlit Community Cloud.",
        "- DECOUPLED MODULAR DESIGN:",
        "  * engines/ : Pure chemical engineering physics, thermodynamics, water chemistry, and optimization.",
        "  * views/   : Decoupled Streamlit UI screens and Matplotlib visualizations.",
        "  * tests/   : Automated unit and physical-conservation verification gates.",
        "  * main_app.py : Application entry controller.",
        "- CALIBRATED INDUSTRIAL BASELINE (Sagir Enterprises Limited, Sifawa, Sokoto State):",
        "  * Raw Borehole Feed: 385.0 mg/L TDS, pH 7.20, Ca Hardness 110 mg/L, Alkalinity 120 mg/L, 28.0 °C.",
        "  * Skid Hardware: 2 Parallel Vessels x 2 Series 8040 BW30-400 Elements (148.8 m2) + CDLF 8-16 Pump.",
        "  * Verified Phase 1 Baseline Output: Qp = 4.293 m3/hr | Recovery = 57.2% | Rej = 98.46% | SEC = 1.31 kWh/m3.",
        "- ENGINEERING STANDARD: Zero hardcoded estimates, strict mass/solute conservation (<0.01% error),",
        "  complete production-ready code with zero placeholders.",
        "################################################################################",
        "",
        "================================================================================",
        "PART 1: WORKSPACE TOPOLOGY MAP",
        "================================================================================",
        _render_tree(files),
        "",
        "================================================================================",
        "PART 2: VERIFIED SOURCE CODE & CONFIGURATION",
        "================================================================================",
        "",
    ]

    for rel in files:
        full_path = root / rel
        content = full_path.read_text(encoding="utf-8", errors="replace").rstrip()
        out_lines.extend(
            [
                "--------------------------------------------------------------------------------",
                f"FILE: {rel.as_posix()}",
                "--------------------------------------------------------------------------------",
                content if content else "[EMPTY STARTER FILE]",
                "",
                "",
            ]
        )

    output_path = root / OUTPUT_FILE
    output_path.write_text("\n".join(out_lines), encoding="utf-8")
    print(f"[SUCCESS] Compiled {len(files)} files into '{OUTPUT_FILE}' ({output_path.stat().st_size:,} bytes).")


if __name__ == "__main__":
    build_context(sys.argv[1:])