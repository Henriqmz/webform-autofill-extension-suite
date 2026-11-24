from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel


@dataclass
class SubmissionPackage:
    id: str
    company_name: str
    tax_id: str
    contact_email: str
    category: str
    status: str = "PENDING"
    protocol_number: str = ""


class PackageStore:
    """In-memory queue with demo packages for extension autofill and CRM sync."""

    def __init__(self) -> None:
        self.items: dict[str, SubmissionPackage] = {
            "PKG-001": SubmissionPackage("PKG-001", "Acme Logística Ltda", "12.345.678/0001-90", "ops@acme-demo.example", "Logística"),
            "PKG-002": SubmissionPackage("PKG-002", "Vortex Cloud S.A.", "98.765.432/0001-10", "contato@vortex-demo.example", "Tecnologia"),
        }

    def list_all(self) -> list[dict[str, Any]]:
        return [asdict(p) for p in self.items.values()]

    def update_status(self, pkg_id: str, status: str, protocol_number: str = "") -> dict[str, Any]:
        pkg = self.items.get(pkg_id)
        if not pkg:
            raise KeyError(pkg_id)
        pkg.status = status.upper()
        if protocol_number:
            pkg.protocol_number = protocol_number
        return asdict(pkg)


class StatusUpdate(BaseModel):
    status: str
    protocol_number: str = ""


app = FastAPI(title="WebForm Autofill Dashboard API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
store = PackageStore()


@app.get("/api/packages")
def get_packages() -> list[dict[str, Any]]:
    return store.list_all()


@app.patch("/api/packages/{pkg_id}/status")
def patch_status(pkg_id: str, body: StatusUpdate) -> dict[str, Any]:
    try:
        return store.update_status(pkg_id, body.status, body.protocol_number)
    except KeyError:
        raise HTTPException(status_code=404, detail="Pacote não encontrado.")
