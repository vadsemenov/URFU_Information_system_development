import os
import sqlite3
import string
import random
from contextlib import contextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

DB_DIR = os.getenv("DB_DIR", "/app/data")
DB_PATH = os.path.join(DB_DIR, "urls.db")

app = FastAPI(title="URL Shortener with SQLite")


def init_db():
    os.makedirs(DB_DIR, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS urls (
                short_id TEXT PRIMARY KEY,
                full_url TEXT NOT NULL,
                clicks INTEGER DEFAULT 0
            )
            """
        )
        conn.commit()


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


class URLItem(BaseModel):
    url: str


class ShortenResponse(BaseModel):
    short_url: str


class UrlStats(BaseModel):
    url: str
    clicks: int


class UrlPair(BaseModel):
    short_id: str
    full_url: str
    clicks: int


def generate_short_id(length: int = 6) -> str:
    chars = string.ascii_letters + string.digits
    with get_db() as conn:
        while True:
            short_id = "".join(random.choice(chars) for _ in range(length))
            if conn.execute(
                "SELECT 1 FROM urls WHERE short_id = ?", (short_id,)
            ).fetchone() is None:
                return short_id


@app.on_event("startup")
def startup():
    init_db()


@app.post("/shorten", response_model=ShortenResponse, status_code=201)
def shorten_url(item: URLItem):
    short_id = generate_short_id()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO urls (short_id, full_url, clicks) VALUES (?, ?, ?)",
            (short_id, item.url, 0),
        )
    return ShortenResponse(short_url=f"http://127.0.0.1:8000/{short_id}")


@app.get("/urls", response_model=list[UrlPair])
def get_all_urls():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT short_id, full_url, clicks FROM urls ORDER BY short_id"
        ).fetchall()
        return [
            UrlPair(short_id=row["short_id"], full_url=row["full_url"], clicks=row["clicks"])
            for row in rows
        ]


@app.get("/stats/{short_id}", response_model=UrlStats)
def get_stats(short_id: str):
    with get_db() as conn:
        row = conn.execute(
            "SELECT full_url, clicks FROM urls WHERE short_id = ?", (short_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Short URL not found")
        return UrlStats(url=row["full_url"], clicks=row["clicks"])


@app.get("/{short_id}")
def redirect_to_url(short_id: str):
    with get_db() as conn:
        row = conn.execute(
            "SELECT full_url, clicks FROM urls WHERE short_id = ?", (short_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Short URL not found")
        conn.execute(
            "UPDATE urls SET clicks = ? WHERE short_id = ?",
            (row["clicks"] + 1, short_id),
        )
        return RedirectResponse(url=row["full_url"], status_code=307)
