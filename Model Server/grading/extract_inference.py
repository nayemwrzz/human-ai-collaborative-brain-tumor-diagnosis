"""API grading check script.

Runs a real-case request against the FastAPI server and verifies the predicted
WHO grade matches the ground truth from the UTSW glioma metadata file.

Usage:
    python grading/extract_inference.py                  # auto-starts server if needed
  python grading/extract_inference.py --case BT0001 --tta 3
  python grading/extract_inference.py --endpoint grade

Exit codes:
  0  PASS (prediction matches expected grade)
  2  FAIL (prediction does not match expected grade)
  3  SKIP (no ground truth grade found)
  4  ERROR (I/O or API error)
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

import requests


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_API_URL = os.getenv("BRAIN_TUMOR_API_URL", "http://127.0.0.1:8002")
DEFAULT_CASE_ID = os.getenv("BRAIN_TUMOR_SAMPLE_CASE", "BT0001")
DEFAULT_METADATA = REPO_ROOT / "UTSW_Glioma_Metadata-2-1.tsv"
DEFAULT_CASES_DIR = r"D:\\UTSW-Glioma\\UTSW-Glioma"


def _expected_grade_label_from_numeric(grade_value: float) -> str:
    grade_int = int(round(float(grade_value)))
    mapping = {2: "Grade II", 3: "Grade III", 4: "Grade IV"}
    if grade_int not in mapping:
        raise ValueError(f"Unsupported grade value: {grade_value!r}")
    return mapping[grade_int]


def _metadata_delimiter(metadata_path: Path) -> str:
    return "\t" if metadata_path.suffix.lower() == ".tsv" else ","


def find_expected_grade_label(metadata_path: Path, case_id: str) -> Optional[str]:
    if not metadata_path.exists():
        raise FileNotFoundError(f"Metadata file not found: {metadata_path}")

    with metadata_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter=_metadata_delimiter(metadata_path))
        for row in reader:
            subject = (row.get("Subject ID") or "").strip()
            if subject != case_id:
                continue

            raw_grade = (row.get("Tumor Grade") or "").strip()
            if raw_grade == "":
                return None
            return _expected_grade_label_from_numeric(float(raw_grade))

    return None


def resolve_case_files(cases_dir: Path, case_id: str) -> dict[str, Path]:
    case_dir = cases_dir / case_id
    if not case_dir.is_dir():
        raise FileNotFoundError(f"Case folder not found: {case_dir}")

    def must(name: str) -> Path:
        p = case_dir / name
        if not p.exists():
            raise FileNotFoundError(f"Missing required file: {p}")
        return p

    files: dict[str, Path] = {
        "t1": must("brain_t1.nii.gz"),
        "t1ce": must("brain_t1ce.nii.gz"),
        "t2": must("brain_t2.nii.gz"),
        "flair": must("brain_flair.nii.gz"),
    }

    # Optional segmentation mask; if present it helps slice selection.
    for candidate in [
        "rtumorseg_manual_correction.nii.gz",
        "tumorseg_manual_correction.nii.gz",
        "tumorseg_FeTS.nii.gz",
    ]:
        p = case_dir / candidate
        if p.exists():
            files["seg"] = p
            break

    return files


def _check_server_ready(api_url: str) -> None:
    health = requests.get(f"{api_url}/health", timeout=10)
    health.raise_for_status()

    status = requests.get(f"{api_url}/models/status", timeout=10)
    status.raise_for_status()
    data = status.json()

    # Expecting keys: classifier/segmenter/grader
    if data.get("grading") != "loaded":
        raise RuntimeError(f"Grading model not loaded (models/status: {data})")


def _wait_for_server_ready(api_url: str, timeout_s: int = 240) -> None:
    t0 = time.time()
    last_err: Optional[Exception] = None
    while time.time() - t0 < timeout_s:
        try:
            _check_server_ready(api_url)
            return
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(2)
    raise RuntimeError(f"Server did not become ready within {timeout_s}s: {last_err}")


def _start_server(api_url: str) -> subprocess.Popen:
    if not (api_url.startswith("http://127.0.0.1") or api_url.startswith("http://localhost")):
        raise ValueError("Auto-start only supported for localhost URLs")

    env = os.environ.copy()
    env.setdefault("TF_LITE_DISABLE_JAX", "1")

    venv_python = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
    python_exe = str(venv_python) if venv_python.exists() else sys.executable

    cmd = [
        python_exe,
        "-m",
        "uvicorn",
        "brain_tumor_api.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8002",
    ]

    return subprocess.Popen(
        cmd,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def _tail_process_output(proc: subprocess.Popen, max_lines: int = 120) -> str:
    if proc.stdout is None:
        return ""
    try:
        out = proc.stdout.read() or ""
    except Exception:
        return ""
    lines = out.splitlines()[-max_lines:]
    return "\n".join(lines)


def call_predict(api_url: str, endpoint: str, case_id: str, files: dict[str, Path], tta_rounds: int) -> dict:
    if endpoint not in {"full", "grade"}:
        raise ValueError("endpoint must be 'full' or 'grade'")

    url = f"{api_url}/predict/{'full' if endpoint == 'full' else 'grade'}"

    form_data = {
        "patient_id": case_id,
        "tta_rounds": str(int(tta_rounds)),
    }

    # FastAPI expects these field names (see brain_tumor_api/main.py).
    multipart_files = {
        "t1_file": (files["t1"].name, files["t1"].open("rb"), "application/gzip"),
        "t1ce_file": (files["t1ce"].name, files["t1ce"].open("rb"), "application/gzip"),
        "t2_file": (files["t2"].name, files["t2"].open("rb"), "application/gzip"),
        "flair_file": (files["flair"].name, files["flair"].open("rb"), "application/gzip"),
    }
    if "seg" in files:
        multipart_files["seg_file"] = (files["seg"].name, files["seg"].open("rb"), "application/gzip")

    # Ensure file handles are closed even on request exceptions.
    handles = [t[1] for t in multipart_files.values()]
    try:
        resp = requests.post(url, data=form_data, files=multipart_files, timeout=600)
        if not resp.ok:
            # Try to surface FastAPI's structured error payload.
            body: str
            try:
                body = json.dumps(resp.json(), indent=2)
            except Exception:
                body = (resp.text or "").strip()
            raise RuntimeError(f"HTTP {resp.status_code} from {url}\n{body}")
        return resp.json()
    finally:
        for h in handles:
            try:
                h.close()
            except Exception:
                pass


def _extract_predicted_grade_label(payload: dict, endpoint: str) -> str:
    if endpoint == "grade":
        return str(payload.get("predicted_class"))

    grading = payload.get("grading")
    if not isinstance(grading, dict):
        raise KeyError(f"Missing 'grading' in /predict/full response keys={list(payload.keys())}")
    return str(grading.get("predicted_class"))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Check grade prediction against metadata.")
    parser.add_argument("--api", default=DEFAULT_API_URL, help="Base API URL (default: %(default)s)")
    parser.add_argument("--endpoint", choices=["full", "grade"], default="full", help="Which endpoint to call")
    parser.add_argument("--case", default=DEFAULT_CASE_ID, help="Case ID folder name (default: %(default)s)")
    parser.add_argument("--tta", type=int, default=3, help="TTA rounds to use (default: %(default)s)")
    parser.add_argument("--metadata", default=str(DEFAULT_METADATA), help="Path to metadata CSV/TSV")
    parser.add_argument("--cases-dir", default=str(DEFAULT_CASES_DIR), help="Path to cases folder")
    parser.add_argument(
        "--no-start-server",
        action="store_true",
        help="Do not auto-start uvicorn if the API is not reachable",
    )
    args = parser.parse_args(argv)

    api_url = args.api.rstrip("/")
    case_id = args.case

    server_proc: Optional[subprocess.Popen] = None
    started_server = False

    try:
        expected = find_expected_grade_label(Path(args.metadata), case_id)
        if expected is None:
            print(f"SKIP: No ground-truth grade found for {case_id} in {args.metadata}")
            return 3

        case_files = resolve_case_files(Path(args.cases_dir), case_id)

        try:
            _check_server_ready(api_url)
        except Exception:
            if args.no_start_server:
                raise
            print("API not reachable/ready - starting uvicorn ...")
            server_proc = _start_server(api_url)
            started_server = True
            _wait_for_server_ready(api_url, timeout_s=300)

        payload = call_predict(api_url, args.endpoint, case_id, case_files, args.tta)
        predicted = _extract_predicted_grade_label(payload, args.endpoint)

        print(f"Case:      {case_id}")
        print(f"Expected:  {expected}")
        print(f"Predicted: {predicted}")

        # Helpful extra context
        try:
            if args.endpoint == "grade":
                probs = payload.get("class_probabilities")
            else:
                probs = payload.get("grading", {}).get("class_probabilities")
            if isinstance(probs, dict):
                print("Probs:")
                for k, v in probs.items():
                    print(f"  {k}: {v}%")
        except Exception:
            pass

        if predicted == expected:
            print("PASS")
            return 0

        print("FAIL")
        return 2

    except requests.RequestException as e:
        print("ERROR: API request failed")
        print(str(e))
        return 4
    except Exception as e:
        print("ERROR:")
        print(str(e))
        if started_server and server_proc is not None and server_proc.poll() is not None:
            print("--- uvicorn output (tail) ---")
            print(_tail_process_output(server_proc))
        # Dump full traceback only if explicitly requested
        if os.getenv("DEBUG", "0") == "1":
            raise
        return 4
    finally:
        if started_server and server_proc is not None:
            try:
                server_proc.terminate()
                server_proc.wait(timeout=15)
            except Exception:
                try:
                    server_proc.kill()
                except Exception:
                    pass


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
