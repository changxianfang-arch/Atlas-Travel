"""Local, single-user itinerary storage. Each write checks the opened revision."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ...models.schemas import TripPlan

router = APIRouter(prefix="/api/memory", tags=["本机记忆"])
DB = Path(__file__).resolve().parents[3] / "runtime" / "atlas.sqlite3"


class Preferences(BaseModel):
    transportation: Literal["公共交通", "自驾", "步行", "混合"]
    accommodation: Literal["经济型酒店", "舒适型酒店", "豪华酒店"]
    preferences: list[Literal["历史文化", "自然风光", "美食", "购物", "艺术", "休闲"]] = Field(max_length=6)


class SavedPlan(TripPlan):
    originalPreferences: str = Field(default="", max_length=1200)
    changes: dict[int, list[str]] = Field(default_factory=dict)
    revisionUsage: list[dict] = Field(default_factory=list)


@contextmanager
def database():
    try:
        DB.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(DB, timeout=3)
        try:
            db.row_factory = sqlite3.Row
            with db:
                db.execute("""CREATE TABLE IF NOT EXISTS trips(
                    id TEXT PRIMARY KEY, version INTEGER NOT NULL, city TEXT,
                    start TEXT, end TEXT, total INTEGER, updated TEXT, body TEXT NOT NULL)""")
                db.execute("CREATE TABLE IF NOT EXISTS profile(id INTEGER PRIMARY KEY, body TEXT)")
                yield db
        finally:
            db.close()
    except (sqlite3.Error, OSError):
        raise HTTPException(503, "本机行程库暂不可用") from None


@router.get("")
def overview():
    with database() as db:
        rows = db.execute("""SELECT id,version,city,start,end,total,updated
            FROM trips ORDER BY updated DESC, rowid DESC""")
        profile = db.execute("SELECT body FROM profile WHERE id=1").fetchone()
        return dict(trips=[dict(row) for row in rows],
                    profile=Preferences.model_validate_json(profile[0]) if profile else None)


@router.put("/profile")
def remember(profile: Preferences):
    with database() as db:
        db.execute("INSERT OR REPLACE INTO profile VALUES(1,?)", (profile.model_dump_json(),))
    return profile


@router.delete("/profile")
def forget():
    with database() as db:
        db.execute("DELETE FROM profile")


@router.get("/trips/{key}")
def open_trip(key: UUID):
    with database() as db:
        row = db.execute("SELECT version,body FROM trips WHERE id=?", (str(key),)).fetchone()
        if not row:
            raise HTTPException(404, "行程已删除")
        return dict(version=row[0], plan=SavedPlan.model_validate_json(row[1]))


@router.put("/trips/{key}")
def save_trip(key: UUID, version: int, plan: SavedPlan):
    body = plan.model_dump_json()
    if not 1 <= len(plan.days) <= 30 or len(body.encode()) > 2_000_000 or version < 0:
        raise HTTPException(422, "请检查行程长度或大小")
    values = (plan.city, plan.start_date, plan.end_date,
              plan.budget.total if plan.budget else None, body, str(key))
    with database() as db:
        if version == 0:
            result = db.execute("""INSERT OR IGNORE INTO trips
                (city,start,end,total,body,id,version,updated)
                VALUES(?,?,?,?,?,?,1,strftime('%Y-%m-%dT%H:%M:%fZ','now'))""", values)
        else:
            result = db.execute("""UPDATE trips SET city=?,start=?,end=?,total=?,body=?,
                version=version+1, updated=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE id=? AND version=?""", (*values, version))
        if result.rowcount != 1:
            raise HTTPException(409, "行程已在其他页面更新或删除")
    return dict(version=version + 1)


@router.delete("/trips/{key}")
def delete_trip(key: UUID, version: int):
    with database() as db:
        if db.execute("DELETE FROM trips WHERE id=? AND version=?", (str(key), version)).rowcount != 1:
            raise HTTPException(409, "记录已变动，请刷新首页")
