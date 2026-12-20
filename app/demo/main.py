"""Demo API for API Sentinel local testing.

Endpoints:
  GET  /hello                        — plain GET
  GET  /items/{item_id}              — GET with path param
  GET  /search                       — GET with query params
  POST  /items                       — POST with body validation

This app is separate from the main API Sentinel app. It is used for
end-to-end tests and manual demoing.
"""

from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Demo API", version="1.0.0")


class Item(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    price: float = Field(..., ge=0)
    quantity: int = Field(default=1, ge=0)


@app.get("/hello", tags=["demo"])
async def hello():
    """Plain GET endpoint."""
    return {"message": "Hello, world"}


@app.get("/items/{item_id}", tags=["demo"])
async def get_item(item_id: int):
    """GET with a path parameter."""
    return {"item_id": item_id, "name": f"Item {item_id}"}


@app.get("/search", tags=["demo"])
async def search(q: str | None = None, limit: int = 10):
    """GET with query parameters."""
    return {"query": q, "limit": limit, "results": []}


@app.post("/items", status_code=201, tags=["demo"])
async def create_item(item: Item):
    """POST with body validation."""
    return {"item": item, "created": True}
