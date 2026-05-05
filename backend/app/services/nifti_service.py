import json
import math
import os
import tempfile
from pathlib import Path
from uuid import UUID

import nibabel as nib
import numpy as np
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.repositories.storage_repository import StorageRepository
from app.services.minio_service import MinioService


class NiftiMaskService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.storage_repository = StorageRepository(db)
        self.minio = MinioService()

    async def build_mask_nifti_from_upload(
        self,
        *,
        mask_file: UploadFile,
        mask_shape: str,
        source_file_id: UUID,
        slice_start: int | None = None,
        slice_end: int | None = None,
        slice_indices: str | None = None,
    ) -> bytes:
        shape = self._parse_shape(mask_shape)
        source = self.storage_repository.get(source_file_id)
        if source is None or source.is_deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source MRI file not found")

        raw = await mask_file.read()
        expected = math.prod(shape)
        if len(raw) != expected:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Mask byte length {len(raw)} does not match shape product {expected}",
            )

        source_bytes = self.minio.download_file(source.object_key)
        suffix = ".nii.gz" if source.object_key.lower().endswith(".nii.gz") else (Path(source.object_key).suffix or ".nii")
        source_img = self._load_nifti_bytes(source_bytes, suffix=suffix)
        source_shape = tuple(int(value) for value in source_img.shape[:3])
        selected_indices = self._parse_slice_indices(slice_indices)
        selected_slices = selected_indices or (
            list(range(slice_start, slice_end + 1)) if slice_start is not None and slice_end is not None else None
        )
        selected_subset = selected_slices is not None and shape[2] != source_shape[2]
        if selected_subset:
            if shape[0] != source_shape[0] or shape[1] != source_shape[1]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Selected mask shape {shape[:2]} does not match source MRI in-plane shape {source_shape[:2]}",
                )
            if any(index < 0 or index >= source_shape[2] for index in selected_slices):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Selected slice indices are outside source MRI")
            if shape[2] != len(selected_slices):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="mask_shape depth does not match selected slice count")
        elif source_shape != tuple(shape):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Mask shape {shape} does not match source MRI shape {source_shape}",
            )

        # Frontend sends z-major mask bytes: z, y, x. Nibabel expects x, y, z.
        zyx = np.frombuffer(raw, dtype=np.uint8).reshape((shape[2], shape[1], shape[0]))
        selected_xyz = np.transpose(zyx, (2, 1, 0)).astype(np.uint8)
        selected_xyz = np.where(selected_xyz > 0, 1, 0).astype(np.uint8)
        if selected_subset:
            xyz = np.zeros(source_shape, dtype=np.uint8)
            for local_z, source_z in enumerate(selected_slices):
                xyz[:, :, source_z] = selected_xyz[:, :, local_z]
        else:
            xyz = selected_xyz

        header = source_img.header.copy()
        header.set_data_dtype(np.uint8)
        header["scl_slope"] = 1
        header["scl_inter"] = 0
        mask_img = nib.Nifti1Image(xyz, source_img.affine, header=header)
        return self._dump_nifti_bytes(mask_img)

    @staticmethod
    def _parse_shape(mask_shape: str) -> tuple[int, int, int]:
        try:
            parsed = json.loads(mask_shape)
            shape = tuple(int(value) for value in parsed)
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid mask_shape") from exc
        if len(shape) != 3 or any(value <= 0 for value in shape):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="mask_shape must be [x,y,z]")
        return shape

    @staticmethod
    def _parse_slice_indices(slice_indices: str | None) -> list[int] | None:
        if not slice_indices:
            return None
        try:
            parsed = json.loads(slice_indices)
            indices = sorted({int(value) for value in parsed})
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid slice_indices") from exc
        if not indices:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="slice_indices cannot be empty")
        return indices

    @staticmethod
    def _load_nifti_bytes(data: bytes, suffix: str) -> nib.Nifti1Image:
        fd, path = tempfile.mkstemp(suffix=suffix)
        os.close(fd)
        try:
            with open(path, "wb") as tmp:
                tmp.write(data)
            try:
                return nib.load(path)
            except Exception as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Source MRI is not a readable NIfTI file") from exc
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    @staticmethod
    def _dump_nifti_bytes(image: nib.Nifti1Image) -> bytes:
        fd, path = tempfile.mkstemp(suffix=".nii.gz")
        os.close(fd)
        try:
            nib.save(image, path)
            with open(path, "rb") as output:
                return output.read()
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
