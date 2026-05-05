"""
Test the updated segmentation API with custom slice numbers.

EDIT THIS SECTION to configure:
  - case_id: which patient case to test
  - slice_numbers: which slices to segment
  - output_file: where to save the NIfTI file (None = don't save)
  - api_url: API server address
"""

import base64
from pathlib import Path
from typing import Optional

import requests
import nibabel as nib

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ⚙️  EDIT THESE SETTINGS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CASE_ID = "BT0005"                              # Patient case ID
SLICE_NUMBERS = [60, 65, 70, 75, 80]            # Slices to segment
OUTPUT_FILE = "segmentation_result.nii.gz"      # Output filename (None = don't save)
API_URL = "http://127.0.0.1:8000"               # API server URL
DATASET_ROOT = Path(r"D:\thesis_pipeline\UTSW-Glioma")  # Dataset location

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def find_file(base_dir, candidates):
    """Find first existing file from candidates."""
    for name in candidates:
        path = base_dir / name
        if path.exists():
            return path
    return None


def test_segment_with_slices(
    api_url: str,
    case_id: str,
    slice_numbers: list[int],
    output_file: Optional[str] = None,
) -> dict:
    """
    Test segmentation API with custom slice numbers.
    
    Args:
        api_url: Base URL of the API
        case_id: Patient case ID (e.g., "BT0001")
        slice_numbers: List of slice indices to segment
        output_file: Optional path to save output NIfTI file
    
    Returns:
        API response as dictionary
    """
    case_dir = DATASET_ROOT / case_id
    
    if not case_dir.exists():
        raise FileNotFoundError(f"Case directory not found: {case_dir}")
    
    # Find FLAIR file
    flair_candidates = ["brain_flair.nii.gz", "brain_flair.nii", "brain_fl_ants.nii"]
    flair_path = find_file(case_dir, flair_candidates)
    if not flair_path:
        raise FileNotFoundError(f"FLAIR file not found for case {case_id}")
    
    # Find T1CE file
    t1ce_candidates = ["brain_t1ce.nii.gz", "brain_t1ce_ants.nii.gz"]
    t1ce_path = find_file(case_dir, t1ce_candidates)
    if not t1ce_path:
        raise FileNotFoundError(f"T1CE file not found for case {case_id}")
    
    print(f"\n📁 Case: {case_id}")
    print(f"   FLAIR: {flair_path.name}")
    print(f"   T1CE:  {t1ce_path.name}")
    
    # Prepare files and parameters
    files = {
        "flair_file": (flair_path.name, open(flair_path, "rb"), "application/octet-stream"),
        "t1ce_file": (t1ce_path.name, open(t1ce_path, "rb"), "application/octet-stream"),
    }
    
    data = {
        "patient_id": case_id,
        "slice_numbers": ",".join(str(s) for s in slice_numbers),
    }
    
    print(f"\n🎯 Segmenting slices: {slice_numbers}")
    print(f"   Total slices: {len(slice_numbers)}")
    
    # Call API
    endpoint = f"{api_url.rstrip('/')}/predict/segment"
    print(f"   Endpoint: {endpoint}")
    
    try:
        response = requests.post(endpoint, files=files, data=data, timeout=300)
        response.raise_for_status()
        result = response.json()
    finally:
        for _, (_, handle, _) in files.items():
            handle.close()
    
    print(f"\n✅ API Response received")
    print(f"   Request ID: {result['request_id']}")
    print(f"   Slices processed: {result['num_slices_segmented']}")
    print(f"   Volume shape: {result['original_shape']}")
    print(f"   Segmented slices: {result['segmented_slices']}")
    print(f"   Processing time: {result['processing_time_seconds']:.2f}s")
    
    # Print region statistics
    print(f"\n📊 Region Statistics:")
    for region_name, stats in result["region_stats"].items():
        pixels = stats["pixel_count"]
        pct = stats["percentage"]
        print(f"   {region_name:20s} {pixels:8d} pixels ({pct:6.2f}%)")
    
    # Decode and save NIfTI file
    if output_file:
        print(f"\n💾 Saving NIfTI file...")
        nifti_bytes = base64.b64decode(result["nifti_segmentation_base64"])
        
        output_path = Path(output_file)
        output_path.write_bytes(nifti_bytes)
        
        # Load and display info
        nifti_img = nib.load(output_path)
        print(f"   Saved to: {output_path}")
        print(f"   Dimensions: {nifti_img.shape}")
        print(f"   Data type: {nifti_img.get_data_dtype()}")
    
    return result


def main():
    """Run segmentation test with configured parameters."""
    print("=" * 70)
    print("🧠 Segmentation API Test — Custom Slices")
    print("=" * 70)
    print(f"\n⚙️  Configuration:")
    print(f"   Case ID: {CASE_ID}")
    print(f"   Slices: {SLICE_NUMBERS}")
    print(f"   Output file: {OUTPUT_FILE}")
    print(f"   API URL: {API_URL}")
    print(f"   Dataset root: {DATASET_ROOT}\n")
    
    try:
        result = test_segment_with_slices(
            api_url=API_URL,
            case_id=CASE_ID,
            slice_numbers=SLICE_NUMBERS,
            output_file=OUTPUT_FILE,
        )
        print("\n" + "=" * 70)
        print("✅ Test completed successfully")
        print("=" * 70)
        return 0
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
