from fastapi import APIRouter
from app.api.v1.endpoints import (
    auth,
    investigations,
    videos,
    jobs,
    tracks,
    search,
    timeline,
    chat,
    reports,
    system,
    analytics,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(investigations.router, prefix="/investigations", tags=["Investigations"])
api_router.include_router(videos.router, prefix="/videos", tags=["Videos"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["Processing Jobs"])
api_router.include_router(tracks.router, prefix="/tracks", tags=["Person Tracks"])
api_router.include_router(search.router, prefix="/search", tags=["Suspect Search"])
api_router.include_router(timeline.router, prefix="/events", tags=["Activity Timeline & Evidence"])
api_router.include_router(chat.router, prefix="/chat", tags=["AI Investigation Chatbot"])
api_router.include_router(reports.router, prefix="/reports", tags=["Reports"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["Analytics, Zones & Heatmaps"])
api_router.include_router(system.router, prefix="/system", tags=["System & Dashboard"])
