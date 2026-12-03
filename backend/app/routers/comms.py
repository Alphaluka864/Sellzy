from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import current_user, iso, support_user
from ..models import Conversation, ConvMessage, Notification

router = APIRouter(dependencies=[Depends(current_user)])

def conv_row(c: Conversation):
    last = c.messages[-1] if c.messages else None
    return {"id": c.id, "name": c.name, "subject": c.subject, "preview": last.body[:120] if last else "", "updated_at": iso(last.created_at) if last else None, "unread": c.unread}

@router.get("/inbox/conversations")
def conversations(search: str = "", db: Session = Depends(get_db)):
    s = select(Conversation)
    if search.strip(): s = s.where(or_(Conversation.name.ilike(f"%{search.strip()}%"), Conversation.subject.ilike(f"%{search.strip()}%")))
    rows = [conv_row(c) for c in db.scalars(s)]
    return sorted(rows, key=lambda r: r["updated_at"] or "", reverse=True)[:100]

@router.get("/inbox/conversations/{cid}")
def thread(cid: int, db: Session = Depends(get_db)):
    c = db.get(Conversation, cid)
    if not c: raise HTTPException(404, "Conversation not found")
    if c.unread: c.unread = False; db.commit()  # opening a conversation marks it read
    return {"id": c.id, "name": c.name, "subject": c.subject, "messages": [{"id": m.id, "from": m.sender, "body": m.body, "created_at": iso(m.created_at)} for m in c.messages]}

class Reply(BaseModel):
    body: str = Field(min_length=1, max_length=5000)

@router.post("/inbox/conversations/{cid}/messages", status_code=201)
def reply(cid: int, body: Reply, _=Depends(support_user), db: Session = Depends(get_db)):
    c = db.get(Conversation, cid)
    if not c: raise HTTPException(404, "Conversation not found")
    m = ConvMessage(conversation_id=cid, sender="me", body=body.body.strip()); db.add(m); db.commit()
    return {"id": m.id, "from": "me", "body": m.body, "created_at": iso(m.created_at)}

# ---- top-bar feeds ----
@router.get("/messages")
def message_feed(limit: int = Query(5, ge=1, le=50), db: Session = Depends(get_db)):
    unread = db.scalars(select(Conversation).where(Conversation.unread)).all()
    items = sorted(({"id": c.id, "title": f"New message from {c.name}", "body": c.messages[-1].body[:100] if c.messages else "", "created_at": iso(c.messages[-1].created_at) if c.messages else None} for c in unread), key=lambda i: i["created_at"] or "", reverse=True)
    return {"unread": len(unread), "items": items[:limit]}

@router.post("/messages/read-all", status_code=204)
def read_all_messages(db: Session = Depends(get_db)):
    db.execute(update(Conversation).values(unread=False)); db.commit()

@router.get("/notifications")
def notification_feed(limit: int = Query(5, ge=1, le=50), db: Session = Depends(get_db)):
    unread = db.scalar(select(func.count(Notification.id)).where(~Notification.read)) or 0
    rows = db.scalars(select(Notification).order_by(Notification.id.desc()).limit(limit))
    return {"unread": unread, "items": [{"id": n.id, "title": n.title, "body": n.body, "created_at": iso(n.created_at), "read": n.read} for n in rows]}

@router.post("/notifications/read-all", status_code=204)
def read_all_notifications(db: Session = Depends(get_db)):
    db.execute(update(Notification).values(read=True)); db.commit()
