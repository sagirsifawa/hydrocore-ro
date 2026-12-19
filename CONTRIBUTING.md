# Contributing to HydroCore-RO

Thank you for helping improve **HydroCore-RO**! Contributions from chemical engineers, desalination researchers, and Python developers are warmly welcome.

## Local Development Setup

```bash
git clone [https://github.com/sagirsifawa/hydrocore-ro.git](https://github.com/sagirsifawa/hydrocore-ro.git)
cd hydrocore-ro
python -m venv venv
# Windows: venv\Scripts\activate  |  Linux/macOS: source venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -r docs/requirements.txt
python -m pip install pytest
python -m pip install --no-deps -e .
```

## Running the Full Verification, Docs & Benchmark Suite

Run all automated physics, optimization, security, UI, packaging, and documentation tests:

```bash
python -m pytest -v
```

Run the independent external reference benchmarks and strict documentation build:

```bash
python benchmarks/run_benchmarks.py
python -m mkdocs build --strict
```

Launch the interactive Streamlit application locally:

```bash
python -m streamlit run main_app.py
```

## Engineering & Pull Request Standards

- Keep core physics/chemistry (`engines/`) and adapters (`adapters/`) strictly decoupled from Streamlit UI modules (`views/`, `main_app.py`).
- Never hardcode raw hex color codes outside `views/design_tokens.py` and wrap all multi-line HTML/SVG fragments with `clean_html_block()`.
- Include unit tests in `tests/` verifying conservation closure (`< 0.01%`), `math.isfinite()` bounds, and zero regressions across existing suites.
- For questions, industrial validation datasets, or feature proposals, please open an Issue or Discussion.
