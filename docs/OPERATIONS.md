# Deployment and troubleshooting

## Public portfolio demo

The included Docker image defaults to `PUBLIC_DEMO=true`. Only the three fixed samples can be queried. A visitor cannot register an account, upload a file, read a personal history or trigger a model bill. The guest conversation is kept in the browser tab until refresh.

1. Push the source and merge your reviewed branch into the branch you want Render to deploy.
2. In the [Render dashboard](https://dashboard.render.com/) choose **New → Blueprint**. Connect GitHub and choose the repository and branch containing the root `render.yaml`. Authorize only the repository you want to use.
3. Review the plan before confirming. This blueprint requests one free Docker web service and no database or disk. If your account cannot use a free instance, review the quote before accepting any charge. Change the service name if necessary.
4. Alternatively use **New → Web Service**, select the repository, choose **Docker**, keep the root at the repository top level, choose `./Dockerfile`, set `PUBLIC_DEMO=true`, choose the Free plan if available and set the health path to `/api/v1/health`. Use one deployment method.
5. Open the assigned HTTPS URL in a private browser window. At `/api/v1/health`, look for `"public_demo":true`. Open the homepage and test the leave and revenue examples. Only after both work, add the actual URL to the GitHub About field and your CV.

[Free services](https://render.com/docs/free) can sleep after 15 minutes without traffic and lose local changes on spin-down, restart or redeployment. Open the demo before an interview. The sample documents are part of the image. They reload on startup.

## Private hosted RAG

Use a **separate service** for this mode so that the public sample link remains independent. The following is an optional configuration for a limited, trusted audience. Hosted resources and LLM calls may cost money.

- Create a Docker web service manually from the same repository. Use HTTPS and a separate persistent PostgreSQL database. Set the connection string as `DATABASE_URL` using the dashboard's secret settings. Use the provider's required TLS configuration. Do not use a production database for this demo.
- Set `PUBLIC_DEMO=false`, `COOKIE_SECURE=true`, `SEMANTIC_SEARCH=false` and `ANSWER_MODE=azure`. Add the three Azure variables from the README. Keep them server-side. The bundled Docker image uses BM25 retrieval and omits the optional local machine-learning libraries.
- Generate **two separate random values** by running `py -3.12 -c "import secrets; print(secrets.token_urlsafe(48))"` twice locally. Save one in `SECRET_KEY` and the other in `REGISTRATION_CODE`. The latter must be at least 16 characters on Render. Give it only to people allowed to create accounts. Changing the code affects future registrations. Existing accounts remain.
- Test registration with a wrong code first. Register using the real code, upload fictional data, ask a question, inspect the numbered citation and delete the test file. Restart and confirm the account persists. Verify the actual bill and provider limits. Do not publish credentials in screenshots.
- Keep public traffic on the sample service. Before broader use, add request throttling, cost limits, malware scanning, isolated parsing, database backups, audit logs, account recovery, schema migrations and a privacy review.

The Ollama default address points to the machine hosting FastAPI. A cloud server cannot reach a laptop through that address. Never expose the laptop's Ollama port to the internet.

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
| Model request fails | Check `ollama list`, confirm the local service is running, or check the Azure deployment name and endpoint. Retry with semantic search disabled to isolate a model installation problem. |
| Missing vector packages | Install the optional requirements into the project's own virtual environment. The first MiniLM query needs network access to download model weights. |
| Duplicate document | Same-content uploads are rejected within the same account even under a different name. |
| Cannot find a phrase | Check the extracted text in Document library, the file filter and the spelling. Try an explicit noun or enable semantic search. |
| GitHub check fails | Read the failed step in Actions before merging. Keep the previous branches and fix the review branch. |
