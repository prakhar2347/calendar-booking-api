# Calendar Booking API

FastAPI application with a LangChain/LangGraph agent for Google Calendar event scheduling.

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Set up environment variables in `.env`:
```
GOOGLE_CLIENT_ID=your_client_id
GOOGLE_CLIENT_SECRET=your_client_secret
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/callback
GOOGLE_API_KEY=your_google_api_key
```

3. Run the application:
```bash
uvicorn main:app --reload
```

## API Endpoints

- `POST /api/schedule` - Start scheduling conversation
- `GET /api/events` - List upcoming events
- `DELETE /api/events/{event_id}` - Delete an event
- `GET /` - Web interface for scheduling

## Google Calendar Setup

1. Go to Google Cloud Console
2. Create a project and enable Google Calendar API
3. Create OAuth 2.0 credentials
4. Add authorized redirect URIs