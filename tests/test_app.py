import asyncio
import sys
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.main import app, on_startup


async def run_smoke_tests():
    on_startup()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Health check
        r = await client.get("/api/health")
        assert r.status_code == 200, r.text

        # 2. Register isolated test student and log in
        test_email = f"test_{uuid.uuid4().hex[:6]}@example.com"
        reg = await client.post(
            "/api/auth/register",
            json={"name": "Test Student", "email": test_email, "password": "testpass123"},
        )
        assert reg.status_code == 200, reg.text
        login = await client.post("/api/auth/login", json={"email": test_email, "password": "testpass123"})
        assert login.status_code == 200, login.text
        hdr = {"Authorization": f"Bearer {login.json()['token']}"}

        # 3. Upload real syllabus, notes, and past paper files
        syllabus_bytes = b"# Syllabus\n1. Thermodynamics: First law, entropy, heat engines\n- Internal energy and work\n2. Optics: Reflection, refraction, Snell law\n"
        notes_bytes = b"--- Page 1 ---\n# Thermodynamics\nThe First Law of Thermodynamics states that energy is conserved: delta U equals Q minus W. Entropy measures molecular disorder in a closed system.\n--- Page 2 ---\n# Optics\nSnell's Law relates the angle of incidence and angle of refraction through refractive indices n1 and n2. Convex lenses converge parallel light rays to a focal point.\n"
        paper_bytes = b"Q1. State the First Law of Thermodynamics and define internal energy.\nQ2. Apply Snell's Law to calculate the angle of refraction.\n"

        for fname, dtype, content in [
            ("syllabus.txt", "syllabus", syllabus_bytes),
            ("notes.txt", "notes", notes_bytes),
            ("past_paper.txt", "past_paper", paper_bytes),
        ]:
            up = await client.post(
                "/api/materials/upload",
                data={"doc_type": dtype},
                files={"file": (fname, content, "text/plain")},
                headers=hdr,
            )
            assert up.status_code == 200, up.text

        # 4. Build Topic Map
        tmap = await client.post("/api/topics/build", headers=hdr)
        assert tmap.status_code == 200, tmap.text
        topics = tmap.json()["topics"]
        assert len(topics) >= 2, topics

        # 5. Generate & Submit Quiz
        qres = await client.post(
            "/api/quiz/generate",
            json={"questions_per_topic": 1, "include_short_answer": False},
            headers=hdr,
        )
        assert qres.status_code == 200, qres.text
        qdata = qres.json()
        assert len(qdata["questions"]) >= 1

        sres = await client.post(
            f"/api/quiz/{qdata['attempt_id']}/submit",
            json={
                "answers": [
                    {"question_id": q["id"], "answer": q["options"][0] if q["options"] else "energy"}
                    for q in qdata["questions"]
                ]
            },
            headers=hdr,
        )
        assert sres.status_code == 200, sres.text

        # 6. Gap Report, Revision Plan, Grounded Explain & Refusal
        gap = (await client.get("/api/gap-report", headers=hdr)).json()
        assert gap["summary"]["total_topics"] >= 2
        plan = (await client.get("/api/revision-plan", headers=hdr)).json()
        assert len(plan["schedule"]) == 5

        chat = await client.post(
            "/api/chat/explain",
            json={"question": "What does the First Law of Thermodynamics state?", "topic_name": "Thermodynamics"},
            headers=hdr,
        )
        assert chat.status_code == 200, chat.text
        assert len(chat.json()["citations"]) >= 1

        refusal = await client.post(
            "/api/chat/explain",
            json={"question": "Who won the 2022 FIFA World Cup?"},
            headers=hdr,
        )
        assert refusal.status_code == 200
        assert refusal.json()["generation_mode"] == "grounded_refusal"
        print("ALL BACKEND TESTS PASSED!")


if __name__ == "__main__":
    asyncio.run(run_smoke_tests())
