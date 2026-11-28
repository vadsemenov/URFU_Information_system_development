import os
import sqlite3
from contextlib import contextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DB_DIR = os.getenv("DB_DIR", "/app/data")
DB_PATH = os.path.join(DB_DIR, "todo.db")

app = FastAPI(title="ToDo Service")


def init_db():
    os.makedirs(DB_DIR, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                completed BOOLEAN NOT NULL DEFAULT 0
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


class ItemCreate(BaseModel):
    title: str
    description: str | None = None
    completed: bool = False


class ItemUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    completed: bool | None = None


class Item(ItemCreate):
    id: int


@app.on_event("startup")
def startup():
    init_db()


def row_to_item(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "completed": bool(row["completed"]),
    }


@app.post("/items", response_model=Item, status_code=201)
def create_item(item: ItemCreate):
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO items (title, description, completed) VALUES (?, ?, ?)",
            (item.title, item.description, int(item.completed)),
        )
        return Item(id=cursor.lastrowid, **item.model_dump())


@app.get("/items", response_model=list[Item])
def list_items():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM items ORDER BY id").fetchall()
        return [row_to_item(row) for row in rows]


@app.get("/items/{item_id}", response_model=Item)
def get_item(item_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Item not found")
        return row_to_item(row)


@app.put("/items/{item_id}", response_model=Item)
def update_item(item_id: int, item: ItemUpdate):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Item not found")
        current = row_to_item(row)
        updated = item.model_dump(exclude_unset=True)
        merged = {**current, **updated}
        conn.execute(
            "UPDATE items SET title = ?, description = ?, completed = ? WHERE id = ?",
            (merged["title"], merged["description"], int(merged["completed"]), item_id),
        )
        return Item(id=item_id, **{k: v for k, v in merged.items() if k != "id"})


@app.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int):
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item not found")
