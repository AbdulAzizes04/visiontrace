import os
import re
import json
import cv2
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.models.entities import (
    Investigation, Video, Camera, PersonTrack, TrackObservation,
    ActivityEvent, GaitSequence, SuspectSearch, SuspectCandidate,
    AutoClusterMatch, Zone, ChatbotConversation, ChatbotMessage
)
from app.services.analytics_service import analytics_service
from app.services.explainability_service import build_explainability_breakdown, group_unique_persons
from app.ml.text_search.clip_searcher import clip_searcher


def format_timestamp(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    m = int(seconds // 60)
    s = int(seconds % 60)
    return f"{m:02d}:{s:02d}"


def _parse_time_token(token: str) -> Optional[float]:
    token = token.strip().lower()
    if ":" in token:
        parts = token.split(":")
        try:
            if len(parts) == 2:
                return int(parts[0]) * 60 + int(parts[1])
            if len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        except ValueError:
            return None
    m = re.match(r'^(\d+(?:\.\d+)?)\s*s?$', token)
    if m:
        return float(m.group(1))
    return None


class ChatbotService:
    @staticmethod
    def _build_link_source(
        title: str,
        timestamp_seconds: float,
        video_id: Optional[str] = None,
        tracker_id: Optional[int] = None,
        source_type: str = "timestamp",
    ) -> Dict[str, Any]:
        ts = round(float(timestamp_seconds), 2)
        href = f"/evidence?t={ts}" + (f"&v={video_id}" if video_id else "")
        return {
            "type": source_type,
            "tracker_id": tracker_id,
            "video_id": video_id,
            "timestamp_seconds": ts,
            "title": title,
            "jump_url": href,
        }

    @staticmethod
    def answer_investigation_query(
        db: Session,
        investigation_id: str,
        user_id: str,
        question: str,
        conversation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Strictly database-grounded forensic investigation chatbot.
        Answers ONLY from stored tracks, timestamps, zones, events, candidates, and embeddings.
        Always cites exact timestamps with jump-to-video links, and explicitly says so
        when the stored footage data cannot answer a question.
        """
        if not conversation_id:
            conv = ChatbotConversation(
                investigation_id=investigation_id,
                user_id=user_id,
                title=f"Chat: {question[:30]}...",
            )
            db.add(conv)
            db.flush()
            conversation_id = conv.id
        else:
            conv = db.query(ChatbotConversation).filter(ChatbotConversation.id == conversation_id).first()
            if not conv:
                conv = ChatbotConversation(
                    id=conversation_id,
                    investigation_id=investigation_id,
                    user_id=user_id,
                    title="Investigation Assistant",
                )
                db.add(conv)
                db.flush()

        q_lower = question.lower().strip()
        # Normalize common user typos & spelling variations
        q_norm = (
            q_lower
            .replace("amn", "man")
            .replace("womna", "woman")
            .replace("t-shirt", "shirt")
            .replace("t shirt", "shirt")
            .replace("tshirt", "shirt")
            .replace("colour", "color")
            .replace("blk", "black")
            .replace("wht", "white")
        )
        q_tokens = set(re.findall(r'[a-z0-9]+', q_norm))
        color_words = {"black", "dark", "white", "light", "red", "blue", "green", "yellow", "grey", "gray", "orange", "brown", "purple", "pink"}
        garment_words = {"dress", "shirt", "hoodie", "jacket", "coat", "pant", "pants", "jean", "jeans", "trouser", "trousers", "short", "shorts", "skirt", "top", "sweater", "suit", "outfit", "clothes", "wearing", "wore", "wear"}
        asked_colors = sorted(q_tokens & color_words)
        has_garment_or_color = bool(asked_colors) or bool(q_tokens & garment_words)

        fallback_notice = "[Notice: Database-Grounded Forensic Engine active]\n\n"
        sources: List[Dict[str, Any]] = []
        response_text = ""

        # Common references
        track_match = re.search(r'(?:track|person|subject)\s*#?\s*(\d+)', q_norm)
        target_tracker_id = int(track_match.group(1)) if track_match else None

        time_tokens = re.findall(r'\b\d{1,2}:\d{2}(?::\d{2})?\b', q_norm)
        target_time_seconds = _parse_time_token(time_tokens[0]) if time_tokens else None

        primary_video = db.query(Video).filter(Video.investigation_id == investigation_id).first()
        primary_vid_id = primary_video.id if primary_video else None
        video_duration = float(primary_video.duration) if (primary_video and primary_video.duration) else 0.0

        # 0. Strict Abstention for questions clearly outside stored surveillance data
        unanswerable_keywords = [
            "what did they say", "conversation", "audio", "spoken", "voice", "words",
            "phone number", "credit card", "ssn", "aadhaar", "passport", "bank balance",
            "weather", "temperature", "real name", "legal identity", "motive", "guilty",
            "innocent", "home address", "outside the camera", "before recording", "after recording",
            "next day", "yesterday", "why did", "secret", "whisper", "hear",
        ]
        if any(k in q_lower for k in unanswerable_keywords):
            response_text = (
                "The stored footage data cannot answer this question. "
                "This assistant only queries visual tracking records (tracks, timestamps, zones, dwell times, "
                "interactions, and similarity leads) extracted from the uploaded video. "
                "It does not have access to audio transcripts, private identities, motives, or off-camera events."
            )

        # 0.5 Explainable AI: "why was track 5 matched?", "what factors made that decision?", "explain suspect score"
        elif any(w in q_norm for w in ["explain", "factor", "factors", "what made", "score breakdown", "reasoning", "why was", "why is", "why track", "why did you match", "why match"]):
            searches = db.query(SuspectSearch).filter(SuspectSearch.investigation_id == investigation_id).all()
            search_map = {s.id: s for s in searches}
            search_ids = list(search_map.keys())
            target_cand = None
            if search_ids:
                all_cands = db.query(SuspectCandidate).filter(
                    SuspectCandidate.search_id.in_(search_ids)
                ).order_by(SuspectCandidate.total_score.desc()).all()
                if target_tracker_id is not None:
                    target_cand = next((c for c in all_cands if c.track and c.track.tracker_id == target_tracker_id), None)
                else:
                    target_cand = next((c for c in all_cands if c.review_status == "confirmed_match"), None) or (all_cands[0] if all_cands else None)

            if not target_cand or not target_cand.track:
                response_text = (
                    "No suspect match score is stored for that track yet. "
                    "Run a photo or text search in Suspect Search first, then ask 'Why was track #X matched?'."
                )
            else:
                srch = search_map.get(target_cand.search_id)
                s_type = srch.search_type if srch else "photo"
                s_query = srch.query_text if srch else None
                f_sc = float(target_cand.face_score) if target_cand.face_score is not None else 0.0
                g_sc = float(target_cand.gait_score) if target_cand.gait_score is not None else 0.0
                h_sc = float(target_cand.height_score) if target_cand.height_score is not None else 0.0
                xai = build_explainability_breakdown(
                    search_type=s_type,
                    total_score=float(target_cand.total_score or 0.0),
                    body_score=float(target_cand.body_score or 0.0),
                    face_score=f_sc if f_sc > 0 else None,
                    gait_score=g_sc if g_sc > 0 else None,
                    height_score=h_sc if h_sc > 0 else None,
                    text_score=float(target_cand.text_score or 0.0),
                    face_status="active" if f_sc > 0 else "not_detected",
                    gait_status="active" if g_sc > 0 else "insufficient_frames",
                    height_status="active" if h_sc > 0 else "not_provided",
                    confidence_label=target_cand.confidence_label,
                    explanation=target_cand.explanation,
                    query_text=s_query,
                )
                lines = [
                    f"Explainable AI Breakdown for Track #{target_cand.track.tracker_id} ({xai['method_label']}):",
                    f"Final Score: {xai['final_score_pct']:.0f}% — {xai['summary']}",
                    "",
                    "Factor-by-factor contribution:",
                ]
                for fac in xai["factors"]:
                    if fac["available"]:
                        lines.append(f"• {fac['name']}: {fac['raw_score']:.0f}% score × {fac['effective_weight']:.0f}% weight = +{fac['contribution_pts']:.1f} pts ({fac['reason']})")
                    else:
                        lines.append(f"• {fac['name']}: Skipped ({fac['reason']})")
                lines.append("\nLimitations: " + " | ".join(xai["limitations"]))
                response_text = "\n".join(lines)
                sources.append(ChatbotService._build_link_source(
                    title=f"Track #{target_cand.track.tracker_id} ({format_timestamp(target_cand.track.first_timestamp)})",
                    timestamp_seconds=target_cand.track.first_timestamp,
                    video_id=target_cand.track.video_id,
                    tracker_id=target_cand.track.tracker_id,
                    source_type="explainability",
                ))

        # 0.6 Most appearances / same person / multiple track IDs (uses non-destructive Unique Person Grouping)
        elif any(w in q_norm for w in [
            "appears most", "appear most", "most times", "most frequent", "most often",
            "came back", "re-enter", "reenter", "multiple track", "same person",
            "duplicate track", "duplicate id", "same id", "linked track", "unique person",
            "most visible", "longest overall", "longest time", "most time",
        ]):
            grouping = group_unique_persons(db, investigation_id, similarity_threshold=0.78)
            groups = grouping.get("person_groups", [])
            links = grouping.get("duplicate_track_links", [])

            if not groups:
                response_text = "No person tracks have been processed for this investigation yet."
            elif any(w in q_norm for w in ["same person", "multiple track", "duplicate", "same id", "linked track"]):
                if links:
                    lines = [
                        f"Non-destructive cross-track check found {len(links)} probable same-person link(s) "
                        f"across {grouping['total_raw_tracks']} raw ByteTrack IDs (grouped into ~{grouping['total_unique_persons']} unique person(s)):"
                    ]
                    for ln in links[:6]:
                        lines.append(
                            f"• Track #{ln['tracker_a']} ({format_timestamp(ln['t_a_in'])}–{format_timestamp(ln['t_a_out'])}) "
                            f"↔ Track #{ln['tracker_b']} ({format_timestamp(ln['t_b_in'])}–{format_timestamp(ln['t_b_out'])}) "
                            f"— {ln['similarity_pct']}% OSNet body similarity ({ln['time_gap_seconds']:.1f}s apart)"
                        )
                        sources.append(ChatbotService._build_link_source(
                            title=f"Track #{ln['tracker_a']} ({format_timestamp(ln['t_a_in'])})",
                            timestamp_seconds=ln["t_a_in"],
                            video_id=primary_vid_id,
                            tracker_id=ln["tracker_a"],
                            source_type="person_group",
                        ))
                        sources.append(ChatbotService._build_link_source(
                            title=f"Track #{ln['tracker_b']} ({format_timestamp(ln['t_b_in'])})",
                            timestamp_seconds=ln["t_b_in"],
                            video_id=primary_vid_id,
                            tracker_id=ln["tracker_b"],
                            source_type="person_group",
                        ))
                    lines.append("\nNote: Overlapping tracks are never merged. Confirm visually in the side video player before treating linked IDs as one person.")
                    response_text = "\n".join(lines)
                else:
                    response_text = (
                        f"No non-overlapping track pairs exceeded the 78% OSNet similarity threshold across "
                        f"{grouping['total_raw_tracks']} raw track IDs. Each track currently appears to be a separate entry."
                    )
            else:
                want_duration = any(w in q_norm for w in ["longest overall", "longest time", "most visible"]) or ("most time" in q_norm and "most times" not in q_norm)
                ranked = sorted(
                    groups,
                    key=lambda g: (g["total_duration_seconds"], g["appearance_count"]) if want_duration else (g["appearance_count"], g["total_duration_seconds"]),
                    reverse=True,
                )
                top = ranked[0]
                t_ids_str = ", ".join(f"Track #{tid}" for tid in top["tracker_ids"])
                lines = [
                    f"Grouped Unique Person Analysis ({grouping['total_raw_tracks']} raw ByteTrack IDs → ~{grouping['total_unique_persons']} unique person(s)):",
                    "",
                ]
                if want_duration:
                    lines.append(
                        f"Most visible person overall: {top['person_label']} ({t_ids_str}) — "
                        f"{top['total_duration_seconds']:.1f}s total across {top['appearance_count']} appearance(s)."
                    )
                else:
                    lines.append(
                        f"Person appearing most times: {top['person_label']} ({t_ids_str}) — "
                        f"{top['appearance_count']} separate appearance(s), {top['total_duration_seconds']:.1f}s total"
                        + (f" (avg {top['avg_similarity_pct']}% OSNet body similarity)." if top["has_multiple_ids"] else ".")
                    )
                lines.append("\nAppearances:")
                for ap in top["appearances"]:
                    ts_in = format_timestamp(ap["first_timestamp"])
                    ts_out = format_timestamp(ap["last_timestamp"])
                    lines.append(f"• Track #{ap['tracker_id']}: {ts_in} – {ts_out} ({ap['duration_seconds']:.1f}s)")
                    sources.append(ChatbotService._build_link_source(
                        title=f"{top['person_label']} · Track #{ap['tracker_id']} ({ts_in})",
                        timestamp_seconds=ap["first_timestamp"],
                        video_id=ap["video_id"],
                        tracker_id=ap["tracker_id"],
                        source_type="person_group",
                    ))
                if len(ranked) > 1 and ranked[1]["has_multiple_ids"]:
                    lines.append("\nOther multi-ID person groups:")
                    for g in ranked[1:4]:
                        if not g["has_multiple_ids"]:
                            continue
                        ids_s = ", ".join(f"#{tid}" for tid in g["tracker_ids"])
                        lines.append(f"• {g['person_label']} ({ids_s}): {g['appearance_count']} appearances, {g['total_duration_seconds']:.1f}s total ({g['avg_similarity_pct']}% similarity)")
                lines.append("\nNote: Cross-track grouping keeps raw ByteTrack IDs intact and is decision support only — verify visually.")
                response_text = "\n".join(lines)

        # 1. Zone dwell queries: "who stayed longest near the bench?", "dwell time in entrance"
        elif any(w in q_lower for w in ["longest", "dwell", "stayed", "near the", "loiter", "zone", "bench", "entrance", "walkway", "exit"]):
            analytics = analytics_service.compute_investigation_analytics(db, investigation_id, generate_images=False)
            zones = analytics.get("zones", [])
            matched_zone = None
            for z in zones:
                z_name_low = z["name"].lower()
                z_tokens = [tok for tok in re.split(r'[\s/\-_]+', z_name_low) if len(tok) >= 3]
                if z_name_low in q_lower or any(tok in q_lower for tok in z_tokens):
                    matched_zone = z
                    break

            if not zones:
                response_text = "No zones are configured for this investigation yet. Open the Reports page to define zones."
            elif matched_zone:
                top = matched_zone.get("longest_stay")
                if top:
                    response_text = (
                        f"According to stored zone dwell records for '{matched_zone['name']}', "
                        f"Track #{top['tracker_id']} stayed the longest at {top['dwell_seconds']:.2f} seconds "
                        f"(first observed at {format_timestamp(top['first_timestamp'])}). "
                        f"Total cumulative dwell across all tracks in '{matched_zone['name']}': "
                        f"{matched_zone['total_dwell_seconds']:.2f}s."
                    )
                    sources.append(ChatbotService._build_link_source(
                        title=f"Track #{top['tracker_id']} near {matched_zone['name']} ({format_timestamp(top['first_timestamp'])})",
                        timestamp_seconds=top["first_timestamp"],
                        video_id=primary_vid_id,
                        tracker_id=top["tracker_id"],
                        source_type="zone_dwell",
                    ))
                else:
                    response_text = (
                        f"The stored footage data shows zero recorded dwell time inside zone '{matched_zone['name']}'. "
                        f"No tracked person entered that region during the processed video ({format_timestamp(0)}–{format_timestamp(video_duration)})."
                    )
            elif "bench" in q_lower:
                response_text = (
                    "No zone named 'bench' matched the stored zones for this investigation. "
                    f"Available zones are: {', '.join(z['name'] for z in zones)}. "
                    "You can add a custom 'Bench' zone in the Reports & Analytics tab."
                )
            else:
                lines = []
                for z in zones:
                    top = z.get("longest_stay")
                    if top:
                        lines.append(f"• {z['name']}: Track #{top['tracker_id']} stayed longest ({top['dwell_seconds']:.2f}s)")
                        sources.append(ChatbotService._build_link_source(
                            title=f"{z['name']} — Track #{top['tracker_id']} ({format_timestamp(top['first_timestamp'])})",
                            timestamp_seconds=top["first_timestamp"],
                            video_id=primary_vid_id,
                            tracker_id=top["tracker_id"],
                            source_type="zone_dwell",
                        ))
                    else:
                        lines.append(f"• {z['name']}: No tracked person stayed in this zone.")
                response_text = "Zone dwell-time summary from stored records:\n" + "\n".join(lines)

        # 2. Time-range entry/presence queries: "who entered between 2:00 and 2:10"
        elif "between" in q_lower and len(time_tokens) >= 2:
            t_start = _parse_time_token(time_tokens[0])
            t_end = _parse_time_token(time_tokens[1])
            if t_start is not None and t_end is not None:
                if t_start > t_end:
                    t_start, t_end = t_end, t_start

                if video_duration > 0 and t_start > video_duration:
                    response_text = (
                        f"The stored footage cannot answer who entered between {format_timestamp(t_start)} and "
                        f"{format_timestamp(t_end)} because the recorded video is only {format_timestamp(video_duration)} long."
                    )
                else:
                    if any(w in q_lower for w in ["enter", "entered", "arrived", "first"]):
                        matched_tracks = db.query(PersonTrack).filter(
                            PersonTrack.investigation_id == investigation_id,
                            PersonTrack.first_timestamp >= t_start,
                            PersonTrack.first_timestamp <= t_end,
                        ).order_by(PersonTrack.first_timestamp).all()
                        verb = "first entered"
                    else:
                        matched_tracks = db.query(PersonTrack).filter(
                            PersonTrack.investigation_id == investigation_id,
                            PersonTrack.first_timestamp <= t_end,
                            PersonTrack.last_timestamp >= t_start,
                        ).order_by(PersonTrack.first_timestamp).all()
                        verb = "were present"

                    if matched_tracks:
                        lines = []
                        for trk in matched_tracks:
                            lines.append(
                                f"• Track #{trk.tracker_id} — entered {format_timestamp(trk.first_timestamp)}, "
                                f"exited {format_timestamp(trk.last_timestamp)} ({trk.observation_count} detections)"
                            )
                            sources.append(ChatbotService._build_link_source(
                                title=f"Track #{trk.tracker_id} at {format_timestamp(trk.first_timestamp)}",
                                timestamp_seconds=trk.first_timestamp,
                                video_id=trk.video_id,
                                tracker_id=trk.tracker_id,
                                source_type="track_entry",
                            ))
                        response_text = (
                            f"{len(matched_tracks)} track(s) {verb} between {format_timestamp(t_start)} and {format_timestamp(t_end)}:\n"
                            + "\n".join(lines)
                        )
                    else:
                        response_text = (
                            f"No tracked individuals {verb} between {format_timestamp(t_start)} and {format_timestamp(t_end)} "
                            f"in the stored footage (video spans {format_timestamp(0)}–{format_timestamp(video_duration)})."
                        )

        # 3. Interaction / meeting queries: "did the suspect meet anyone?", "who met track 1?"
        elif any(w in q_lower for w in ["meet", "met", "interact", "interaction", "proximity", "together", "associate", "supporter", "talk"]):
            # Resolve target tracker ID (if asking about "suspect", use confirmed or highest-scoring candidate)
            resolved_tracker_id = target_tracker_id
            suspect_note = ""
            if resolved_tracker_id is None and "suspect" in q_lower:
                s_ids = [s.id for s in db.query(SuspectSearch).filter(SuspectSearch.investigation_id == investigation_id).all()]
                top_cand = None
                if s_ids:
                    top_cand = db.query(SuspectCandidate).filter(
                        SuspectCandidate.search_id.in_(s_ids),
                        SuspectCandidate.review_status == "confirmed_match",
                    ).order_by(SuspectCandidate.total_score.desc()).first()
                    if not top_cand:
                        top_cand = db.query(SuspectCandidate).filter(
                            SuspectCandidate.search_id.in_(s_ids)
                        ).order_by(SuspectCandidate.total_score.desc()).first()
                if top_cand and top_cand.track:
                    resolved_tracker_id = top_cand.track.tracker_id
                    suspect_note = (
                        f"(Using {'confirmed match' if top_cand.review_status == 'confirmed_match' else 'top candidate lead'} "
                        f"Track #{resolved_tracker_id}: {top_cand.confidence_label or f'{round(top_cand.total_score*100)}% match'}.) "
                    )
                else:
                    response_text = (
                        "The stored data does not yet have a suspect candidate match linked to this investigation. "
                        "Run a suspect photo search or specify a track number (e.g., 'Did track 1 meet anyone?')."
                    )

            if not response_text:
                prox_events = db.query(ActivityEvent).filter(
                    ActivityEvent.investigation_id == investigation_id,
                    ActivityEvent.event_type.in_(["proximity", "interaction", "suspect_supporter_interaction"]),
                ).order_by(ActivityEvent.timestamp_seconds).all()

                matched_lines = []
                seen_keys = set()
                for ev in prox_events:
                    try:
                        det = json.loads(ev.details_json) if ev.details_json else {}
                    except Exception:
                        det = {}
                    t1 = det.get("tracker_id")
                    t2 = det.get("interacting_tracker_id") or det.get("associate_tracker_id")
                    if t1 is None or t2 is None or t1 == t2:
                        continue
                    if resolved_tracker_id is not None and resolved_tracker_id not in (int(t1), int(t2)):
                        continue
                    other = int(t2) if (resolved_tracker_id is not None and int(t1) == resolved_tracker_id) else int(t1)
                    key = (min(int(t1), int(t2)), max(int(t1), int(t2)), int(ev.timestamp_seconds // 2))
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)
                    ts_str = format_timestamp(ev.timestamp_seconds)
                    dist = det.get("distance_px")
                    dist_txt = f" (~{dist:.0f}px apart)" if dist else ""
                    if resolved_tracker_id is not None:
                        matched_lines.append(f"• [{ts_str}] Track #{resolved_tracker_id} came in close proximity to Track #{other}{dist_txt}.")
                    else:
                        matched_lines.append(f"• [{ts_str}] Track #{t1} and Track #{t2} observed in close proximity{dist_txt}.")
                    sources.append(ChatbotService._build_link_source(
                        title=f"Interaction T#{t1} & T#{t2} at {ts_str}",
                        timestamp_seconds=ev.timestamp_seconds,
                        video_id=ev.video_id,
                        tracker_id=resolved_tracker_id or int(t1),
                        source_type="interaction",
                    ))
                    if len(matched_lines) >= 8:
                        break

                if matched_lines:
                    response_text = (
                        f"{suspect_note}Close-proximity encounters recorded in the stored footage:\n"
                        + "\n".join(matched_lines)
                        + "\n\nNote: Proximity indicates spatial closeness only; audio/intent cannot be verified from video alone."
                    )
                else:
                    if resolved_tracker_id is not None:
                        response_text = f"{suspect_note}No close-proximity interactions were recorded for Track #{resolved_tracker_id} in the stored footage."
                    else:
                        response_text = "No close-proximity interactions between separate tracked individuals were recorded in the stored footage."

        # 4. Cloth-change / auto-cluster query
        elif any(w in q_lower for w in ["cloth", "clothes", "outfit", "change", "cluster", "different color"]):
            matches = db.query(AutoClusterMatch).filter(
                AutoClusterMatch.investigation_id == investigation_id,
                AutoClusterMatch.cloth_change_flagged == True,
            ).order_by(AutoClusterMatch.combined_score.desc()).all()
            if matches:
                lines = []
                for m in matches[:6]:
                    tA, tB = m.track_a, m.track_b
                    if not tA or not tB:
                        continue
                    lines.append(
                        f"• Track #{tA.tracker_id} ({tA.dominant_upper_color or '?'}) at {format_timestamp(tA.first_timestamp)} "
                        f"↔ Track #{tB.tracker_id} ({tB.dominant_upper_color or '?'}) at {format_timestamp(tB.first_timestamp)} "
                        f"— {round(m.combined_score*100)}% gait/body similarity [{m.review_status}]"
                    )
                    sources.append(ChatbotService._build_link_source(
                        title=f"Track #{tA.tracker_id} at {format_timestamp(tA.first_timestamp)}",
                        timestamp_seconds=tA.first_timestamp,
                        video_id=tA.video_id,
                        tracker_id=tA.tracker_id,
                        source_type="cloth_change",
                    ))
                    sources.append(ChatbotService._build_link_source(
                        title=f"Track #{tB.tracker_id} at {format_timestamp(tB.first_timestamp)}",
                        timestamp_seconds=tB.first_timestamp,
                        video_id=tB.video_id,
                        tracker_id=tB.tracker_id,
                        source_type="cloth_change",
                    ))
                response_text = "Flagged cross-appearance / possible cloth-change pairs:\n" + "\n".join(lines)
            else:
                response_text = (
                    "No cloth-change alerts are currently stored for this investigation. "
                    "Run Automatic Mode (No-Photo Clustering) in the Suspect Search tab to scan for clothing changes."
                )

        # 5. Gait analysis query
        elif "gait" in q_lower or "walking style" in q_lower or "stride" in q_lower:
            if target_tracker_id is not None:
                track = db.query(PersonTrack).filter(
                    PersonTrack.investigation_id == investigation_id,
                    PersonTrack.tracker_id == target_tracker_id,
                ).first()
                if not track:
                    response_text = f"Track #{target_tracker_id} was not found in this investigation's recorded tracks."
                else:
                    gait = db.query(GaitSequence).filter(GaitSequence.track_id == track.id).first()
                    if not gait or gait.quality_status == "insufficient_frames":
                        response_text = (
                            f"For Track #{target_tracker_id}, gait comparison could not be performed. "
                            f"Reason: Insufficient walking duration ({track.last_timestamp - track.first_timestamp:.1f}s observed; "
                            f"at least 2.0 seconds of continuous walking is required)."
                        )
                    elif gait.quality_status == "stationary_track":
                        response_text = f"For Track #{target_tracker_id}, the subject was predominantly stationary, so walking gait features could not be extracted."
                    else:
                        gait_data = json.loads(gait.sequence_data_json) if gait.sequence_data_json else {}
                        cadence = gait_data.get("stride_cadence", gait.stride_cadence or 0.0)
                        response_text = (
                            f"Track #{target_tracker_id} walking sequence spanned {gait.frame_count} frames "
                            f"({gait.duration_seconds:.1f}s). Estimated cadence: {cadence:.1f} steps/min. "
                            f"Note: Kinematic gait is decision support only and requires a reference walking clip for matching."
                        )
                        sources.append(ChatbotService._build_link_source(
                            title=f"Track #{target_tracker_id} Gait ({format_timestamp(track.first_timestamp)})",
                            timestamp_seconds=track.first_timestamp,
                            video_id=track.video_id,
                            tracker_id=target_tracker_id,
                            source_type="track",
                        ))
            else:
                tracks_with_gait = db.query(PersonTrack).join(GaitSequence).filter(
                    PersonTrack.investigation_id == investigation_id,
                    GaitSequence.quality_status == "valid_sequence",
                ).all()
                if tracks_with_gait:
                    track_ids_str = ", ".join(f"#{t.tracker_id}" for t in tracks_with_gait)
                    response_text = f"Valid walking gait sequences are available for {len(tracks_with_gait)} track(s): {track_ids_str}."
                else:
                    response_text = "No tracks currently have sufficient walking footage (>=2.0s continuous movement) for gait analysis."

        # 6. Camera query
        elif "camera" in q_lower:
            if target_tracker_id is not None:
                track = db.query(PersonTrack).filter(
                    PersonTrack.investigation_id == investigation_id,
                    PersonTrack.tracker_id == target_tracker_id,
                ).first()
                if track:
                    video = db.query(Video).filter(Video.id == track.video_id).first()
                    cam_name = video.camera.name if (video and video.camera) else "Default CCTV Camera"
                    response_text = (
                        f"Track #{target_tracker_id} was observed by camera '{cam_name}' "
                        f"from {format_timestamp(track.first_timestamp)} to {format_timestamp(track.last_timestamp)}."
                    )
                    sources.append(ChatbotService._build_link_source(
                        title=f"Camera '{cam_name}' — Last seen {format_timestamp(track.last_timestamp)}",
                        timestamp_seconds=track.last_timestamp,
                        video_id=track.video_id,
                        tracker_id=target_tracker_id,
                        source_type="camera",
                    ))
                else:
                    response_text = f"Track #{target_tracker_id} was not detected in this investigation."
            else:
                cameras = db.query(Camera).filter(Camera.investigation_id == investigation_id).all()
                if cameras:
                    cam_list = ", ".join(f"'{c.name}' ({c.location or 'Location not specified'})" for c in cameras)
                    response_text = f"This investigation includes {len(cameras)} registered camera(s): {cam_list}."
                else:
                    videos = db.query(Video).filter(Video.investigation_id == investigation_id).all()
                    response_text = f"This investigation includes {len(videos)} video source(s)."

        # 7. Events / timeline query
        elif any(w in q_lower for w in ["event", "occur", "activity", "timeline", "happened"]):
            query = db.query(ActivityEvent).filter(ActivityEvent.investigation_id == investigation_id)
            if target_time_seconds is not None:
                if "after" in q_lower:
                    query = query.filter(ActivityEvent.timestamp_seconds >= target_time_seconds)
                else:
                    query = query.filter(ActivityEvent.timestamp_seconds.between(target_time_seconds - 30, target_time_seconds + 30))

            events = query.order_by(ActivityEvent.timestamp_seconds).limit(10).all()
            if events:
                event_lines = []
                for ev in events:
                    try:
                        details = json.loads(ev.details_json) if ev.details_json else {}
                    except Exception:
                        details = {}
                    desc = details.get("description", ev.event_type.replace("_", " ").title())
                    ts_str = format_timestamp(ev.timestamp_seconds)
                    event_lines.append(f"• [{ts_str}] {desc} ({ev.method})")
                    sources.append(ChatbotService._build_link_source(
                        title=f"{ev.event_type.replace('_', ' ').title()} at {ts_str}",
                        timestamp_seconds=ev.timestamp_seconds,
                        video_id=ev.video_id,
                        tracker_id=details.get("tracker_id"),
                        source_type="event",
                    ))
                response_text = "Recorded activity events:\n" + "\n".join(event_lines)
            else:
                response_text = "No recorded activity events matched your specified timeframe or filters."

        # 8. Specific track query ("Where was track 12 seen?")
        elif target_tracker_id is not None:
            track = db.query(PersonTrack).filter(
                PersonTrack.investigation_id == investigation_id,
                PersonTrack.tracker_id == target_tracker_id,
            ).first()
            if not track:
                response_text = f"Track #{target_tracker_id} was not found in the processed footage for this investigation."
            else:
                obs_query = db.query(TrackObservation).filter(TrackObservation.track_id == track.id)
                if target_time_seconds is not None:
                    obs_query = obs_query.filter(TrackObservation.timestamp_seconds >= target_time_seconds)
                observations = obs_query.order_by(TrackObservation.timestamp_seconds).all()
                video = db.query(Video).filter(Video.id == track.video_id).first()
                cam_name = video.camera.name if (video and video.camera) else "Default CCTV Camera"

                if observations:
                    first_o, last_o = observations[0], observations[-1]
                    response_text = (
                        f"Track #{target_tracker_id} was observed by {cam_name} from "
                        f"{format_timestamp(first_o.timestamp_seconds)} (frame {first_o.frame_number}) "
                        f"to {format_timestamp(last_o.timestamp_seconds)} (frame {last_o.frame_number}), "
                        f"spanning {len(observations)} recorded detections."
                    )
                    sources.append(ChatbotService._build_link_source(
                        title=f"Track #{target_tracker_id} first seen at {format_timestamp(first_o.timestamp_seconds)}",
                        timestamp_seconds=first_o.timestamp_seconds,
                        video_id=track.video_id,
                        tracker_id=target_tracker_id,
                        source_type="observation",
                    ))
                    sources.append(ChatbotService._build_link_source(
                        title=f"Track #{target_tracker_id} last seen at {format_timestamp(last_o.timestamp_seconds)}",
                        timestamp_seconds=last_o.timestamp_seconds,
                        video_id=track.video_id,
                        tracker_id=target_tracker_id,
                        source_type="observation",
                    ))
                else:
                    response_text = (
                        f"Track #{target_tracker_id} was not observed after {format_timestamp(target_time_seconds or 0)}. "
                        f"Its recorded interval in {cam_name} is {format_timestamp(track.first_timestamp)}–{format_timestamp(track.last_timestamp)}."
                    )

        # 8.5 Specific clothing / color / appearance query ("how many times does black dress man appear", "who wore red hoodie")
        # MUST run BEFORE the generic summary/count fallback so we NEVER dump unrelated bystanders!
        elif asked_colors and not any(w in q_norm for w in ["change clothes", "changed clothes", "cloth change", "different color"]):
            tracks = db.query(PersonTrack).filter(
                PersonTrack.investigation_id == investigation_id
            ).order_by(PersonTrack.first_timestamp).all()

            if not tracks:
                response_text = "No person tracks have been processed for this investigation yet."
            else:
                matched_rows = []
                for trk in tracks:
                    score = 0.0
                    reason = ""
                    # 1) Check real visual crop with focused torso/lower/full HSV matcher
                    if trk.best_crop_path and os.path.exists(trk.best_crop_path):
                        crop_bgr = cv2.imread(trk.best_crop_path)
                        if crop_bgr is not None:
                            s_val, s_exp = clip_searcher.attribute_fallback_match(q_norm, crop_bgr)
                            score = s_val
                            reason = s_exp.replace("[Offline Color Heuristic]: ", "")

                    # 2) Also verify stored color labels if populated
                    up_col = (trk.dominant_upper_color or "").lower()
                    lo_col = (trk.dominant_lower_color or "").lower()
                    stored_hit = any(c in up_col or c in lo_col for c in asked_colors)
                    if stored_hit and score < 0.35:
                        score = 0.45
                        reason = f"Stored clothing color: upper={trk.dominant_upper_color}, lower={trk.dominant_lower_color}"

                    if score >= 0.35:
                        matched_rows.append((score, trk, reason))

                matched_rows.sort(key=lambda x: x[0], reverse=True)
                color_label = "/".join(asked_colors)

                if matched_rows:
                    lines = []
                    for score, trk, reason in matched_rows:
                        ts_in = format_timestamp(trk.first_timestamp)
                        ts_out = format_timestamp(trk.last_timestamp)
                        dur = max(0.0, float(trk.last_timestamp - trk.first_timestamp))
                        lines.append(
                            f"• Track #{trk.tracker_id} — appeared {ts_in} to {ts_out} ({dur:.1f}s) "
                            f"[{int(round(score * 100))}% color match — {reason}]"
                        )
                        sources.append(ChatbotService._build_link_source(
                            title=f"Track #{trk.tracker_id} ({ts_in}–{ts_out})",
                            timestamp_seconds=trk.first_timestamp,
                            video_id=trk.video_id,
                            tracker_id=trk.tracker_id,
                            source_type="color_match",
                        ))
                    response_text = (
                        f"Found {len(matched_rows)} matching appearance(s) for '{color_label}' clothing "
                        f"(showing only matching person(s), not all tracks):\n"
                        + "\n".join(lines)
                        + "\n\nNote: Visual color matching is decision support only — verify in the side video player."
                    )
                else:
                    response_text = (
                        f"No person matching '{color_label}' clothing was found in the stored footage "
                        f"({len(tracks)} tracked person(s) checked). Try adjusting wording or checking Suspect Search."
                    )

        # 8.6 Specific "suspect" appearance / timestamps query (never dump unrelated people!)
        elif "suspect" in q_norm and not any(w in q_norm for w in ["meet", "met", "interact", "summary"]):
            s_ids = [s.id for s in db.query(SuspectSearch).filter(SuspectSearch.investigation_id == investigation_id).all()]
            matched_cands = []
            if s_ids:
                confirmed = db.query(SuspectCandidate).filter(
                    SuspectCandidate.search_id.in_(s_ids),
                    SuspectCandidate.review_status == "confirmed_match",
                ).order_by(SuspectCandidate.total_score.desc()).all()
                matched_cands = confirmed if confirmed else db.query(SuspectCandidate).filter(
                    SuspectCandidate.search_id.in_(s_ids)
                ).order_by(SuspectCandidate.total_score.desc()).limit(2).all()

            if matched_cands:
                lines = []
                for c in matched_cands:
                    trk = c.track
                    if not trk:
                        continue
                    ts_in = format_timestamp(trk.first_timestamp)
                    ts_out = format_timestamp(trk.last_timestamp)
                    dur = max(0.0, float(trk.last_timestamp - trk.first_timestamp))
                    status = "confirmed match" if c.review_status == "confirmed_match" else "top candidate lead"
                    lines.append(
                        f"• Track #{trk.tracker_id} ({status}, {c.confidence_label or f'{round(c.total_score*100)}% match'}) — "
                        f"entered {ts_in}, exited {ts_out} ({dur:.1f}s)"
                    )
                    sources.append(ChatbotService._build_link_source(
                        title=f"Suspect Track #{trk.tracker_id} ({ts_in})",
                        timestamp_seconds=trk.first_timestamp,
                        video_id=trk.video_id,
                        tracker_id=trk.tracker_id,
                        source_type="suspect",
                    ))
                response_text = (
                    f"Matched suspect record(s) only ({len(lines)} track(s)):\n"
                    + "\n".join(lines)
                )
            else:
                response_text = (
                    "No suspect match is currently stored for this case. "
                    "Run a photo or text description search in Suspect Search first."
                )

        # 9. Summary / count questions (strictly general overview when no specific person/color asked)
        elif any(w in q_norm for w in ["summary", "overview", "how many", "count", "total", "list tracks", "who entered"]) and not has_garment_or_color:
            inv = db.query(Investigation).filter(Investigation.id == investigation_id).first()
            videos = db.query(Video).filter(Video.investigation_id == investigation_id).all()
            tracks = db.query(PersonTrack).filter(PersonTrack.investigation_id == investigation_id).order_by(PersonTrack.first_timestamp).all()
            events = db.query(ActivityEvent).filter(ActivityEvent.investigation_id == investigation_id).all()

            response_text = (
                f"Investigation '{inv.title if inv else 'Current'}' Stored Data Summary:\n"
                f"• {len(videos)} video source(s) ({sum(1 for v in videos if v.status == 'processed')} processed)\n"
                f"• {len(tracks)} person track(s) tracked via ByteTrack\n"
                f"• {len(events)} cataloged activity event(s)\n"
            )
            for trk in tracks[:6]:
                sources.append(ChatbotService._build_link_source(
                    title=f"Track #{trk.tracker_id} ({format_timestamp(trk.first_timestamp)})",
                    timestamp_seconds=trk.first_timestamp,
                    video_id=trk.video_id,
                    tracker_id=trk.tracker_id,
                    source_type="track",
                ))

        # 10. Garment-only query without color
        elif has_garment_or_color:
            tracks = db.query(PersonTrack).filter(PersonTrack.investigation_id == investigation_id).all()
            if tracks:
                response_text = (
                    f"Please specify a color (e.g., black, white, red, blue) to filter matching people in this case, "
                    f"or open Suspect Search to run a full visual text search across {len(tracks)} tracked person(s)."
                )
            else:
                response_text = "No person tracks have been extracted yet. Upload and process video footage first."

        # 11. Honest abstention fallback for anything not answerable from stored DB
        else:
            response_text = (
                "The stored footage data cannot directly answer this question. "
                "Try asking one of the grounded queries backed by the investigation database:\n"
                "- 'Who stayed longest near the bench?'\n"
                "- 'Who entered between 00:00 and 00:10?'\n"
                "- 'Did the suspect meet anyone?'\n"
                "- 'Where was track 1 seen?'\n"
                "- 'Did anyone change clothes?'\n"
                "- 'Give me a summary of this investigation'"
            )

        final_content = fallback_notice + response_text

        user_msg = ChatbotMessage(
            conversation_id=conversation_id,
            sender="user",
            content=question,
            sources_json="[]",
        )
        assistant_msg = ChatbotMessage(
            conversation_id=conversation_id,
            sender="assistant",
            content=final_content,
            sources_json=json.dumps(sources),
        )
        db.add(user_msg)
        db.add(assistant_msg)
        db.commit()

        return {
            "conversation_id": conversation_id,
            "message_id": assistant_msg.id,
            "content": final_content,
            "sources": sources,
        }


chatbot_service = ChatbotService()
