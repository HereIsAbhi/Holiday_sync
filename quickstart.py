from __future__ import print_function
import os.path
from datetime import datetime, timedelta, timezone
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

# -----------------------------
# 1️⃣ Scopes
# -----------------------------
SCOPES = [
    'https://www.googleapis.com/auth/calendar',
    'https://www.googleapis.com/auth/spreadsheets.readonly'
]

# -----------------------------
# 2️⃣ Authenticate Google APIs
# -----------------------------
def authenticate_google():
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    return creds

creds = authenticate_google()
calendar_service = build('calendar', 'v3', credentials=creds)
sheets_service = build('sheets', 'v4', credentials=creds)

# -----------------------------
# 3️⃣ Fetch holidays from Google Sheet
# -----------------------------
def fetch_holidays_from_sheet(spreadsheet_id, tab_name):
    range_name = f"{tab_name}!B:O"  # columns B to O
    result = sheets_service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range=range_name
    ).execute()
    values = result.get('values', [])
    holidays = []

    if not values:
        print("⚠️ No data found in the sheet.")
        return holidays

    print(f"Debug: First 5 rows: {values[:5]}")  # debug

    for row in values[2:]:  # skip empty + header
        if not row or len(row) < 14:
            continue
        name = row[0]       # Event Name
        date = row[1]       # Date
        india_us_flag = row[13]  # India-US column
        if str(india_us_flag).strip().upper() in ["TRUE", "YES"]:
            holidays.append({"date": date, "name": name})

    return holidays

# -----------------------------
# 4️⃣ Configure spreadsheet
# -----------------------------
spreadsheet_id = "1S6hRcOQe1gUdcR0GOGlPemOtl1t8KvEC6rDHg8C6fw0"
tab_name = "Sheet1"  # <-- replace with exact tab name
holidays = fetch_holidays_from_sheet(spreadsheet_id, tab_name)

# -----------------------------
# 5️⃣ Insert/update timed events into Calendar
# -----------------------------
if not holidays:
    print("⚠️ No India-US holidays found to sync.")
else:
    for h in holidays:
        # Convert sheet date to datetime
        start_date = datetime.strptime(h["date"], "%d-%b-%Y")

        # Clean up old events with previous timing (5:30 AM to 2:30 PM)
        old_start_datetime = start_date.replace(hour=5, minute=30)
        old_end_datetime = start_date.replace(hour=14, minute=30)
        old_start_utc = old_start_datetime.astimezone(timezone.utc)
        old_end_utc = old_end_datetime.astimezone(timezone.utc)
        old_events = calendar_service.events().list(
            calendarId='primary',
            timeMin=old_start_utc.isoformat(),
            timeMax=old_end_utc.isoformat(),
            singleEvents=True
        ).execute()
        for event in old_events.get('items', []):
            calendar_service.events().delete(calendarId='primary', eventId=event['id']).execute()
            print(f"🗑️ Deleted old event for {h['date']} (5:30 AM to 2:30 PM)")
# ... Clean up old events with previous timing (5:30 AM to 2:30 PM)
        start_datetime = start_date.replace(hour=17, minute=30)
        # End time is 2:30 AM next day
        end_datetime = (start_date + timedelta(days=1)).replace(hour=2, minute=30)

        # Convert to UTC for timeMin/timeMax
        start_utc = start_datetime.astimezone(timezone.utc)
        end_utc = end_datetime.astimezone(timezone.utc)

        # Check if an event already exists for this date/time
        existing_events = calendar_service.events().list(
            calendarId='primary',
            timeMin=start_utc.isoformat(),
            timeMax=end_utc.isoformat(),
            singleEvents=True
        ).execute()

        event_body = {
            "summary": "No meeting please — It's a holiday!",
            "start": {"dateTime": start_datetime.isoformat(), "timeZone": "Asia/Kolkata"},
            "end": {"dateTime": end_datetime.isoformat(), "timeZone": "Asia/Kolkata"},
            "colorId": "11"  # Red
        }

        if existing_events['items']:
            # Update the first existing event
            event_id = existing_events['items'][0]['id']
            calendar_service.events().update(
                calendarId='primary',
                eventId=event_id,
                body=event_body
            ).execute()
            print(f"🔄 Updated event for {h['date']}")
        else:
            # Create new event
            calendar_service.events().insert(calendarId='primary', body=event_body).execute()
            print(f"✅ Created event for {h['date']}")

    print(f"🎉 Synced {len(holidays)} India-US holidays to Google Calendar!")
