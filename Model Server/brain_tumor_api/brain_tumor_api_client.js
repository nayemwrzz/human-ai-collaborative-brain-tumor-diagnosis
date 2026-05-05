/**
 * brain_tumor_api_client.js
 * ─────────────────────────────────────────────────────────────
 * Node.js helper that your Express / Next.js backend uses to
 * call the FastAPI inference server.
 *
 * Usage:
 *   const { classifyTumor, segmentTumor, fullDiagnosis } = require('./brain_tumor_api_client');
 *
 * All functions accept file paths (or Buffer objects) and return
 * parsed JSON from the FastAPI server.
 */

const fs   = require("fs");
const path = require("path");
const FormData = require("form-data");   // npm install form-data
const fetch    = require("node-fetch");  // npm install node-fetch@2

const API_BASE = process.env.BRAIN_TUMOR_API_URL || "http://localhost:8000";

// ─────────────────────────────────────────────────────────────
// Classify tumor type
// files: { t1, t1ce, t2, flair, seg? }  ← file paths or Buffers
// ─────────────────────────────────────────────────────────────
async function classifyTumor({ t1, t1ce, t2, flair, seg = null, patientId = null, ttaRounds = 5 }) {
  const form = new FormData();
  form.append("t1_file",    toStream(t1),    "t1.nii.gz");
  form.append("t1ce_file",  toStream(t1ce),  "t1ce.nii.gz");
  form.append("t2_file",    toStream(t2),    "t2.nii.gz");
  form.append("flair_file", toStream(flair), "flair.nii.gz");
  if (seg)       form.append("seg_file",   toStream(seg), "seg.nii.gz");
  if (patientId) form.append("patient_id", patientId);
  form.append("tta_rounds", String(ttaRounds));

  const res = await fetch(`${API_BASE}/predict/classify`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`API error ${res.status}: ${await res.text()}`);
  return res.json();
}

// ─────────────────────────────────────────────────────────────
// Segment tumor regions
// files: { flair, t1ce }
// ─────────────────────────────────────────────────────────────
async function segmentTumor({ flair, t1ce, patientId = null }) {
  const form = new FormData();
  form.append("flair_file", toStream(flair), "flair.nii.gz");
  form.append("t1ce_file",  toStream(t1ce),  "t1ce.nii.gz");
  if (patientId) form.append("patient_id", patientId);

  const res = await fetch(`${API_BASE}/predict/segment`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`API error ${res.status}: ${await res.text()}`);
  return res.json();
}

// ─────────────────────────────────────────────────────────────
// Full diagnosis (classification + segmentation)
// ─────────────────────────────────────────────────────────────
async function fullDiagnosis({ t1, t1ce, t2, flair, seg = null, patientId = null }) {
  const form = new FormData();
  form.append("t1_file",    toStream(t1),    "t1.nii.gz");
  form.append("t1ce_file",  toStream(t1ce),  "t1ce.nii.gz");
  form.append("t2_file",    toStream(t2),    "t2.nii.gz");
  form.append("flair_file", toStream(flair), "flair.nii.gz");
  if (seg)       form.append("seg_file",   toStream(seg), "seg.nii.gz");
  if (patientId) form.append("patient_id", patientId);

  const res = await fetch(`${API_BASE}/predict/full`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`API error ${res.status}: ${await res.text()}`);
  return res.json();
}

// ─────────────────────────────────────────────────────────────
// Grade prediction (Grade II/III/IV)
// files: { t1, t1ce, t2, flair, seg? }
// ─────────────────────────────────────────────────────────────
async function gradeTumor({ t1, t1ce, t2, flair, seg = null, patientId = null, ttaRounds = 10 }) {
  const form = new FormData();
  form.append("t1_file",    toStream(t1),    "t1.nii.gz");
  form.append("t1ce_file",  toStream(t1ce),  "t1ce.nii.gz");
  form.append("t2_file",    toStream(t2),    "t2.nii.gz");
  form.append("flair_file", toStream(flair), "flair.nii.gz");
  if (seg)       form.append("seg_file",   toStream(seg), "seg.nii.gz");
  if (patientId) form.append("patient_id", patientId);
  form.append("tta_rounds", String(ttaRounds));

  const res = await fetch(`${API_BASE}/predict/grade`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`API error ${res.status}: ${await res.text()}`);
  return res.json();
}

// ─────────────────────────────────────────────────────────────
// Helper: accept file path or Buffer
// ─────────────────────────────────────────────────────────────
function toStream(source) {
  if (typeof source === "string") return fs.createReadStream(source);
  if (Buffer.isBuffer(source))   return source;
  return source; // assume already a stream
}

module.exports = { classifyTumor, segmentTumor, fullDiagnosis, gradeTumor };
