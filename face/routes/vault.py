from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter()


class SaveNoteRequest(BaseModel):
    content: str
    folder: str
    title: str
    tags: list[str] | None = None
    status: str = "active"
    type: str = "note"
    project: str | None = None


@router.post("/vault/note")
def save_note(payload: SaveNoteRequest, request: Request) -> dict:
    vault = request.app.state.vault
    path = vault.save_note(
        payload.content,
        payload.folder,
        payload.title,
        tags=payload.tags,
        status=payload.status,
        type=payload.type,
        project=payload.project,
    )
    return {"path": str(path.relative_to(vault.vault_root))}


@router.get("/vault/search")
def search_vault(q: str, request: Request) -> dict:
    results = request.app.state.vault.search_vault(q)
    return {"results": [{"path": r.path, "title": r.title, "score": r.score} for r in results]}


class AppendDailyNoteRequest(BaseModel):
    text: str
    heading: str = "Log"


@router.post("/vault/daily/append")
def append_daily_note(payload: AppendDailyNoteRequest, request: Request) -> dict:
    vault = request.app.state.vault
    path = vault.append_to_daily_note(payload.text, heading=payload.heading)
    return {"path": str(path.relative_to(vault.vault_root))}


@router.get("/vault/index")
def get_vault_index(request: Request) -> dict:
    return {"content": request.app.state.vault.get_vault_index()}


class UpdateVaultIndexRequest(BaseModel):
    content: str


@router.put("/vault/index")
def update_vault_index(payload: UpdateVaultIndexRequest, request: Request) -> dict:
    vault = request.app.state.vault
    path = vault.update_vault_index(payload.content)
    return {"path": str(path.relative_to(vault.vault_root))}


@router.get("/vault/priorities")
def list_active_priorities(request: Request) -> dict:
    priorities = request.app.state.vault.get_active_priorities()
    return {"priorities": [{"project": p.project, "text": p.text} for p in priorities]}


class AddPriorityRequest(BaseModel):
    project: str
    text: str


@router.post("/vault/priorities")
def add_active_priority(payload: AddPriorityRequest, request: Request) -> dict:
    vault = request.app.state.vault
    path = vault.add_active_priority(payload.project, payload.text)
    return {"path": str(path.relative_to(vault.vault_root))}


@router.get("/vault/folder-index/{folder:path}")
def get_folder_index(folder: str, request: Request) -> dict:
    return {"content": request.app.state.vault.generate_folder_index(folder)}
