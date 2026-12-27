# Twiggy Genie — AI Food-Ordering Agent & MCP Server

Built for **AccioJob India AI Open (Round 2 · AI Engineer Build Track)**. Twiggy Genie is a full-stack conversational food-ordering platform combining a FastAPI commerce backend, an authenticated Streamable HTTP Model Context Protocol (MCP) server, deterministic dietary/allergen/budget guardrails, and a Google Gemini-powered React web application.

## Live Deployments

- **Live Web App (Vercel):** https://twiggy-genie-z8kk-m35ub7cao-amohammadsuhel5-ship-it.vercel.app
- **Live Backend API (Render):** https://twiggy-genie-stmm.onrender.com
- **Interactive API Docs (Swagger):** https://twiggy-genie-stmm.onrender.com/docs
- **Streamable HTTP MCP Server:** https://twiggy-genie-stmm.onrender.com/mcp

> **Note for Evaluators:** The backend is hosted on Render's free tier. If the service has been idle, the first request may take ~30–40 seconds to wake up before responding normally.

---

## System Architecture

- **Commerce Backend (`backend/`):** FastAPI + SQLite database seeded with **120 restaurants** and **3,000 dishes**, supporting menu search, cart mutations, checkout preview, order placement, live order tracking, and cancellation.
- **Streamable HTTP MCP Server (`/mcp`):** Mounted at `/mcp` with bearer-token authentication, exposing structured tools (`search_dishes`, `manage_cart`, `checkout`, and order lifecycle tools) to MCP clients and the conversational agent.
- **Conversational AI Agent (`backend/agent.py`):** Google Gemini tool-calling agent paired with **code-enforced deterministic guardrails** that validate vegetarian/dietary rules, flag allergens, and enforce user budget caps before cart or checkout mutations occur.
- **Frontend Web App (`frontend/`):** React + Vite conversational interface displaying real-time dish recommendations, active cart state, dietary/budget controls, and order status updates.
- **Evaluation Harness (`evals/`):** Automated end-to-end evaluation suite testing search precision, cart arithmetic, guardrail enforcement, and checkout flows.

---

## Project Structure

```text
twiggy-genie/
├── backend/
│   ├── main.py          # FastAPI app, REST endpoints, and /mcp Streamable HTTP mount
│   ├── agent.py         # Google Gemini agent loop and deterministic guardrails
│   └── ...              # Database models, seed scripts, and MCP tool handlers
├── frontend/
│   ├── src/App.jsx      # Conversational UI, cart drawer, and order tracking
│   └── package.json     # Vite + React configuration
├── evals/               # End-to-end agent and guardrail evaluation tests
├── requirements.txt     # Python dependencies
└── README.md
