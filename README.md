# Enterprise AI Workspace

Ask questions about PDFs, policies and spreadsheets, then open the source behind each answer. The signed-in workspace supports **Azure OpenAI** for retrieval-augmented generation (RAG) and **hybrid search** with BM25 and MiniLM. **LangGraph** routes spreadsheet calculations directly to Python.

[**Open the live workspace**](https://enterprise-ai-workspace-ha8b.onrender.com/) · [Agensi skill](#agensi-skill) · [Sample questions](#sample-questions) · [How it works](#how-it-works) · [Run locally](#run-locally) · [Deployment guide](docs/OPERATIONS.md)

**Try Azure AI** → create an account → **Try the handbook** → send the suggested question. Expand the citation to compare the answer with section 2. You can also upload a non-sensitive document of your own. Guests can search the samples and calculate spreadsheet totals without signing in.

The hosted workspace allows up to 10 Azure requests per account and 50 across the site per UTC day. Each account can upload three files a day, up to 5 MB each. The handbook counts as a file. Documents and chats expire after 24 hours. Azure receives the question and selected passages. Use fictional data.

> **How often can I work from home?**
>
> You can work from home up to two days per week with manager approval.
>
> [People handbook.txt · Section 2](backend/samples/People%20handbook.txt#L4-L5) · Answer generated with Azure OpenAI GPT-4.1-mini

![Enterprise AI Workspace showing the document library, source selector and sample questions](docs/workspace.png)

## Sample questions

The sample workspace uses [three fictional files](backend/samples). It returns source excerpts and calculations without an account, API key or model call. Select a file in the sidebar, ask a question, then expand the source to check the result.

| Selected source | Question | What to check |
| --- | --- | --- |
| People handbook.txt | How often can I work from home? | Section 2 allows up to two days per week with manager approval. |
| [Quarterly sales.csv](backend/samples/Quarterly%20sales.csv) | Total Revenue | **450,000** across four regions. |
| Quarterly sales.csv | Average Orders | **56.25** across the same four rows. |
| [Travel policy.txt](backend/samples/Travel%20policy.txt) | How many days of annual leave do I get? | **No match**. Switch to the handbook and try again to find the 18-day policy. |

## Agensi skill

[**Policy and Spreadsheet Checks**](https://www.agensi.io/skills/policy-and-spreadsheet-checks) adapts the workspace's policy lookup and spreadsheet calculations for AI agents that can run Python 3.10+. You can try the built-in demo without uploading a file or signing in to the workspace.

> Run the hotel expense demo. Which claims exceed the nightly limit, and by how much?

The sample policy allows **₹4,500 per night** including taxes. Two of the five claims exceed the limit. **J03** is ₹600 over and **J05** is ₹250 over, for a combined excess of **₹850**.

## How it works

The [React and TypeScript interface](frontend/src/App.tsx) lets users search one file or all their files. [FastAPI](backend/app/main.py) checks document ownership and passes the selected files to a [LangGraph workflow](backend/app/ai/pipeline.py).

- **Document search.** The [parser](backend/app/parsers.py) preserves page, section and row references. LangChain splits long passages. [Retrieval](backend/app/ai/retrieval.py) ranks passages using BM25 and keyword coverage. Enabling hybrid search adds similarity scores from local MiniLM embeddings stored in [ChromaDB](backend/app/ai/vectorstores/chroma_store.py).
- **Answers and citations.** In Azure mode, the model receives the question and up to four matching passages. If retrieval finds no evidence, the workflow skips generation and returns **No match**. If a reply omits citations or cites an unknown passage, the app shows the top excerpt for review. Open the citation to verify the claim.
- **Spreadsheet calculations.** The [calculator](backend/app/ai/tables.py) uses Python's `Decimal` to compute sums, averages, minima and maxima for a named numeric column. It skips blank cells and reports the number of values used. Only whole-column operations are supported.

Signed-in users have separate document libraries and question histories. [Authentication](backend/app/auth.py) uses JWTs in HTTP-only cookies. Data is stored in SQLite by default, with PostgreSQL available via `DATABASE_URL`. Each question is evaluated independently.

## Run locally

<details>
<summary><strong>Start the workspace without an API key</strong></summary>

Use 64-bit Python 3.12 and Node.js 22 with npm. Clone the repository and run the launcher from its root.

```sh
git clone https://github.com/prachik2407/enterprise-ai-workspace.git
cd enterprise-ai-workspace
```

| Platform | Start the workspace |
| --- | --- |
| Windows | `py -3.12 start.py` or double-click `START-WINDOWS.cmd` |
| macOS or Linux | `python3.12 start.py` |

The first run creates `.venv`, installs the backend dependencies and builds the frontend. Open [the workspace](http://127.0.0.1:8000) and try the sample questions. Stop the server with **Ctrl+C** before changing modes.

</details>

<details>
<summary><strong>Configure Azure OpenAI for signed-in users</strong></summary>

Complete the local setup above. If `backend/.env` does not exist, copy [backend/.env.example](backend/.env.example) to `backend/.env`. Edit the following values there. Use the Azure OpenAI resource root and the deployment name from your Azure project.

```dotenv
PUBLIC_DEMO=false
ANSWER_MODE=azure
AZURE_OPENAI_ENDPOINT=https://<resource-name>.openai.azure.com/
AZURE_OPENAI_CHAT_DEPLOYMENT=<deployment-name>
AZURE_OPENAI_API_KEY=<your-private-key>
```

Keep the key on the backend and keep `.env` out of Git. Azure receives the question and retrieved passages. Model requests can incur charges.

Restart the launcher, sign in and upload [People handbook.txt](backend/samples/People%20handbook.txt) to your personal library. Select it and ask the remote-work question above. Look for **RAG · Azure** and expand the citation. The guest workspace always uses excerpts.

</details>

<details>
<summary><strong>Enable hybrid search with MiniLM and ChromaDB</strong></summary>

After the first local run, install the optional packages once. Start with `--semantic` each time you want hybrid search.

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-semantic.txt -c backend\requirements.lock
py -3.12 start.py --semantic
```

**macOS or Linux**

```sh
.venv/bin/python -m pip install -r backend/requirements-semantic.txt -c backend/requirements.lock
python3.12 start.py --semantic
```

The first semantic query downloads MiniLM and indexes missing passages locally. Keep the packages installed while the index is in use. With Azure and hybrid search enabled, [the health endpoint](http://127.0.0.1:8000/api/v1/health) reports `"answer_mode": "azure"` and `"semantic": true`.

</details>

<details>
<summary>Optional local generation with Ollama</summary>

With Ollama running locally, run `ollama pull qwen2.5:3b` once. Start the app with `py -3.12 start.py --ollama` on Windows or `python3.12 start.py --ollama` on macOS or Linux. Sign in to use the local model.

</details>

## Deployment and testing

The [Docker image](Dockerfile) defaults to samples only. The hosted app combines the guest demo with signed-in workspaces on one [Render service](render.yaml). Neon PostgreSQL stores accounts, parsed documents, conversations and daily usage. The server runs quantized MiniLM through ONNX Runtime and rebuilds the in-memory Chroma index on demand. See the [operations guide](docs/OPERATIONS.md) for setup, limits and recovery.

[GitHub Actions](.github/workflows/checks.yml) runs the backend tests, checks the public demo, builds the frontend and Docker image, then verifies the running container's health endpoint and homepage.

<details>
<summary>Run the checks locally after setup</summary>

From the repository root, activate `.venv` with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. Then run the following commands.

```sh
cd backend
python -m unittest discover -s tests -v
python -m tests.check_public
cd ../frontend
npm ci
npm run build
cd ..
```

To try the public configuration with Docker, stop the local server first.

```sh
docker build -t enterprise-workspace .
docker run --rm -p 127.0.0.1:8000:8000 enterprise-workspace
```

</details>

## File support and limits

- Upload up to 15 files per account, each up to 8 MB. Use non-sensitive data. The application does not encrypt stored document text.
- Text-based PDFs up to 150 pages, DOCX, TXT and Markdown are supported. Scanned PDFs require OCR before upload.
- CSV and XLSX files support up to 2,000 data rows and 40 columns. For XLSX, the app reads the first worksheet. Save formula results before importing.

[Third-party notices](THIRD_PARTY_NOTICES.md)


