"""Validation of server-owned observations; never convert raw sensor % to VWC."""
import math
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo

def age_seconds(timestamp,now):
    if not isinstance(timestamp,datetime):return None
    if timestamp.tzinfo is None:timestamp=timestamp.replace(tzinfo=timezone.utc)
    return (now-timestamp).total_seconds()

def fresh_vwc(value,timestamp,metadata,now,max_age):
    age=age_seconds(timestamp,now)
    calibration=(metadata or {}).get('soil_moisture_calibration') or {}
    if calibration.get('quantity')!='VWC_PERCENT' or calibration.get('verified') is not True:return None
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<=value<=100:return None
    if age is None or not 0<=age<=max_age:return None
    return value

def forecast_calendar_rain(data,fetched_at,latitude,longitude,now,max_age):
    """Two complete daily model totals: today's and tomorrow's local calendar day.

    This is intentionally NOT described as a rolling future 48-hour observation.
    """
    age=age_seconds(fetched_at,now)
    if age is None or not 0<=age<=max_age:return None
    provenance=data.get('request_provenance') or data.get('provenance') or {}
    params=provenance.get('parameters') or {}
    if latitude is None or longitude is None:return None
    try:
        if abs(float(params['latitude'])-latitude)>1e-5 or abs(float(params['longitude'])-longitude)>1e-5:return None
    except (KeyError,TypeError,ValueError):return None
    today=now.astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date()
    dates={today.isoformat(),(today+timedelta(days=1)).isoformat()}
    records={}
    for row in data.get('daily_records') or []:
        key=str(row.get('date'))
        if key not in dates:continue
        value=row.get('rain_mm')
        if key in records or row.get('is_forecast') is not True:return None
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:return None
        records[key]=value
    return sum(records.values()) if set(records)==dates else None
