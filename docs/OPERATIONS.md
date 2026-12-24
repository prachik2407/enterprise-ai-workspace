# Deployment and troubleshooting

## Deploy the sample workspace

The [Blueprint](../render.yaml) defines one Docker web service. The image defaults to `PUBLIC_DEMO=true`. This exposes only the three fictional samples. Guest conversations stay in the browser tab until refresh.

1. On Render, connect the GitHub repository under **New → Blueprint**. Select the branch containing the root `render.yaml`. For an existing Blueprint, use its current web service.
2. Review the plan and deploy. Open the assigned HTTPS URL, then check `/api/v1/health` for `"public_demo":true`. Select the sales file and ask **Total Revenue**. Expect **450,000**.
3. A [free service](https://render.com/docs/free) can sleep when idle. Allow time for it to wake before a demo. Local files on the container are temporary.

## Enable signed-in Azure RAG on the same service

Create a dedicated PostgreSQL database, preferably in the service region. In Render, open the service's **Environment** page. Set the following values there. Keep all credentials out of source control, screenshots, client code and build arguments.

| Variable | Setting |
| --- | --- |
| `DATABASE_URL` | Pooled Neon PostgreSQL connection URL with `sslmode=require` or stronger. The owner must be able to create tables in the new database. |
| `SECRET_KEY` | A persistent random signing secret. Generate privately with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `COOKIE_SECURE` | `true` for HTTPS, supplied by the Blueprint |
| `ALLOW_SIGNUPS` | `true` for open registration. Set a random `REGISTRATION_CODE` of at least 16 characters to require invitations. Existing accounts keep access. |
| `ANSWER_MODE` · `SEMANTIC_SEARCH` | `azure` · `true` |
| `AZURE_OPENAI_ENDPOINT` | HTTPS resource root, e.g. `https://<resource-name>.openai.azure.com/` |
| `AZURE_OPENAI_CHAT_DEPLOYMENT` | Azure deployment name for a chat model such as GPT-4.1-mini |
| `AZURE_OPENAI_API_KEY` | Private API key from that same resource |
| `AI_DAILY_LIMIT` | `50` by default. Use `0` to pause generation and keep search, accounts and calculations available. |
| `PUBLIC_DEMO` | Set to `false` last and deploy. Set back to `true` and redeploy for samples only. |

Render enables the hosted safeguards automatically. The app creates four tables with the `eaw_portfolio_` prefix. The Docker build verifies pinned MiniLM files. Signed-in search uses BM25, ONNX MiniLM and a temporary Chroma index rebuilt from PostgreSQL. After deployment, check for `portfolio: true`, `answer_mode: azure`, `semantic: true` and `public_demo: false` in the health response. That checks configuration. To test Azure itself, register, choose **Try the handbook**, send the question and verify **RAG · Azure** and the source. Log in again to verify history.

## Usage and data handling

- Each UTC day allows 30 registrations, 60 uploads and 50 Azure attempts across the service by default. Each account gets 10 Azure attempts and three uploads per UTC day, with at most three files at a time and 5 MB per file. The example handbook counts as an upload. The server also limits short bursts of requests.
- A model request reserves capacity before dispatch, including on timeout. Each reply is limited to 240 output tokens. Limits apply to this deployment only. Azure usage can cost money. Guest requests, spreadsheet calculations and questions with no retrieved evidence skip Azure. When capacity runs out or Azure fails, the app labels and shows the matching source excerpt.
- The app stores extracted text and tables. Files and chats expire after 24 hours. History holds at most 50 exchanges per account. Expired data is cleaned up at startup, every 15 minutes while running and on selected account operations. Physical cleanup can be delayed while the service sleeps. Deleting a document also removes chats that cite it. **How it works → Delete account** removes the signed-in user's account, files and chats. Usage counters expire separately.
- Use fictional, non-sensitive files. Questions and retrieved text go to Azure. This portfolio app has no email verification, password recovery or malware scanner. Use a unique password. Review provider retention policies before working with real company data.

## Local Docker smoke test

```shell
docker build -t enterprise-workspace .
docker run --rm -p 127.0.0.1:8000:8000 enterprise-workspace
```

Open [localhost](http://127.0.0.1:8000). The container runs the sample-only profile. Private local use is simpler with the Python launcher.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Python not found | Install 64-bit Python 3.12 with the Windows launcher. Reopen VS Code and check `py -3.12 --version`. |
| Port already in use | Stop the previous terminal with Ctrl+C or run `$env:PORT="8001"` in PowerShell before starting. Open that port in the browser. |
| Blank page after changing React | Use Node 22 and run `py -3.12 start.py --build` from the repository root. |
| Login disappears after restart | The default signing key changes on restart. Sign in again or set a persistent random SECRET_KEY. Signing in elsewhere also replaces the previous session. |
| Login disappears immediately | For plain HTTP on a local laptop set COOKIE_SECURE=false. Keep it true over hosted HTTPS. |
| RAG mode is missing | The sample workspace always uses excerpts. Sign in, upload a file and check the mode badge and health endpoint. |
| Model request fails | Check `ollama list`, confirm the local service is running, or check the Azure deployment name and endpoint. On Render, check the service logs for the error type and verify the Azure quota. |
| Missing vector packages | Install the optional requirements into the project's own virtual environment. The first MiniLM query needs network access to download model weights. |
| Duplicate document | Same-content uploads are rejected within the same account even under a different name. |
| Cannot find a phrase | Check the extracted text in Document library, the file filter and the spelling. Try an explicit noun or enable semantic search. |
| GitHub check fails | Read the failed step in Actions before merging. Keep the previous branches and fix the review branch. |
