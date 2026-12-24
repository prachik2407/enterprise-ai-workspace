# Enterprise AI Workspace

Ask questions across documents, open the passages behind an answer, and calculate spreadsheet totals. The app has a sample workspace and a separate signed-in workspace for personal files.

![Enterprise AI Workspace with a question box, selectable sources and three suggested questions](docs/workspace.png)

## Try it locally

Use **64-bit Python 3.12**. When running from a Git clone, also install **Node.js 22 with npm** to build the interface. The packaged ZIP includes a prebuilt interface. The first run downloads dependencies.

| System | Run from the project root |
| --- | --- |
| Windows | Double-click **START-WINDOWS.cmd** or run `py -3.12 start.py` |
| macOS or Linux | `python3.12 start.py` |

Visit [the workspace](http://127.0.0.1:8000) and keep the terminal open. Stop it with **Ctrl+C**. The launcher creates a local virtual environment, installs the constrained Python dependencies, builds missing frontend assets, then starts one FastAPI server. Use `--build` to refresh the UI after editing it.

1. Ask **How many days of annual leave do I get?** and open the citation. The fictional handbook says 18 days.
2. Ask **Total Revenue**. The result is 450,000 from four rows. **Average Orders** returns 56.25.
3. Choose **Sign in or create account** for a separate personal workspace. Pick a new password. Upload a file from `backend/samples` or a non-sensitive document of your own. Select **All sources** to search everything in that account.
4. For a negative check, select the travel policy and ask about annual leave. The app should not return the handbook passage.

## Choose how answers are produced

| Mode | What happens |
| --- | --- |
| Sample workspace | Uses only three fictional files. Returns direct excerpts or exact calculations. No account, model or key needed. |
| Signed in, default | Searches your uploaded files using BM25 and quotes the best matching passage. Saves the latest 50 exchanges. |
| Signed in, Ollama or Azure | LangChain sends up to four matching passages and the question to the selected model. The UI displays the generated text and evidence. |
| Optional semantic search | Adds local MiniLM embeddings and Chroma cosine similarity to lexical retrieval. Usable with excerpts or generation. |

### Run retrieval-augmented generation with Ollama

1. Install [Ollama](https://ollama.com/download) and make sure its local service is running. Download [Qwen2.5 3B](https://ollama.com/library/qwen2.5:3b) with `ollama pull qwen2.5:3b`. The model is a separate download of about 1.9 GB.
2. Stop the workspace and run `py -3.12 start.py --ollama`. On macOS/Linux replace `py -3.12` with `python3.12`.
3. **Sign in** and upload `backend/samples/People handbook.txt`. Ask **How many days of paid annual leave do employees get?** A generated response carries the label **RAG · Ollama**. Expand the citation to check the wording.

### Add MiniLM and Chroma

Run these PowerShell commands after the first setup. Allow extra disk space and time for PyTorch and the model download. If using CPU-only PyTorch, follow the [official installer](https://pytorch.org/get-started/locally/) for your platform first.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-semantic.txt
py -3.12 start.py --ollama --semantic
```

On macOS/Linux use `.venv/bin/python -m pip install -r backend/requirements-semantic.txt` and `python3.12 start.py --ollama --semantic`. Sign in and ask **Can I work from home?** against the handbook. The remote-work passage mentions two days a week with approval. The first semantic query indexes missing passages. Keep the semantic packages installed while using that index, including for document deletion.

### Use Azure instead

Copy `backend/.env.example` to `backend/.env`. Set `ANSWER_MODE=azure`, a fresh `AZURE_OPENAI_API_KEY`, the HTTPS resource root as `AZURE_OPENAI_ENDPOINT` and your deployment name as `AZURE_OPENAI_CHAT_DEPLOYMENT`. Run the launcher without the Ollama flag. The adapter uses the [Azure OpenAI v1 API](https://docs.langchain.com/oss/python/integrations/chat/azure_chat_openai). Questions and retrieved excerpts are sent to Azure. Check permissions and costs before use. Keep keys out of the frontend and Git.

## How it works

```mermaid
flowchart TD
  A["Signed-in question"] --> B["Filter by account and selected file"]
  B --> C{"LangGraph router"}
  C -->|Whole-column operation| D["Decimal calculation over all rows"]
  C -->|Document question| E["BM25 and optional MiniLM search"]
  E --> F{"Matching evidence?"}
  F -->|No| G["No match"]
  F -->|Yes| H["Direct quote or LangChain model call"]
  D --> I["Answer with source details"]
  H --> I
```

- **React, TypeScript and Vite** provide file selection, previews, uploads, citations and session controls. FastAPI serves both the compiled interface and the API.
- **LangChain** splits each page, paragraph or section into chunks up to 900 characters with up to 140 characters of overlap. Source labels survive the split. **LangGraph** chooses a deterministic calculation or a retrieval path.
- **Retrieval** combines BM25, token coverage and optional cosine similarity. MiniLM produces 384-dimensional vectors. Chroma searches only the requested account and allowed file IDs. The relational database supplies the source text.
- **Grounding** skips generation when retrieval returns nothing. Missing or out-of-range bracketed citations trigger an explicitly labelled excerpt. Valid citation numbers do not guarantee a correct answer. Verify important claims against the evidence.
- **Tables** support sum, average, minimum and maximum on one named numeric column. Use plain numbers. Empty cells are skipped and fractional answers display two decimals. The app does not execute model-generated code or support arbitrary filtered calculations.
- **Persistence** uses SQLite under `backend/storage` by default. For PostgreSQL use a fresh database and set `DATABASE_URL` to its PostgreSQL URL. SQLAlchemy creates new `eaw_*` tables on startup. The original uploaded bytes are discarded after parsing. Extracted text, tabular values and saved answers remain on the server.

## Hosting and development

See [deployment and troubleshooting](docs/OPERATIONS.md). The included [Render Blueprint](render.yaml) runs a **sample-only** Docker service by default. Private accounts and model calls are disabled on that path.

| Entry point | Purpose |
| --- | --- |
| `backend/app/main.py` | Routes, file ownership checks and history |
| `backend/app/auth.py` | Password hashing and HTTP-only JWT sessions |
| `backend/app/parsers.py` | File parsing and source locations |
| `backend/app/ai/pipeline.py` | LangGraph, prompt, providers and citation checks |
| `backend/app/ai/retrieval.py` | Ranking and retrieval thresholds |
| `frontend/src/App.tsx` | Workspace and document library |
| `/docs` and `/api/v1/health` | Interactive API reference and active modes |

Run tests from the root after setup.

```powershell
cd backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
..\.venv\Scripts\python.exe -m tests.check_public
cd ..\frontend
npm ci
npm run build
```

For live UI editing run `npm run dev` in `frontend` while the API runs on port 8000. Vite proxies API requests to the backend. The [CI workflow](.github/workflows/checks.yml) runs tests, compiles the frontend, builds Docker and checks its health endpoint.

## Practical limits

This is a portfolio application for small workspaces. Files are limited to 8 MB each and 15 files per account. Supported inputs are text PDFs up to 150 pages, DOCX, UTF-8 TXT, Markdown, CSV and the first worksheet of XLSX. Scans require OCR beforehand. Tables allow 2,000 data rows and 40 columns. Save calculated values before importing formulas. Each question is independent. History is for review. Storage is unencrypted at the application layer. Avoid confidential data.
