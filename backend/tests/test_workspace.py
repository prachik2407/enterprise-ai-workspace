"""Run from backend with python -m unittest discover -s tests -v."""

import os
import tempfile
import unittest
import uuid
from io import BytesIO
from unittest.mock import patch

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    STORAGE_ROOT=tmp.name,
    REGISTRATION_CODE="",
    RENDER="",
    DATABASE_URL="",
    PUBLIC_DEMO="false",
    ANSWER_MODE="extract",
    SEMANTIC_SEARCH="false",
    COOKIE_SECURE="false",
    SECRET_KEY=uuid.uuid4().hex,
    PYTHON_DOTENV_DISABLED="1",
    LANGSMITH_TRACING="false",
    LANGCHAIN_TRACING_V2="false",
)

from docx import Document as Word
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from openpyxl import Workbook
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.ai import pipeline
from app.main import app, samples
from app.parsers import InvalidDocument, parse

API = "/api/v1"


def pdf_bytes(line=b"Office opens at nine."):
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=240)
    page = writer.add_blank_page(width=300, height=240)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    text = DecodedStreamObject()
    text.set_data(b"BT /F1 11 Tf 30 90 Td (" + line + b") Tj ET")
    page[NameObject("/Contents")] = text
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


class Logic(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(
            parse("guide.pdf", pdf_bytes())["chunks"][0]["location"], "Page 2"
        )
        word = Word()
        word.add_paragraph("It takes seven days.")
        buffer = BytesIO()
        word.save(buffer)
        self.assertIn(
            "seven", parse("guide.docx", buffer.getvalue())["chunks"][0]["text"]
        )
        book = Workbook()
        book.active.append(["Quantity", "Price"])
        book.active.append([2, 75])
        buffer = BytesIO()
        book.save(buffer)
        self.assertEqual(
            parse("data.xlsx", buffer.getvalue())["sheet"]["rows"], [["2", "75"]]
        )
        self.assertEqual(parse("data.csv", b"qty\n4")["sheet"]["rows"], [["4"]])
        for ext in ("txt", "md"):
            chunks = parse("notes." + ext, b"text " * 500)["chunks"]
            self.assertGreater(len(chunks), 1)
            self.assertTrue(all(len(c["text"]) <= 900 for c in chunks))

    def test_invalid(self):
        for name, data in [
            ("x.txt", b""),
            ("x.pdf", b"corrupt"),
            ("x.exe", b"123"),
            ("x.csv", b"cost,cost\n1,2"),
        ]:
            with self.assertRaises(InvalidDocument):
                parse(name, data)

    def test_examples(self):
        for question, expected in [
            ("How many days of annual leave do I get?", "18 days"),
            ("What is the hotel allowance per night?", "4,500"),
            ("What is the total revenue?", "450,000"),
            ("Average Orders", "56.25"),
            ("Minimum Orders", "43"),
            ("Maximum Orders", "71"),
        ]:
            with self.subTest(question=question):
                result = pipeline.ask(question, samples())
                self.assertIn(expected, result["answer"])
                self.assertTrue(result["sources"])

    def test_reject_unsupported_calculation(self):
        self.assertEqual(
            pipeline.ask("Total revenue for West", samples())["mode"], "Guidance"
        )
        self.assertEqual(pipeline.ask("Total Region", samples())["mode"], "Guidance")

    def test_remote_work_synonyms(self):
        for q in (
            "How often can I work from home?",
            "How frequently can I work remotely?",
            "Who approves WFH?",
            "What is the work-from-home policy?",
            "Is telecommuting allowed?",
            "Remote work",
        ):
            with self.subTest(question=q):
                result = pipeline.ask(q, samples())
                self.assertEqual(result["sources"][0]["location"], "Section 2")
                self.assertEqual(
                    result["sources"][0]["document"], "People handbook.txt"
                )
                self.assertIn(
                    "two days per week with manager approval", result["answer"]
                )

    def test_work_phrase_uses_actual_document_text(self):
        from app.database import Document

        def note(name, text):
            return Document(id=name, owner="test", **parse(name, text.encode()))

        unrelated = note(
            "rules.txt", "Work begins at nine. The home address is on file."
        )
        policy = note("new.txt", "Employees may work from home on Fridays only.")
        question = "What is the remote work policy?"
        result = pipeline.ask(question, [unrelated, policy])
        self.assertEqual(result["sources"][0]["document"], "new.txt")
        self.assertIn("Fridays only", result["answer"])
        self.assertFalse(pipeline.ask("Is WFH allowed?", [unrelated])["sources"])

    @patch("app.ai.retrieval.chroma_store.search")
    @patch("app.ai.pipeline.provider")
    def test_handbook_hybrid_search(self, provider, search):
        handbook = [samples()[0]]
        q = "How often can I work from home?"

        def reply(prompt):
            message = prompt.messages[1].content
            self.assertIn(q, message)
            self.assertIn("two days per week with manager approval", message)
            return AIMessage(
                content="Up to two days per week with manager approval [1]."
            )

        provider.return_value = RunnableLambda(reply)
        # Simulate a vector below the acceptance threshold or no vector at all.
        for scores in ({}, {"sample-0-2": 0.44}):
            search.return_value = scores
            result = pipeline.ask(q, handbook, engine="azure", semantic=True)
            self.assertEqual(result["mode"], "RAG · Azure")
            self.assertEqual(result["sources"][0]["location"], "Section 2")
            self.assertEqual(search.call_args.args[-1], q)
        search.return_value = {"sample-0-3": 0.63}
        result = pipeline.ask(
            "How much money can I spend on professional courses?",
            handbook,
            semantic=True,
        )
        self.assertEqual(result["sources"][0]["location"], "Section 3")
        self.assertIn("12,000", result["answer"])
        provider.reset_mock()
        search.return_value = {"sample-0-1": 0.44}
        result = pipeline.ask(
            "What is the company's maternity leave policy?",
            handbook,
            engine="azure",
            semantic=True,
        )
        self.assertEqual(result["mode"], "No match")
        provider.assert_not_called()

    @patch("app.ai.pipeline.provider")
    def test_no_evidence_skips_generation(self, mock):
        result = pipeline.ask("Who invented Jupiter?", samples(), engine="azure")
        self.assertFalse(result["sources"])
        mock.assert_not_called()

    @patch("app.ai.pipeline.provider")
    def test_grounded_output(self, mock):
        def respond(prompt):
            self.assertEqual(prompt.messages[0].type, "system")
            self.assertIn("18 days", prompt.messages[1].content)
            return AIMessage(content="18 days [1].")

        mock.return_value = RunnableLambda(respond)
        reply = pipeline.ask("Annual leave", samples(), engine="ollama")
        self.assertEqual(reply["mode"], "RAG · Ollama")
        self.assertEqual(reply["answer"], "18 days [1].")
        mock.return_value = RunnableLambda(
            lambda _: AIMessage(content="Incorrect [40]")
        )
        self.assertIn(
            "excerpt", pipeline.ask("Annual leave", samples(), engine="azure")["mode"]
        )


class Accounts(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.user = {
            "full_name": "Test Person",
            "email": uuid.uuid4().hex + "@example.org",
            "password": uuid.uuid4().hex,
        }

    def register(self):
        res = self.client.post(API + "/auth/register", json=self.user)
        self.assertEqual(res.status_code, 201, res.text)
        self.assertIn("httponly", res.headers["set-cookie"].lower())
        self.assertNotIn("password", res.text)

    def send(self):
        return self.client.post(
            API + "/documents/upload",
            files={"file": ("notes.txt", b"Project Cedar launches on Monday.")},
        )

    def test_registration_code(self):
        with patch("app.config.INVITE", "local-test-invite"):
            self.assertEqual(
                self.client.post(API + "/auth/register", json=self.user).status_code,
                403,
            )
            self.user["code"] = "local-test-invite"
            self.register()

    def test_auth(self):
        self.assertEqual(self.client.get(API + "/documents").status_code, 401)
        self.register()
        self.assertEqual(
            self.client.post(API + "/auth/register", json=self.user).status_code, 409
        )
        token = self.client.cookies["eaw_session"]
        self.client.post(API + "/auth/logout", json={})
        self.client.cookies.set("eaw_session", token)
        self.assertEqual(self.client.get(API + "/auth/me").status_code, 401)
        self.client.cookies.clear()
        self.assertEqual(
            self.client.post(
                API + "/auth/login", json={**self.user, "password": "wrongpass"}
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(API + "/auth/login", json=self.user).status_code, 200
        )
        self.assertEqual(
            self.client.get(API + "/auth/me").json()["email"], self.user["email"]
        )

    def test_upload_history_delete(self):
        self.register()
        doc = self.send().json()
        self.assertEqual(self.send().status_code, 409)
        path = API + "/documents/" + doc["id"]
        self.assertEqual(
            self.client.get(path).json()["passages"][0]["location"], "Section 1"
        )
        ans = self.client.post(
            API + "/chat/ask",
            json={"question": "When does Cedar launch?", "document_id": doc["id"]},
        )
        self.assertIn("Monday", ans.json()["answer"])
        self.assertEqual(len(self.client.get(API + "/chat/history").json()), 1)
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertEqual(self.client.get(API + "/chat/history").json(), [])
        self.assertEqual(self.client.get(API + "/documents").json(), [])

    @patch("app.ai.pipeline.provider")
    def test_project_question(self, provider):
        self.register()
        for name, line in (
            (
                "portfolio.pdf",
                b"OrbitNotes - Developed a web app using React and SQLite.",
            ),
            ("other.pdf", b"OtherApp - Developed using web technologies and Java."),
        ):
            upload = self.client.post(
                API + "/documents/upload", files={"file": (name, pdf_bytes(line))}
            )
            self.assertEqual(upload.status_code, 201)

        def ask(question):
            response = self.client.post(API + "/chat/ask", json={"question": question})
            self.assertEqual(response.status_code, 200)
            return response.json()

        question = "Which technologies did I use to develop OrbitNotes?"
        for q in (question, "What was OrbitNotes built with?", "OrbitNotes tech stack"):
            reply = ask(q)
            self.assertIn("SQLite", reply["answer"])
            self.assertEqual(reply["sources"][0]["location"], "Page 2")

        def respond(prompt):
            context = prompt.messages[1].content
            self.assertIn("React and SQLite", context)
            self.assertNotIn("OtherApp", context)
            return AIMessage(content="React and SQLite [1].")

        with patch("app.config.ENGINE", "azure"):
            self.assertEqual(
                ask(question.replace("OrbitNotes", "AbsentApp"))["mode"], "No match"
            )
            provider.assert_not_called()
            provider.return_value = RunnableLambda(respond)
            result = ask(question)
            self.assertEqual(result["mode"], "RAG · Azure")
            self.assertEqual(result["sources"][0]["document"], "portfolio.pdf")
            provider.assert_called_once_with("azure")

    def test_isolation(self):
        self.register()
        doc = self.send().json()
        self.user["email"] = uuid.uuid4().hex + "@example.org"
        self.register()
        path = API + "/documents/" + doc["id"]
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.delete(path).status_code, 404)
        self.assertEqual(
            self.client.post(
                API + "/chat/ask", json={"question": "Cedar", "document_id": doc["id"]}
            ).status_code,
            404,
        )
        self.assertEqual(self.client.get(API + "/documents").json(), [])
        self.assertEqual(
            self.client.post(API + "/demo/chat/ask", json={"question": "Cedar"}).json()[
                "sources"
            ],
            [],
        )

    def test_limits_and_clear(self):
        self.register()
        self.assertEqual(
            self.client.post(
                API + "/documents/upload",
                files={"file": ("big.txt", b"x" * (8 * 1024**2 + 1))},
            ).status_code,
            413,
        )
        self.assertEqual(
            self.client.post(
                API + "/documents/upload", files={"file": ("bad.bin", b"data")}
            ).status_code,
            422,
        )
        self.send()
        self.client.post(API + "/chat/ask", json={"question": "Cedar"})
        self.assertEqual(self.client.delete(API + "/chat/history").status_code, 204)
        self.assertEqual(self.client.get(API + "/chat/history").json(), [])
        self.assertEqual(len(self.client.get(API + "/documents").json()), 1)


if __name__ == "__main__":
    unittest.main()
