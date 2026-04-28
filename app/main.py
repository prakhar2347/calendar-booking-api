"""FastAPI application for calendar booking with LangChain agent."""
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.agents.scheduler import run_scheduling_agent
from app.services.calendar import calendar_service

app = FastAPI(title="Calendar Booking API", description="AI-powered calendar scheduling")

templates = Jinja2Templates(directory="app/templates")

# Store conversation history in memory
conversations: Dict[str, List[Dict[str, str]]] = {}


class ScheduleRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None


class ScheduleResponse(BaseModel):
    conversation_id: str
    response: str
    needs_more_info: bool
    missing_fields: List[str]
    event_details: Dict


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """Web interface for scheduling."""
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/auth")
async def auth():
    """Start Google OAuth flow."""
    if not calendar_service.is_authenticated():
        auth_url = calendar_service.get_authorization_url()
        return JSONResponse({"authorization_url": auth_url})
    return JSONResponse({"status": "already_authenticated"})


@app.get("/auth/callback")
async def auth_callback(code: str):
    """Handle OAuth callback."""
    success = calendar_service.exchange_code(code)
    if success:
        return JSONResponse({"status": "authenticated"})
    raise HTTPException(status_code=400, detail="Authentication failed")


@app.get("/auth/status")
async def auth_status():
    """Check authentication status."""
    is_auth = calendar_service.is_authenticated()
    return JSONResponse({"authenticated": is_auth})


@app.post("/api/schedule", response_model=ScheduleResponse)
async def schedule_event(request: ScheduleRequest):
    """Schedule an event using the AI agent."""
    
    # Get or create conversation ID
    conversation_id = request.conversation_id or str(uuid.uuid4())
    
    # Get conversation history
    history = conversations.get(conversation_id, [])
    
    # Run the scheduling agent
    result = await run_scheduling_agent(request.message, history)
    
    # Get the last assistant message
    messages = result.get("messages", [])
    assistant_messages = [m for m in messages if m.get("role") == "assistant"]
    response_text = assistant_messages[-1]["content"] if assistant_messages else "Processing your request..."
    
    # Update conversation history
    history.append({"role": "user", "content": request.message})
    history.extend([m for m in messages if m.get("role") == "assistant"])
    conversations[conversation_id] = history
    
    return ScheduleResponse(
        conversation_id=conversation_id,
        response=response_text,
        needs_more_info=result.get("needs_more_info", False),
        missing_fields=result.get("missing_fields", []),
        event_details=result.get("event_details", {}),
    )


@app.get("/api/events")
async def list_events(max_results: int = 10):
    """List upcoming calendar events."""
    if not calendar_service.is_authenticated():
        raise HTTPException(status_code=401, detail="Not authenticated with Google Calendar")
    
    events = calendar_service.list_events(max_results=max_results)
    return JSONResponse({"events": events})


@app.delete("/api/events/{event_id}")
async def delete_event(event_id: str):
    """Delete a calendar event."""
    if not calendar_service.is_authenticated():
        raise HTTPException(status_code=401, detail="Not authenticated with Google Calendar")
    
    success = calendar_service.delete_event(event_id)
    if success:
        return JSONResponse({"status": "deleted", "event_id": event_id})
    raise HTTPException(status_code=404, detail="Event not found")


@app.get("/api/conversation/{conversation_id}")
async def get_conversation(conversation_id: str):
    """Get conversation history."""
    history = conversations.get(conversation_id, [])
    return JSONResponse({"conversation_id": conversation_id, "messages": history})