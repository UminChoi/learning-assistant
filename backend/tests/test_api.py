"""API 전체 흐름 — mock LLM, 임시 data 폴더."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import api, learner, notes
from app.mock_llm import MockClient

from .conftest import SAMPLE


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api, "_llm", MockClient())
    # 업로드한 자료의 지도 생성을 테스트에서는 바로(같은 스레드에서) 한다
    original = notes.create_from_upload
    monkeypatch.setattr(notes, "create_from_upload",
                        lambda f, name, data, title=None: original(lambda: MockClient(), name, data, title, background=False))
    return TestClient(api.app)


@pytest.fixture
def note_id(client):
    r = client.post("/api/notes/sample")
    assert r.status_code == 201
    return r.json()["id"]


def test_upload_builds_map(client):
    data = SAMPLE.read_bytes()
    r = client.post("/api/notes", files={"file": ("os.md", data, "text/markdown")}, data={"title": "운영체제"})
    assert r.status_code == 201, r.text
    nid = r.json()["id"]
    note = client.get(f"/api/notes/{nid}").json()
    assert note["status"] == "ready" and note["title"] == "운영체제"
    assert note["progress"]["core_items"] > 0
    assert [n["id"] for n in client.get("/api/notes").json()] == [nid]


def test_upload_rejects_bad_files(client):
    assert client.post("/api/notes", files={"file": ("a.docx", b"x", "application/octet-stream")}).status_code == 400
    assert client.post("/api/notes", files={"file": ("a.txt", b"", "text/plain")}).status_code == 400


def test_graph_shows_concepts_only(client, note_id):
    g = client.get(f"/api/notes/{note_id}/graph").json()
    assert len(g["concepts"]) == 10
    assert all(c["state"] == "unconfirmed" for c in g["concepts"])
    assert "items" not in g and "statement" not in str(g)


def test_start_quiz_hides_answers_until_submitted(client, note_id):
    q = client.post(f"/api/notes/{note_id}/start-quiz").json()
    assert 1 <= len(q["questions"]) <= 5
    assert "answer_index" not in q["questions"][0]
    # 다시 열면 같은 시작 문제
    assert client.post(f"/api/notes/{note_id}/start-quiz").json()["id"] == q["id"]
    answers = {qq["qid"]: 0 for qq in q["questions"]}
    answers[q["questions"][-1]["qid"]] = -1                      # 모르겠어요
    done = client.post(f"/api/activities/{q['id']}/answer", json={"answers": answers}).json()
    assert done["status"] == "done" and done["result"]["correct"] == len(answers) - 1
    assert "answer_index" in done["questions"][0]
    feed = client.get(f"/api/notes/{note_id}/feed").json()
    states = set(feed["concept_states"].values())
    assert "confirming" in states                                 # 객관식은 확인 중까지만
    assert "mastered" not in states
    assert 1 <= len(feed["recommendations"]) <= 3


def test_start_quiz_requires_all_answers(client, note_id):
    q = client.post(f"/api/notes/{note_id}/start-quiz").json()
    r = client.post(f"/api/activities/{q['id']}/answer", json={"answers": {}})
    assert r.status_code == 400


def test_lesson_explain_chat_check(client, note_id):
    a = client.post(f"/api/notes/{note_id}/activities", json={"kind": "lesson", "concept_id": "n5"}).json()
    text = client.post(f"/api/activities/{a['id']}/explain").text
    assert "핵심" in text
    assert client.get(f"/api/activities/{a['id']}").json()["explanation"] == text     # 저장됨
    reply = client.post(f"/api/activities/{a['id']}/chat", json={"message": "오버헤드가 뭐예요?"}).text
    assert reply
    a = client.post(f"/api/activities/{a['id']}/check").json()
    assert a["check"]["prompt"] and a["check"]["hints"] == [] and a["check"]["hints_left"] == 2
    a = client.post(f"/api/activities/{a['id']}/hint").json()
    assert len(a["check"]["hints"]) == 1
    assert client.post(f"/api/activities/{a['id']}/answer", json={"text": "  "}).status_code == 400
    done = client.post(f"/api/activities/{a['id']}/answer", json={"text": "상태를 PCB에 저장하고 불러온다"}).json()
    assert done["result"]["results"][0]["outcome"] == "correct" and done["result"]["aided"] is True


def test_recall_teach_apply(client, note_id):
    r = client.post(f"/api/notes/{note_id}/activities", json={"kind": "recall", "concept_id": "n4"}).json()
    assert r["item_count"] == 4 and "results" not in str(r["result"] or "")
    done = client.post(f"/api/activities/{r['id']}/answer", json={"text": "생성 준비 실행 대기 종료 상태가 있다"}).json()
    assert done["result"]["recalled"] == 2 and done["result"]["total"] == 4

    t = client.post(f"/api/notes/{note_id}/activities", json={"kind": "teach", "concept_id": "n5"}).json()
    assert t["history"][0]["role"] == "assistant"
    assert client.post(f"/api/activities/{t['id']}/finish").status_code == 400          # 설명 전에는 평가 불가
    for _ in range(3):
        assert client.post(f"/api/activities/{t['id']}/reply", json={"message": "PCB에 저장해요"}).status_code == 200
    assert client.post(f"/api/activities/{t['id']}/reply", json={"message": "더"}).status_code == 400   # 꼬리 질문 2번 + 마무리 1번
    t = client.get(f"/api/activities/{t['id']}").json()
    assert t["follow_ups_left"] == 0 and t["can_reply"] is False
    t = client.post(f"/api/activities/{t['id']}/finish").json()
    assert t["status"] == "done" and {r["outcome"] for r in t["result"]["results"]} == {"partial"}

    p = client.post(f"/api/notes/{note_id}/activities", json={"kind": "apply", "concept_id": "n8"}).json()
    assert p["problem"] and "model_answer" not in p
    done = client.post(f"/api/activities/{p['id']}/answer", json={"text": "시간 할당량을 늘린다"}).json()
    assert done["result"]["results"] and done["result"]["aided"] is False

    feed = client.get(f"/api/notes/{note_id}/feed").json()
    assert [a["kind"] for a in feed["activities"]] == ["recall", "teach", "apply"]
    assert feed["activities"][0]["concept_title"]


def test_unknown_concept_is_400(client, note_id):
    r = client.post(f"/api/notes/{note_id}/activities", json={"kind": "recall", "concept_id": "n99"})
    assert r.status_code == 400


# ── 항목 상태 규칙 ─────────────────────────────────────────

def _a(outcome, mode="recall", minutes=0, aided=False):
    t = datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(minutes=minutes)
    return {"outcome": outcome, "mode": mode, "aided": aided, "created_at": t.isoformat()}


ITEM_RECALL = {"required_mode": "recall"}
ITEM_EXPLAIN = {"required_mode": "explain"}


def test_item_state_rules():
    s = learner.item_state
    assert s(ITEM_RECALL, []) == "unconfirmed"
    assert s(ITEM_RECALL, [_a("correct", "recognize")]) == "confirming"
    # 두 번 성공해도 간격이 없으면 확인 중
    assert s(ITEM_RECALL, [_a("correct"), _a("correct", minutes=5)]) == "confirming"
    assert s(ITEM_RECALL, [_a("correct"), _a("correct", minutes=60)]) == "mastered"
    # 객관식·도움받은 성공은 세지 않는다
    assert s(ITEM_RECALL, [_a("correct", "recognize"), _a("correct", "recognize", 60)]) == "confirming"
    assert s(ITEM_RECALL, [_a("correct", aided=True), _a("correct", minutes=60)]) == "confirming"
    # 마지막 시도가 실패면 숙달 아님
    assert s(ITEM_RECALL, [_a("correct"), _a("correct", minutes=60), _a("partial", minutes=70)]) == "confirming"
    # 연속 두 번 실패 → 약점 (그 전 성공과 무관)
    assert s(ITEM_RECALL, [_a("correct"), _a("correct", minutes=60), _a("wrong", minutes=70),
                           _a("missing", minutes=80)]) == "weak"
    # 설명 항목은 떠올리기로는 숙달 안 됨, 적용(더 강한 방식)으로는 됨
    assert s(ITEM_EXPLAIN, [_a("correct"), _a("correct", minutes=60)]) == "confirming"
    assert s(ITEM_EXPLAIN, [_a("correct", "explain"), _a("correct", "apply", 60)]) == "mastered"
