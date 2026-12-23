# VisionTrace AI — Development & Evaluation Plan

## Practical Benchmark Datasets & Metrics

| Dataset | Role in VisionTrace AI | Primary Metrics | Expected Folder |
|---|---|---|---|
| **MOT17** | Person detection (YOLOv8) & multi-object tracking (ByteTrack) | `MOTA`, `IDF1`, `IDSW`, `Precision`, `Recall` | `datasets/MOT17/` |
| **CAVIAR** | Zone dwell time, activity timelines, proximity & interaction events | `Event F1`, `Interaction Precision/Recall`, `Dwell MAE (s)` | `datasets/CAVIAR/` |
| **Market-1501** | Same-clothes person re-identification (OSNet-x0_25) | `Rank-1`, `Rank-5`, `Rank-10`, `mAP` | `datasets/Market-1501/` |
| **PRCC** | Cloth-change cross-appearance matching (Automatic Mode: gait + body shape) | `Same-Cloth Rank-1/mAP`, `Cloth-Change Rank-1/mAP`, `Cluster Purity` | `datasets/PRCC/` |

## Running the Evaluation Harness

```powershell
$env:PYTHONPATH="backend"
python scripts/evaluate_benchmarks.py --dataset all
```

## Privacy, Consent, Retention & Bias Testing (DPDP Act 2023 Alignment)

1. **Purpose Limitation & Case Intake**: Every case captures `incident_type`, `incident_location`, `incident_date`, `incident_summary`, and `legal_basis`.
2. **Data Minimization & Evidence Integrity**: Original evidence video files are preserved read-only with SHA-256 verification. An optional **anime/cel-cartoon anonymized view** hides real faces during review without modifying the original file.
3. **Consent & Retention**: Cases store `consent_recorded`, `consent_purpose`, `retention_days` (default 90), and `retention_expires_at`, with dry-run/execute purge tooling under `/api/v1/system/compliance/retention/purge-expired`.
4. **Decision Support, Never Proof**: Scores display as assistive leads (e.g., `"73% match, based on body and gait"`), and reviewers confirm or reject each lead with every action saved in `audit_logs`.
5. **Bias & Fairness Testing**: `/api/v1/system/compliance/bias-report` monitors score variance across observable CCTV quality tiers and garment color groups. Formal demographic parity auditing must use consented, balanced evaluation datasets before field deployment.
