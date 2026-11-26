from __future__ import annotations

import os
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parent.parent
SIMULATOR_PATH = ROOT_DIR / "simulator" / "portal.html"


@dataclass
class SubmissionPackage:
    id: str
    company_name: str
    tax_id: str
    contact_email: str
    category: str
    status: str = "PENDING"
    protocol_number: str = ""
    updated_at: str = ""


DEMO_PACKAGES = [
    SubmissionPackage(
        "PKG-001",
        "Acme Logística Ltda",
        "12.345.678/0001-90",
        "ops@acme-demo.example",
        "Logística",
    ),
    SubmissionPackage(
        "PKG-002",
        "Vortex Cloud S.A.",
        "98.765.432/0001-10",
        "contato@vortex-demo.example",
        "Tecnologia",
    ),
]


class PackageStore:
    """SQLite-backed queue with demo packages for extension autofill and CRM sync.

    Defaults to an in-memory SQLite connection when ``db_path`` is omitted so unit tests
    stay isolated while production/demo runs persist to ``data/packages.db``.
    """

    def __init__(self, db_path: Path | str | None = None) -> None:
        self._is_memory = db_path is None or str(db_path) == ":memory:"
        if self._is_memory:
            self._mem_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._mem_conn.row_factory = sqlite3.Row
            self.db_path: Path | None = None
        else:
            self._mem_conn = None
            self.db_path = Path(db_path)
            self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._init_schema()
        self.seed_if_empty()

    def _connect(self) -> sqlite3.Connection:
        if self._mem_conn is not None:
            return self._mem_conn
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _close_if_disk(self, conn: sqlite3.Connection) -> None:
        if self._mem_conn is None:
            conn.close()

    def _init_schema(self) -> None:
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS packages (
                        id TEXT PRIMARY KEY,
                        company_name TEXT NOT NULL,
                        tax_id TEXT NOT NULL,
                        contact_email TEXT NOT NULL,
                        category TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'PENDING',
                        protocol_number TEXT NOT NULL DEFAULT '',
                        updated_at TEXT NOT NULL
                    )
                    """
                )
        finally:
            self._close_if_disk(conn)

    def seed_if_empty(self) -> None:
        if self.list_all():
            return
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        conn = self._connect()
        try:
            with conn:
                for p in DEMO_PACKAGES:
                    conn.execute(
                        """
                        INSERT INTO packages (id, company_name, tax_id, contact_email, category, status, protocol_number, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (p.id, p.company_name, p.tax_id, p.contact_email, p.category, p.status, p.protocol_number, now),
                    )
        finally:
            self._close_if_disk(conn)

    def list_all(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM packages ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]
        finally:
            self._close_if_disk(conn)

    def create_package(self, company_name: str, tax_id: str, contact_email: str, category: str) -> dict[str, Any]:
        existing = self.list_all()
        next_num = len(existing) + 1
        pkg_id = f"PKG-{next_num:03d}"
        while any(x["id"] == pkg_id for x in existing):
            next_num += 1
            pkg_id = f"PKG-{next_num:03d}"
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT INTO packages (id, company_name, tax_id, contact_email, category, status, protocol_number, updated_at)
                    VALUES (?, ?, ?, ?, ?, 'PENDING', '', ?)
                    """,
                    (pkg_id, company_name.strip(), tax_id.strip(), contact_email.strip(), category.strip(), now),
                )
            row = conn.execute("SELECT * FROM packages WHERE id = ?", (pkg_id,)).fetchone()
            return dict(row)
        finally:
            self._close_if_disk(conn)

    def update_status(self, pkg_id: str, status: str, protocol_number: str = "") -> dict[str, Any]:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM packages WHERE id = ?", (pkg_id,)).fetchone()
            if not row:
                raise KeyError(pkg_id)
            new_proto = protocol_number.strip() if protocol_number else row["protocol_number"]
            with conn:
                conn.execute(
                    "UPDATE packages SET status = ?, protocol_number = ?, updated_at = ? WHERE id = ?",
                    (status.upper(), new_proto, now, pkg_id),
                )
            updated = conn.execute("SELECT * FROM packages WHERE id = ?", (pkg_id,)).fetchone()
            return dict(updated)
        finally:
            self._close_if_disk(conn)

    def reset_demo(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            with conn:
                conn.execute("DELETE FROM packages")
        finally:
            self._close_if_disk(conn)
        self.seed_if_empty()
        return self.list_all()


class StatusUpdate(BaseModel):
    status: str
    protocol_number: str = ""


class CreatePackagePayload(BaseModel):
    company_name: str
    tax_id: str
    contact_email: str
    category: str = "Serviços"


DASHBOARD_HTML = """<!doctype html>
<html lang="pt-BR" data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>WebForm Autofill Suite — Fila &amp; Sincronização CRM</title>
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap" rel="stylesheet" />
  <style>
    :root, [data-theme="dark"] {
      --bg: #050a0f;
      --surface: #0b1219;
      --surface-2: #111b24;
      --surface-hover: #172430;
      --text: #f0f7fc;
      --muted: #9ab3c8;
      --accent: #d4f1ff;
      --accent-ink: #050a0f;
      --accent-soft: rgba(212, 241, 255, 0.11);
      --accent-border: rgba(212, 241, 255, 0.34);
      --border: rgba(212, 241, 255, 0.14);
      --ok-bg: rgba(52, 211, 153, 0.15);
      --ok-text: #6ee7b7;
      --info-bg: rgba(56, 189, 248, 0.15);
      --info-text: #7dd3fc;
      --warn-bg: rgba(251, 191, 36, 0.15);
      --warn-text: #fcd34d;
    }
    [data-theme="light"] {
      --bg: #f0f7fc;
      --surface: #ffffff;
      --surface-2: #e3eef6;
      --surface-hover: #d5e5f1;
      --text: #050a0f;
      --muted: #395064;
      --accent: #050a0f;
      --accent-ink: #f0f7fc;
      --accent-soft: rgba(5, 10, 15, 0.08);
      --accent-border: rgba(5, 10, 15, 0.3);
      --border: rgba(5, 10, 15, 0.14);
      --ok-bg: #ecfdf5;
      --ok-text: #047857;
      --info-bg: #e0f2fe;
      --info-text: #0369a1;
      --warn-bg: #fffbeb;
      --warn-text: #b45309;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
      transition: background-color 0.25s ease, color 0.25s ease;
    }
    a { color: inherit; text-decoration: none; }
    .shell-header {
      padding: 18px max(24px, calc((100% - 1180px) / 2));
      border-bottom: 1px solid var(--border);
      background: var(--surface);
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 1rem;
    }
    .brand { display: flex; align-items: center; gap: 0.85rem; }
    .logo-mark {
      width: 38px; height: 38px; border-radius: 10px;
      background: var(--accent); color: var(--accent-ink);
      display: grid; place-items: center; font-weight: 900; font-size: 0.9rem;
    }
    .brand-title { font-weight: 800; font-size: 1.08rem; }
    .brand-sub { font-size: 0.78rem; color: var(--muted); }
    .header-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 0.55rem; }
    .btn {
      display: inline-flex; align-items: center; justify-content: center; gap: 0.45rem;
      padding: 0.55rem 0.95rem; border-radius: 9px; border: 1px solid var(--border);
      background: var(--surface-2); color: var(--text); font: inherit; font-size: 0.82rem;
      font-weight: 700; cursor: pointer; transition: all 0.15s ease;
    }
    .btn:hover { background: var(--surface-hover); border-color: var(--accent-border); }
    .btn-primary { background: var(--accent); color: var(--accent-ink); border-color: var(--accent); }
    .btn-primary:hover { filter: brightness(0.95); background: var(--accent); }
    .btn-pill { border-radius: 999px; border-color: var(--accent-border); background: var(--surface); }
    .btn-sm { padding: 0.36rem 0.68rem; font-size: 0.76rem; border-radius: 7px; }

    .shell-body {
      width: min(1180px, calc(100% - 48px));
      margin: 0 auto;
      padding: 26px 0 44px;
    }
    .kpi-grid {
      display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0.9rem; margin-bottom: 22px;
    }
    .kpi {
      background: var(--surface-2); border: 1px solid var(--border); border-left: 4px solid var(--accent);
      border-radius: 12px; padding: 0.95rem 1.1rem;
    }
    .kpi-label { font-size: 0.72rem; color: var(--muted); font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; }
    .kpi-val { font-size: 1.68rem; font-weight: 800; color: var(--accent); margin-top: 0.2rem; }

    .layout-grid {
      display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(300px, 0.85fr); gap: 20px; align-items: start;
    }
    .card {
      background: var(--surface-2); border: 1px solid var(--border); border-radius: 14px; padding: 1.25rem;
    }
    .card h2 { margin: 0 0 0.35rem; font-size: 1.06rem; }
    .card p.sub { margin: 0 0 1rem; font-size: 0.83rem; color: var(--muted); }
    table { width: 100%; border-collapse: collapse; font-size: 0.86rem; }
    th, td { text-align: left; padding: 0.8rem 0.65rem; border-bottom: 1px solid var(--border); }
    th { font-size: 0.72rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; }
    .mono { font-family: "JetBrains Mono", monospace; font-size: 0.76rem; color: var(--muted); }
    .badge {
      display: inline-block; font-family: "JetBrains Mono", monospace; font-size: 0.7rem; font-weight: 700;
      padding: 0.2rem 0.6rem; border-radius: 999px;
    }
    .st-PENDING { background: var(--warn-bg); color: var(--warn-text); }
    .st-FILLED { background: var(--info-bg); color: var(--info-text); }
    .st-SUBMITTED { background: var(--ok-bg); color: var(--ok-text); }

    .form-group { margin-bottom: 0.8rem; }
    .form-group label { display: block; font-size: 0.79rem; font-weight: 600; color: var(--muted); margin-bottom: 0.28rem; }
    .input {
      width: 100%; padding: 0.58rem 0.8rem; border-radius: 9px;
      border: 1px solid var(--border); background: var(--bg); color: var(--text); font: inherit; font-size: 0.86rem;
    }
    .toast {
      position: fixed; right: 24px; bottom: 24px; padding: 0.75rem 1.1rem; border-radius: 10px;
      background: var(--accent); color: var(--accent-ink); font-weight: 700; font-size: 0.84rem;
      opacity: 0; pointer-events: none; transform: translateY(8px); transition: all 0.2s ease;
    }
    .toast.show { opacity: 1; transform: translateY(0); }

    @media (max-width: 920px) {
      .kpi-grid { grid-template-columns: repeat(2, 1fr); }
      .layout-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <header class="shell-header">
    <div class="brand">
      <span class="logo-mark">WF</span>
      <div>
        <div class="brand-title">WebForm Autofill Suite</div>
        <div class="brand-sub">Fila SQLite · Extensão Chrome MV3 · Simulador Corporativo</div>
      </div>
    </div>
    <div class="header-actions">
      <a href="/simulator" target="_blank" class="btn btn-primary">Abrir Portal Simulador ↗</a>
      <a href="/docs" target="_blank" class="btn">API /docs</a>
      <button id="resetBtn" class="btn" type="button">Resetar Demo</button>
      <button id="themeToggle" class="btn btn-pill" type="button">
        <span id="themeIcon">☀</span>
        <span id="themeLabel">Modo Claro</span>
      </button>
    </div>
  </header>

  <main class="shell-body">
    <section class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Pacotes na Fila</div><div class="kpi-val" id="kTotal">--</div></div>
      <div class="kpi"><div class="kpi-label">Aguardando (Pending)</div><div class="kpi-val" id="kPending">--</div></div>
      <div class="kpi"><div class="kpi-label">Preenchidos (Filled)</div><div class="kpi-val" id="kFilled">--</div></div>
      <div class="kpi"><div class="kpi-label">Protocolados (CRM)</div><div class="kpi-val" id="kSubmitted">--</div></div>
    </section>

    <div class="layout-grid">
      <section class="card">
        <h2>Fila de Cadastros para Preenchimento Assistido</h2>
        <p class="sub">A extensão Chrome MV3 (ou o Portal Simulador em modo demo) consome esta fila e devolve o número de protocolo automaticamente.</p>
        <div style="overflow-x:auto">
          <table>
            <thead>
              <tr>
                <th>Pacote / Empresa</th>
                <th>CNPJ &amp; Categoria</th>
                <th>Status</th>
                <th>Protocolo</th>
                <th>Ações Rápidas</th>
              </tr>
            </thead>
            <tbody id="pkgTable"></tbody>
          </table>
        </div>
      </section>

      <aside class="card">
        <h2>+ Enfileirar Novo Cadastro</h2>
        <p class="sub">Adicione um pacote vindo do CRM para testar o autofill imediato na extensão ou no simulador.</p>
        <form id="createForm">
          <div class="form-group">
            <label>Razão Social</label>
            <input id="fCompany" class="input" placeholder="Ex.: Horizonte Energia S.A." required />
          </div>
          <div class="form-group">
            <label>CNPJ / Tax ID</label>
            <input id="fTax" class="input" placeholder="45.123.890/0001-55" required />
          </div>
          <div class="form-group">
            <label>E-mail do Responsável</label>
            <input id="fEmail" type="email" class="input" placeholder="cadastro@horizonte-demo.example" required />
          </div>
          <div class="form-group">
            <label>Categoria de Homologação</label>
            <input id="fCat" class="input" value="Infraestrutura" required />
          </div>
          <button type="submit" class="btn btn-primary" style="width:100%">Adicionar à Fila</button>
        </form>
      </aside>
    </div>
  </main>

  <div id="toast" class="toast"></div>

  <script>
    const root = document.documentElement;
    function applyTheme(t) {
      root.setAttribute("data-theme", t);
      localStorage.setItem("wf-theme", t);
      document.getElementById("themeIcon").textContent = t === "light" ? "☾" : "☀";
      document.getElementById("themeLabel").textContent = t === "light" ? "Modo Escuro" : "Modo Claro";
    }
    applyTheme(localStorage.getItem("wf-theme") || "dark");
    document.getElementById("themeToggle").addEventListener("click", () => {
      applyTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
    });

    function showToast(msg) {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.classList.add("show");
      setTimeout(() => el.classList.remove("show"), 2400);
    }

    async function loadQueue() {
      const items = await (await fetch("/api/packages")).json();
      document.getElementById("kTotal").textContent = items.length;
      document.getElementById("kPending").textContent = items.filter(x => x.status === "PENDING").length;
      document.getElementById("kFilled").textContent = items.filter(x => x.status === "FILLED").length;
      document.getElementById("kSubmitted").textContent = items.filter(x => x.status === "SUBMITTED").length;

      const tbody = document.getElementById("pkgTable");
      tbody.innerHTML = "";
      items.forEach(p => {
        const tr = document.createElement("tr");
        const proto = p.protocol_number ? `<span class="mono">${p.protocol_number}</span>` : `<span class="mono">—</span>`;
        tr.innerHTML = `
          <td><strong>${p.company_name}</strong><br><span class="mono">${p.id} · ${p.contact_email}</span></td>
          <td><span class="mono">${p.tax_id}</span><br><span style="font-size:0.78rem;color:var(--muted)">${p.category}</span></td>
          <td><span class="badge st-${p.status}">${p.status}</span></td>
          <td>${proto}</td>
          <td>
            <a class="btn btn-sm btn-primary" href="/simulator?pkg=${encodeURIComponent(p.id)}" target="_blank">Simular ↗</a>
          </td>
        `;
        tbody.appendChild(tr);
      });
    }

    document.getElementById("createForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const body = {
        company_name: document.getElementById("fCompany").value,
        tax_id: document.getElementById("fTax").value,
        contact_email: document.getElementById("fEmail").value,
        category: document.getElementById("fCat").value,
      };
      const resp = await fetch("/api/packages", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (resp.ok) {
        e.target.reset();
        document.getElementById("fCat").value = "Infraestrutura";
        showToast("Pacote adicionado à fila!");
        loadQueue();
      }
    });

    document.getElementById("resetBtn").addEventListener("click", async () => {
      await fetch("/api/packages/reset", { method: "POST" });
      showToast("Fila demo restaurada!");
      loadQueue();
    });

    loadQueue();
    setInterval(loadQueue, 4000);
  </script>
</body>
</html>
"""

app = FastAPI(title="WebForm Autofill Dashboard API", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
store = PackageStore(Path(os.getenv("DB_PATH", "data/packages.db")))


@app.get("/", response_class=HTMLResponse)
def dashboard_home() -> str:
    return DASHBOARD_HTML


@app.get("/simulator", response_class=HTMLResponse)
def simulator_portal() -> str:
    if SIMULATOR_PATH.exists():
        return SIMULATOR_PATH.read_text(encoding="utf-8")
    raise HTTPException(status_code=404, detail="Portal simulador não encontrado.")


@app.get("/api/packages")
def get_packages() -> list[dict[str, Any]]:
    return store.list_all()


@app.post("/api/packages")
def create_package(body: CreatePackagePayload) -> dict[str, Any]:
    return store.create_package(body.company_name, body.tax_id, body.contact_email, body.category)


@app.post("/api/packages/reset")
def reset_packages() -> list[dict[str, Any]]:
    return store.reset_demo()


@app.patch("/api/packages/{pkg_id}/status")
def patch_status(pkg_id: str, body: StatusUpdate) -> dict[str, Any]:
    try:
        return store.update_status(pkg_id, body.status, body.protocol_number)
    except KeyError:
        raise HTTPException(status_code=404, detail="Pacote não encontrado.")
