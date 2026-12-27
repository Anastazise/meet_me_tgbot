from contextlib import asynccontextmanager
from datetime import date, time, timedelta
from pathlib import Path
from typing import Any, AsyncGenerator

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api.auth import TelegramAuthError, validate_init_data
from config import Settings, load_settings
from database import Database


class JoinRequest(BaseModel):
    invite_token: str = Field(min_length=30, max_length=64)


class AvailabilityRequest(BaseModel):
    start: time
    end: time
    available: bool


class CustomSlotRequest(BaseModel):
    start: time
    end: time


def get_authenticated_user(
    request: Request,
    authorization: str = Header(default=""),
) -> dict[str, Any]:
    if not authorization.startswith("tma "):
        raise HTTPException(status_code=401, detail="Telegram authentication required.")
    settings: Settings = request.app.state.settings
    try:
        return validate_init_data(authorization[4:], settings.bot_token)
    except TelegramAuthError as error:
        raise HTTPException(
            status_code=401,
            detail="Telegram authentication data is invalid or expired.",
        ) from error


def _display_name(user: dict[str, Any]) -> str:
    name = " ".join(
        part
        for part in (user.get("first_name"), user.get("last_name"))
        if isinstance(part, str) and part.strip()
    )
    if name:
        return name
    username = user.get("username")
    return username if isinstance(username, str) and username else str(user["id"])


def _database(request: Request) -> Database:
    return request.app.state.database


def _validate_interval(start: time, end: time) -> None:
    if any(
        value.tzinfo is not None or value.second or value.microsecond
        for value in (start, end)
    ):
        raise HTTPException(
            status_code=422,
            detail="Use local times with minute precision.",
        )
    if start >= end:
        raise HTTPException(
            status_code=422,
            detail="The interval end must be later than its start.",
        )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = load_settings()
    database = Database(settings.database_url)
    await database.init()
    app.state.settings = settings
    app.state.database = database
    try:
        yield
    finally:
        await database.close()


app = FastAPI(title="Meet Me Mini App API", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready(request: Request) -> dict[str, str]:
    if not await _database(request).is_ready():
        raise HTTPException(status_code=503, detail="Database unavailable.")
    return {"status": "ok"}


@app.get("/api/me")
async def get_me(
    user: dict[str, Any] = Depends(get_authenticated_user),
) -> dict[str, Any]:
    return {
        "id": user["id"],
        "name": _display_name(user),
        "username": user.get("username"),
        "language_code": user.get("language_code"),
    }


@app.get("/api/teams")
async def get_teams(
    request: Request,
    user: dict[str, Any] = Depends(get_authenticated_user),
) -> list[dict[str, Any]]:
    return await _database(request).list_teams(user["id"])


@app.post("/api/join")
async def join_team(
    body: JoinRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_authenticated_user),
) -> dict[str, int]:
    if not body.invite_token.strip():
        raise HTTPException(status_code=422, detail="Invite token is required.")
    team_id = await _database(request).join_with_invite(
        body.invite_token,
        user["id"],
        _display_name(user),
    )
    if team_id is None:
        raise HTTPException(status_code=404, detail="This group invitation is invalid.")
    return {"team_id": team_id}


@app.delete("/api/teams/{team_id}/membership")
async def leave_team(
    team_id: int,
    request: Request,
    user: dict[str, Any] = Depends(get_authenticated_user),
) -> dict[str, bool]:
    removed = await _database(request).leave_team(team_id, user["id"])
    if not removed:
        raise HTTPException(status_code=404, detail="You are not a member of this group.")
    return {"left": True}


@app.get("/api/teams/{team_id}/calendar")
async def get_calendar(
    team_id: int,
    request: Request,
    user: dict[str, Any] = Depends(get_authenticated_user),
) -> dict[str, Any]:
    start_date = date.today()
    end_date = start_date + timedelta(days=29)
    data = await _database(request).calendar_data(
        team_id,
        user["id"],
        start_date,
        end_date,
    )
    if data is None:
        raise HTTPException(status_code=403, detail="You do not belong to this group.")
    data["window"] = {
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    }
    return data


@app.put("/api/teams/{team_id}/calendar/{day}/availability")
async def set_availability(
    team_id: int,
    day: date,
    body: AvailabilityRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_authenticated_user),
) -> dict[str, bool]:
    today = date.today()
    if day < today or day > today + timedelta(days=29):
        raise HTTPException(
            status_code=422,
            detail="Availability can only be changed within the next 30 days.",
        )
    _validate_interval(body.start, body.end)
    try:
        await _database(request).set_availability(
            team_id,
            user["id"],
            day,
            body.start,
            body.end,
            body.available,
        )
    except LookupError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"available": body.available}


@app.post("/api/teams/{team_id}/custom-slots")
async def add_custom_slot(
    team_id: int,
    body: CustomSlotRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_authenticated_user),
) -> dict[str, bool]:
    _validate_interval(body.start, body.end)
    try:
        created = await _database(request).add_custom_slot(
            team_id,
            user["id"],
            body.start,
            body.end,
        )
    except LookupError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"created": created}


@app.delete("/api/teams/{team_id}/custom-slots")
async def remove_custom_slot(
    team_id: int,
    request: Request,
    start: time = Query(...),
    end: time = Query(...),
    user: dict[str, Any] = Depends(get_authenticated_user),
) -> dict[str, bool]:
    _validate_interval(start, end)
    removed = await _database(request).remove_custom_slot(
        team_id,
        user["id"],
        start,
        end,
    )
    if not removed:
        raise HTTPException(status_code=404, detail="Custom interval not found.")
    return {"removed": True}


@app.get("/api/teams/{team_id}/common")
async def get_common_availability(
    team_id: int,
    request: Request,
    user: dict[str, Any] = Depends(get_authenticated_user),
) -> dict[str, Any]:
    data = await get_calendar(team_id, request, user)
    return {"team": data["team"], "common": data["common"]}


webapp_dist = Path(__file__).resolve().parents[1] / "webapp" / "dist"
if webapp_dist.is_dir():
    app.mount("/", StaticFiles(directory=webapp_dist, html=True), name="webapp")
