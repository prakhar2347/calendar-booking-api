"""LangChain/LangGraph agent for calendar event scheduling."""
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from typing import TypedDict

from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode

from app.services.calendar import calendar_service


# Define the state for the agent
class SchedulingState(TypedDict):
    """State for the scheduling conversation."""
    user_message: str
    event_details: Dict[str, Any]
    needs_more_info: bool
    missing_fields: List[str]
    messages: List[Dict[str, str]]
    final_event: Optional[Dict[str, Any]]


# Initialize the LLM with Gemini
llm = ChatGoogleGenerativeAI(model="gemini-2.0-flash", temperature=0.7)


# Tool to check calendar availability
def check_availability(start_date: str, end_date: str) -> str:
    """Check calendar availability for given date range."""
    events = calendar_service.list_events(
        max_results=20,
        time_min=datetime.fromisoformat(start_date) if start_date else datetime.utcnow(),
    )
    
    if not events:
        return "No events found. The calendar is free."
    
    event_list = []
    for event in events:
        start = event.get("start", {}).get("dateTime", event.get("start", {}).get("date"))
        end = event.get("end", {}).get("dateTime", event.get("end", {}).get("date"))
        event_list.append(f"- {event.get('summary')}: {start} to {end}")
    
    return "Upcoming events:\n" + "\n".join(event_list)


# Tool to create a calendar event
def create_calendar_event(
    summary: str,
    description: str,
    start_time: str,
    end_time: str,
    attendees: Optional[List[str]] = None,
) -> str:
    """Create a calendar event."""
    start_dt = datetime.fromisoformat(start_time)
    end_dt = datetime.fromisoformat(end_time)
    
    event = calendar_service.create_event(
        summary=summary,
        description=description,
        start_time=start_dt,
        end_time=end_dt,
        attendees=attendees,
    )
    
    if event:
        return f"Event created successfully! Event ID: {event.get('id')}"
    return "Failed to create event. Please check authentication."


# Tool to list upcoming events
def list_upcoming_events(max_results: int = 10) -> str:
    """List upcoming calendar events."""
    events = calendar_service.list_events(max_results=max_results)
    
    if not events:
        return "No upcoming events."
    
    event_list = []
    for event in events:
        start = event.get("start", {}).get("dateTime", event.get("start", {}).get("date"))
        event_list.append(f"- {event.get('summary')} at {start}")
    
    return "Upcoming events:\n" + "\n".join(event_list)


# Define tools for the agent
tools = [
    {
        "type": "function",
        "function": {
            "name": "check_availability",
            "description": "Check calendar availability for a given date range",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_date": {"type": "string", "description": "Start date in ISO format"},
                    "end_date": {"type": "string", "description": "End date in ISO format"},
                },
                "required": ["start_date", "end_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_calendar_event",
            "description": "Create a new calendar event",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string", "description": "Event title/summary"},
                    "description": {"type": "string", "description": "Event description"},
                    "start_time": {"type": "string", "description": "Start time in ISO format"},
                    "end_time": {"type": "string", "description": "End time in ISO format"},
                    "attendees": {"type": "array", "items": {"type": "string"}, "description": "List of attendee email addresses"},
                },
                "required": ["summary", "description", "start_time", "end_time"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_upcoming_events",
            "description": "List upcoming calendar events",
            "parameters": {
                "type": "object",
                "properties": {
                    "max_results": {"type": "integer", "description": "Maximum number of events to return"},
                },
            },
        },
    },
]

# Bind tools to LLM
llm_with_tools = llm.bind_tools(tools)


# Node functions for the graph
def extract_info_node(state: SchedulingState) -> SchedulingState:
    """Extract event information from user message."""
    user_message = state["user_message"]
    event_details = state.get("event_details", {})
    messages = state.get("messages", [])
    
    # Add user message to conversation
    messages.append({"role": "user", "content": user_message})
    
    # Use LLM to extract information
    extraction_prompt = f"""Extract calendar event details from this message: "{user_message}"
    
Current known details: {event_details}
    
Extract the following information if provided:
- summary/title: What is the event about?
- description: Additional details about the event
- start_time: When does it start? (ISO format)
- end_time: When does it end? (ISO format)
- attendees: List of email addresses for attendees
    
Respond with JSON containing any fields you can extract. If a field is not mentioned, don't include it."""
    
    response = llm_with_tools.invoke(extraction_prompt)
    
    # Parse the response and update event_details
    try:
        import json
        # Try to extract JSON from response
        content = response.content
        if "{" in content and "}" in content:
            start = content.find("{")
            end = content.rfind("}") + 1
            extracted = json.loads(content[start:end])
            event_details.update(extracted)
    except:
        pass
    
    # Determine what fields are still needed
    required_fields = ["summary", "start_time", "end_time"]
    missing_fields = [f for f in required_fields if f not in event_details or not event_details[f]]
    
    return {
        **state,
        "event_details": event_details,
        "missing_fields": missing_fields,
        "needs_more_info": len(missing_fields) > 0,
        "messages": messages,
    }


def ask_questions_node(state: SchedulingState) -> SchedulingState:
    """Ask follow-up questions to get missing information."""
    missing_fields = state.get("missing_fields", [])
    messages = state.get("messages", [])
    
    questions = []
    if "summary" in missing_fields:
        questions.append("What is the title or subject of the event?")
    if "start_time" in missing_fields:
        questions.append("When should the event start? (e.g., 'next Monday at 2pm' or '2024-06-15T14:00:00')")
    if "end_time" in missing_fields:
        questions.append("When should the event end?")
    
    question_text = " ".join(questions)
    
    messages.append({
        "role": "assistant", 
        "content": f"To schedule this event, I need a few more details: {question_text}"
    })
    
    return {**state, "messages": messages}


def create_event_node(state: SchedulingState) -> SchedulingState:
    """Create the calendar event."""
    event_details = state.get("event_details", {})
    messages = state.get("messages", [])
    
    summary = event_details.get("summary", "Untitled Event")
    description = event_details.get("description", "")
    start_time = event_details.get("start_time")
    end_time = event_details.get("end_time")
    attendees = event_details.get("attendees", [])
    
    # Call the create_calendar_event tool
    result = create_calendar_event(
        summary=summary,
        description=description,
        start_time=start_time,
        end_time=end_time,
        attendees=attendees if attendees else None,
    )
    
    messages.append({"role": "assistant", "content": result})
    
    return {
        **state,
        "messages": messages,
        "final_event": event_details,
    }


def should_continue(state: SchedulingState) -> str:
    """Determine if we need more information or can create the event."""
    if state.get("needs_more_info"):
        return "ask_questions"
    return "create_event"


# Build the state graph
def create_scheduling_graph() -> StateGraph:
    """Create the LangGraph scheduling workflow."""
    graph = StateGraph(SchedulingState)
    
    # Add nodes
    graph.add_node("extract", extract_info_node)
    graph.add_node("ask_questions", ask_questions_node)
    graph.add_node("create_event", create_event_node)
    
    # Set entry point
    graph.set_entry_point("extract")
    
    # Add conditional edges
    graph.add_conditional_edges(
        "extract",
        should_continue,
        {
            "ask_questions": "ask_questions",
            "create_event": "create_event",
        },
    )
    
    # After asking questions, go back to extract to process the answer
    graph.add_edge("ask_questions", "extract")
    
    # After creating event, end
    graph.add_edge("create_event", END)
    
    return graph


# Create the compiled graph
scheduling_graph = create_scheduling_graph().compile()


# Function to run the scheduling agent
async def run_scheduling_agent(user_message: str, conversation_history: List[Dict[str, str]] = None) -> Dict[str, Any]:
    """Run the scheduling agent with a user message."""
    
    initial_state = {
        "user_message": user_message,
        "event_details": {},
        "needs_more_info": True,
        "missing_fields": ["summary", "start_time", "end_time"],
        "messages": conversation_history or [],
        "final_event": None,
    }
    
    # Run the graph
    result = await scheduling_graph.ainvoke(initial_state)
    
    return {
        "messages": result.get("messages", []),
        "event_details": result.get("event_details", {}),
        "needs_more_info": result.get("needs_more_info", False),
        "missing_fields": result.get("missing_fields", []),
    }