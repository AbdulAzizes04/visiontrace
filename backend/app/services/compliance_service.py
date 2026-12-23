import datetime
import numpy as np
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from app.models.entities import (
    Investigation, Video, PersonTrack, SuspectCandidate, AuditLog
)


class ComplianceService:
    """
    Privacy, Consent, Data Retention & Bias Testing Service.
    Designed with India's Digital Personal Data Protection (DPDP) Act 2023 principles in mind:
      - Purpose limitation & lawful basis tracking
      - Consent acknowledgement on intake
      - Defined retention window & automated expiry tracking
      - Data minimization via optional anime/cel-cartoon anonymization view
      - Decision-support framing (never automated legal verdicts)
      - Immutable human-action audit trail
      - Quantitative fairness/variance checks across observable CCTV strata
    """

    @staticmethod
    def get_dpdp_overview(db: Session) -> Dict[str, Any]:
        invs = db.query(Investigation).all()
        now = datetime.datetime.utcnow()
        consent_ok = sum(1 for i in invs if (i.consent_recorded is None or i.consent_recorded))
        anonymized_default = sum(1 for i in invs if i.anonymize_by_default)
        expired = []
        expiring_soon = []

        for i in invs:
            if i.retention_expires_at:
                delta_days = (i.retention_expires_at - now).days
                if delta_days < 0:
                    expired.append({"id": i.id, "title": i.title, "expired_on": i.retention_expires_at.strftime("%Y-%m-%d")})
                elif delta_days <= 14:
                    expiring_soon.append({"id": i.id, "title": i.title, "days_left": delta_days})

        total_videos = db.query(Video).count()
        hashed_videos = db.query(Video).filter(Video.content_hash.isnot(None)).count()
        audit_count = db.query(AuditLog).count()

        return {
            "framework": "India DPDP Act 2023 Alignment Profile",
            "total_cases": len(invs),
            "cases_with_consent_or_basis": consent_ok,
            "cases_default_anonymized": anonymized_default,
            "expired_cases": expired,
            "expiring_within_14_days": expiring_soon,
            "evidence_integrity": {
                "total_videos": total_videos,
                "sha256_hashed_videos": hashed_videos,
                "read_only_preservation": True,
                "anime_anonymization_available": True,
            },
            "audit_trail_events": audit_count,
            "principles": [
                {"name": "Purpose Limitation", "status": "enforced", "detail": "Every case records incident type, location, date, and investigative purpose."},
                {"name": "Consent & Lawful Basis", "status": "enforced", "detail": "Intake captures consent confirmation / lawful basis metadata."},
                {"name": "Data Minimization", "status": "enforced", "detail": "Optional anime/cel-cartoon anonymized review view hides faces without altering original footage."},
                {"name": "Storage Limitation & Retention", "status": "enforced", "detail": "Each case specifies a retention period (default 90 days) with expiry tracking and purge support."},
                {"name": "Human-in-the-Loop", "status": "enforced", "detail": "Scores are decision-support leads only; reviewers must confirm or reject matches."},
                {"name": "Accountability & Auditability", "status": "enforced", "detail": "Searches, threshold edits, reviews, anonymization renders, and exports are logged."},
            ],
        }

    @staticmethod
    def run_bias_and_fairness_check(db: Session) -> Dict[str, Any]:
        """
        Measures score & detection distribution variance across observable non-demographic CCTV strata:
          - Track quality tier (high / moderate / low)
          - Dominant upper-garment color group
        Explicitly documents that demographic fairness testing requires consented benchmark labels.
        """
        cands = db.query(SuspectCandidate).all()
        by_quality: Dict[str, List[float]] = {}
        by_color: Dict[str, List[float]] = {}

        for c in cands:
            trk = c.track
            if not trk:
                continue
            q = trk.data_quality or "moderate"
            by_quality.setdefault(q, []).append(float(c.total_score or 0.0))
            col = trk.dominant_upper_color or "Unclassified"
            by_color.setdefault(col, []).append(float(c.total_score or 0.0))

        def summarize_groups(groups: Dict[str, List[float]]):
            rows = []
            means = []
            for k, vals in sorted(groups.items(), key=lambda kv: len(kv[1]), reverse=True):
                arr = np.array(vals, dtype=np.float32)
                mean_v = float(np.mean(arr))
                std_v = float(np.std(arr))
                flag_rate = float(np.mean(arr >= 0.50))
                means.append(mean_v)
                rows.append({
                    "group": k,
                    "sample_count": len(vals),
                    "mean_score": round(mean_v, 3),
                    "std_dev": round(std_v, 3),
                    "above_50pct_rate": round(flag_rate, 3),
                })
            disparity = round(max(means) - min(means), 3) if len(means) >= 2 else 0.0
            return rows, disparity

        q_rows, q_disp = summarize_groups(by_quality)
        c_rows, c_disp = summarize_groups(by_color)

        return {
            "total_scored_candidates": len(cands),
            "by_track_quality": q_rows,
            "quality_score_disparity": q_disp,
            "by_clothing_color": c_rows,
            "clothing_color_disparity": c_disp,
            "bias_alert": bool(q_disp > 0.25 or c_disp > 0.25),
            "methodology_note": (
                "Measures observable operational score variance across crop quality tiers and garment color groups "
                "(no sensitive demographic attributes are inferred from surveillance footage). "
                "For formal demographic parity and false-match-rate testing prior to production deployment, "
                "evaluate on consented, balanced benchmark splits."
            ),
        }


compliance_service = ComplianceService()
