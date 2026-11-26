const API_BASE = "http://127.0.0.1:8012";
let packages = [];

function renderPreview() {
  const sel = document.getElementById("packageSelect");
  const box = document.getElementById("pkgPreview");
  const chosen = packages.find((p) => p.id === sel.value);
  if (!chosen) {
    box.textContent = "Nenhum pacote disponível.";
    return;
  }
  box.innerHTML = `
    <strong>${chosen.company_name}</strong><br/>
    <span class="mono">CNPJ: ${chosen.tax_id}</span><br/>
    <span class="mono">${chosen.contact_email} · ${chosen.category}</span><br/>
    <span class="mono">Status: ${chosen.status}${chosen.protocol_number ? " (" + chosen.protocol_number + ")" : ""}</span>
  `;
}

async function loadQueue() {
  const sel = document.getElementById("packageSelect");
  const status = document.getElementById("status");
  try {
    const resp = await fetch(`${API_BASE}/api/packages`);
    packages = await resp.json();
    sel.innerHTML = "";
    packages.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = `${p.id} — ${p.company_name} [${p.status}]`;
      sel.appendChild(opt);
    });
    renderPreview();
    status.textContent = `${packages.length} pacote(s) sincronizados na fila.`;
  } catch (err) {
    status.textContent = "Dashboard offline em 127.0.0.1:8012.";
  }
}

document.getElementById("packageSelect").addEventListener("change", renderPreview);

document.getElementById("fillBtn").addEventListener("click", async () => {
  const sel = document.getElementById("packageSelect");
  const chosen = packages.find((p) => p.id === sel.value);
  if (!chosen) return;

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: (data) => {
      const map = {
        "#company_name": data.company_name,
        "#tax_id": data.tax_id,
        "#contact_email": data.contact_email,
        "#category": data.category,
      };
      Object.entries(map).forEach(([selector, val]) => {
        const el = document.querySelector(selector);
        if (el) {
          el.value = val;
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true }));
        }
      });
      window.__autofilledPackageId = data.id;
    },
    args: [chosen],
  });
  await fetch(`${API_BASE}/api/packages/${chosen.id}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: "FILLED" }),
  });
  document.getElementById("status").textContent = `Preenchido na aba: ${chosen.company_name}`;
  await loadQueue();
  sel.value = chosen.id;
  renderPreview();
});

document.getElementById("syncProtoBtn").addEventListener("click", async () => {
  const sel = document.getElementById("packageSelect");
  const proto = document.getElementById("protocolInput").value.trim();
  if (!sel.value || !proto) return;
  await fetch(`${API_BASE}/api/packages/${sel.value}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: "SUBMITTED", protocol_number: proto }),
  });
  document.getElementById("protocolInput").value = "";
  document.getElementById("status").textContent = `Protocolo ${proto} salvo no CRM!`;
  await loadQueue();
});

loadQueue();
