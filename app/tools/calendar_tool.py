import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import List, Optional
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/calendar.events']
# סימון שמוצמד לכל אירוע שהבוט יוצר, כדי שאפשר יהיה לזהות אותו אחר כך
BOT_MARK = {'created_by': 'ai-assistant-bot'}


def _service():
    creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    return build('calendar', 'v3', credentials=creds)


def create_calendar_event(
        title: str,
        start_time: str,
        end_time: str,
        location: Optional[str] = None,
        description: Optional[str] = None,
        attendees_emails: Optional[List[str]] = None,
        reminder_minutes: Optional[int] = None
) -> dict:
    token_path = 'token.json'
    if not os.path.exists(token_path):
        return {"status": "error", "message": "token.json not found."}

    try:
        service = _service()

        event_body = {
            'summary': title,
            'start': {'dateTime': start_time, 'timeZone': 'Asia/Jerusalem'},
            'end': {'dateTime': end_time, 'timeZone': 'Asia/Jerusalem'},
            'extendedProperties': {'private': BOT_MARK},
        }

        if location:
            event_body['location'] = location
        if description:
            event_body['description'] = description
        if attendees_emails:
            event_body['attendees'] = [{'email': email} for email in attendees_emails]
        if reminder_minutes is not None:
            event_body['reminders'] = {
                'useDefault': False,
                'overrides': [{'method': 'popup', 'minutes': reminder_minutes}]
            }

        event_result = service.events().insert(calendarId='primary', body=event_body).execute()

        return {
            "status": "success",
            "message": f"Event '{title}' created successfully!",
            "link": event_result.get('htmlLink')
        }

    except Exception as e:
        return {"status": "error", "message": str(e)}


def list_calendar_events(start_date: str, end_date: Optional[str] = None, only_created_by_bot: bool = False) -> dict:
    """
    מציג אירועים מהיומן בטווח תאריכים (קריאה בלבד).
    start_date: תאריך התחלה בפורמט YYYY-MM-DD.
    end_date: תאריך סיום (כולל) בפורמט YYYY-MM-DD. אם לא צוין - יום אחד בלבד.
    only_created_by_bot: True כדי להציג רק אירועים שהבוט יצר.
    """
    if not os.path.exists('token.json'):
        return {"status": "error", "message": "token.json not found."}
    try:
        israel = ZoneInfo("Asia/Jerusalem")
        start = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=israel)
        end = datetime.strptime(end_date, "%Y-%m-%d").replace(tzinfo=israel) if end_date else start
    except ValueError:
        return {"status": "error", "message": "Dates must be in YYYY-MM-DD format."}
    if (end - start).days > 62:
        return {"status": "error", "message": "Range is too long, use up to two months."}

    params = {
        'calendarId': 'primary',
        'timeMin': start.isoformat(),
        'timeMax': (end + timedelta(days=1)).isoformat(),
        'timeZone': 'Asia/Jerusalem',
        'singleEvents': True,
        'orderBy': 'startTime',
        'maxResults': 100,
    }
    if only_created_by_bot:
        params['privateExtendedProperty'] = [f"{k}={v}" for k, v in BOT_MARK.items()]

    try:
        items = _service().events().list(**params).execute().get('items', [])
    except Exception as e:
        return {"status": "error", "message": str(e)}

    events = []
    for item in items:
        start_info, end_info = item.get('start', {}), item.get('end', {})
        events.append({
            "title": item.get('summary', '(ללא כותרת)'),
            "start": start_info.get('dateTime') or start_info.get('date'),
            "end": end_info.get('dateTime') or end_info.get('date'),
            "location": item.get('location'),
            "created_by_bot": item.get('extendedProperties', {}).get('private', {}).get('created_by') == BOT_MARK['created_by'],
            "created_at": item.get('created'),
        })
    return {"status": "success", "count": len(events), "events": events}
