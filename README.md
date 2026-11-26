# WebForm Autofill Suite (Extensão Chrome MV3 + Dashboard + Simulador)

![Interface WebForm Autofill Suite](docs/preview.png)

Suíte full-stack para **preenchimento assistido de formulários web corporativos**, composta por:
1. **Extensão Chrome/Edge (Manifest V3)** em `extension/` que consulta a fila de envios do Dashboard e preenche campos do formulário na aba ativa com um clique (com eventos `input`/`change` compatíveis com React/Angular/Vue).
2. **Dashboard API (`dashboard/`)** em FastAPI + SQLite para gerenciar pacotes de cadastro, status (`PENDING`, `FILLED`, `SUBMITTED`) e sincronização de protocolos com o CRM.
3. **Portal Simulador (`simulator/portal.html`)** para testar a extensão localmente sem depender de sites externos.

## Arquitetura

```mermaid
flowchart LR
    CRM[CRM / Fila de Cadastros] --> API[Dashboard API\nFastAPI + SQLite]
    API <--> EXT[Chrome Extension MV3\nPopup + Content Script]
    EXT -->|Autofill DOM| PORTAL[Portal Web / Simulador]
```

## Como Executar

```bash
pip install -r requirements.txt

# 1. Inicia a API do Dashboard na porta 8012
uvicorn dashboard.app:app --port 8012 --reload

# 2. Abra simulator/portal.html no navegador e carregue extension/ em chrome://extensions (Modo Desenvolvedor)

# 3. Executa os testes automatizados
pytest -v
```
