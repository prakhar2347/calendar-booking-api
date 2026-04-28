"""Google Calendar service for authentication and event management."""
import os
import json
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from pathlib import Path

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.config import GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]

# Store tokens in a simple JSON file
TOKEN_FILE = Path("data/tokens.json")


class CalendarService:
    def __init__(self):
        self.creds: Optional[Credentials] = None
        self.flow: Optional[Flow] = None
        self._ensure_data_dir()

    def _ensure_data_dir(self):
        """Create data directory if it doesn't exist."""
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)

    def get_authorization_url(self) -> str:
        """Generate OAuth authorization URL."""
        self.flow = Flow.from_client_config(
            client_config={
                "web": {
                    "client_id": GOOGLE_CLIENT_ID,
                    "client_secret": GOOGLE_CLIENT_SECRET,
                    "redirect_uris": [GOOGLE_REDIRECT_URI],
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            },
            scopes=SCOPES,
        )
        self.flow.redirect_uri = GOOGLE_REDIRECT_URI
        authorization_url, _ = self.flow.authorization_url(
            access_type="offline",
            prompt="consent",
            include_granted_scopes="true",
        )
        return authorization_url

    def exchange_code(self, code: str) -> bool:
        """Exchange authorization code for tokens."""
        if not self.flow:
            return False
        try:
            self.flow.fetch_token(code=code)
            self.creds = self.flow.credentials
            self._save_credentials()
            return True
        except Exception as e:
            print(f"Error exchanging code: {e}")
            return False

    def _save_credentials(self):
        """Save credentials to file."""
        if self.creds:
            token_data = {
                "token": self.creds.token,
                "refresh_token": self.creds.refresh_token,
                "token_uri": self.creds.token_uri,
                "client_id": self.creds.client_id,
                "client_secret": self.creds.client_secret,
                "scopes": list(self.creds.scopes),
            }
            with open(TOKEN_FILE, "w") as f:
                json.dump(token_data, f)

    def load_credentials(self) -> bool:
        """Load credentials from file."""
        if TOKEN_FILE.exists():
            try:
                with open(TOKEN_FILE, "r") as f:
                    token_data = json.load(f)
                self.creds = Credentials.from_authorized_user_info(
                    info=token_data, scopes=SCOPES
                )
                return True
            except Exception as e:
                print(f"Error loading credentials: {e}")
                return False
        return False

    def is_authenticated(self) -> bool:
        """Check if we have valid credentials."""
        if not self.creds:
            return self.load_credentials()
        return self.creds.valid

    def get_service(self):
        """Build Google Calendar service."""
        if not self.is_authenticated():
            return None
        return build("calendar", "v3", credentials=self.creds)

    def create_event(
        self,
        summary: str,
        description: str,
        start_time: datetime,
        end_time: datetime,
        attendees: Optional[List[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Create a calendar event."""
        service = self.get_service()
        if not service:
            return None

        event = {
            "summary": summary,
            "description": description,
            "start": {
                "dateTime": start_time.isoformat(),
                "timeZone": "UTC",
            },
            "end": {
                "dateTime": end_time.isoformat(),
                "timeZone": "UTC",
            },
        }

        if attendees:
            event["attendees"] = [{"email": email} for email in attendees]

        try:
            event = service.events().insert(calendarId="primary", body=event).execute()
            return event
        except HttpError as e:
            print(f"Error creating event: {e}")
            return None

    def list_events(
        self, max_results: int = 10, time_min: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """List upcoming events."""
        service = self.get_service()
        if not service:
            return []

        if not time_min:
            time_min = datetime.utcnow()

        try:
            events_result = (
                service.events()
                .list(
                    calendarId="primary",
                    timeMin=time_min.isoformat(),
                    maxResults=max_results,
                    singleEvents=True,
                    orderBy="startTime",
                )
                .execute()
            )
            return events_result.get("items", [])
        except HttpError as e:
            print(f"Error listing events: {e}")
            return []

    def delete_event(self, event_id: str) -> bool:
        """Delete an event."""
        service = self.get_service()
        if not service:
            return False

        try:
            service.events().delete(calendarId="primary", eventId=event_id).execute()
            return True
        except HttpError as e:
            print(f"Error deleting event: {e}")
            return False


# Global service instance
calendar_service = CalendarService()