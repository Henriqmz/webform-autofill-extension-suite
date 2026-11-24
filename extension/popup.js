const API_BASE = "http://127.0.0.1:8012";
let packages = [];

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
      opt.textContent = `${p.id} — ${p.company_name}`;
      sel.appendChild(opt);
    });
    status.textContent = `${packages.length} pacote(s) prontos na fila.`;
  } catch (err) {
    status.textContent = "Dashboard offline em 127.0.0.1:8012.";
  }
}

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
    },
    args: [chosen],
  });
  await fetch(`${API_BASE}/api/packages/${chosen.id}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: "FILLED" }),
  });
  document.getElementById("status").textContent = `Preenchido: ${chosen.company_name}`;
});

loadQueue();
