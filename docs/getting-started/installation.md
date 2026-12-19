# Installation & Deployment

HydroCore-RO runs identically on Windows, Linux, macOS, and **Streamlit Community Cloud** using **Python 3.11**.

!!! tip "Windows Command Prompt Tip"
    On Windows virtual environments, always prefix commands with `python -m` (`python -m pip ...`, `python -m pytest -v`, `python -m streamlit run main_app.py`) so you never hit `'pytest' is not recognized` launcher errors.

## Local Installation (Interactive App + Full Test Suite)

=== "Windows (Command Prompt)"

    ```bat
    git clone [https://github.com/sagirsifawa/hydrocore-ro.git](https://github.com/sagirsifawa/hydrocore-ro.git)
    cd hydrocore-ro
    python -m venv venv
    venv\Scripts\activate
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    python -m pip install pytest
    python -m pip install --no-deps -e .
    ```

=== "Linux / macOS"

    ```bash
    git clone [https://github.com/sagirsifawa/hydrocore-ro.git](https://github.com/sagirsifawa/hydrocore-ro.git)
    cd hydrocore-ro
    python3.11 -m venv venv
    source venv/bin/activate
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    python -m pip install pytest
    python -m pip install --no-deps -e .
    ```

## Verify Installation & Launch

```bat
python -m pytest -v
python benchmarks/run_benchmarks.py
python -m streamlit run main_app.py
```

Open **`http://localhost:8501`** in your browser.

## Pure-Python Engine Only (Headless Packaging)
To use only the calculation and optimization core (`engines` and `adapters`) inside another Python project without Streamlit:

```bat
python -m pip install -e .
```

## Streamlit Community Cloud Deployment
1. Fork or push the repository to GitHub.
2. In **Streamlit Community Cloud**, click **New app**, select `main_app.py` as the main file path.
3. Open **Advanced settings** and explicitly select **Python 3.11** (matching `runtime.txt` and ensuring prebuilt wheels for `numpy==1.26.4`, `scipy==1.13.0`, and `pandas==2.2.2`).
4. Deploy—root `requirements.txt` contains strictly runtime dependencies (documentation dependencies stay isolated inside `docs/requirements.txt`).
