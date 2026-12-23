import json
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.entities import ChatbotConversation, ChatbotMessage, User
from app.schemas.all_schemas import ChatQueryRequest, ChatMessageResponse, ChatConversationResponse
from app.services.chatbot_service import chatbot_service
from app.api.deps import get_current_user

router = APIRouter()

@router.post("/query")
def ask_chatbot(
    investigation_id: str = Body(..., embed=True),
    question: str = Body(..., embed=True),
    conversation_id: Optional[str] = Body(None, embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if not question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    result = chatbot_service.answer_investigation_query(
        db=db,
        investigation_id=investigation_id,
        user_id=current_user.id,
        question=question,
        conversation_id=conversation_id
    )
    return result

@router.get("/history")
def get_chat_history(
    investigation_id: str = Query(...),
    conversation_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(ChatbotConversation).filter(ChatbotConversation.investigation_id == investigation_id)
    if conversation_id:
        conv = query.filter(ChatbotConversation.id == conversation_id).first()
    else:
        conv = query.order_by(ChatbotConversation.created_at.desc()).first()

    if not conv:
        return {"conversation_id": None, "messages": []}

    msgs = db.query(ChatbotMessage).filter(ChatbotMessage.conversation_id == conv.id).order_by(ChatbotMessage.created_at.asc()).all()
    message_list = []
    for m in msgs:
        sources = json.loads(m.sources_json) if m.sources_json else []
        message_list.append({
            "id": m.id,
            "sender": m.sender,
            "content": m.content,
            "sources": sources,
            "created_at": m.created_at
        })

    return {
        "conversation_id": conv.id,
        "title": conv.title,
        "messages": message_list
    }
