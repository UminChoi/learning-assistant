import json

from app.cli import main
from app.graph import check
from app.graph.generate import build_graph, render_prompt
from app.graph.render import render_preview, render_report
from app.graph.store import load_graph, save_graph
from app.ingest import Document, load_file
from app.llm import LLMClient
from app.mock_llm import MockClient

from .conftest import SAMPLE


class ScriptedClient(LLMClient):
    """정해 둔 응답을 돌려주는 LLM. LLM이 틀린 값을 줄 때 검사가 잡는지 본다."""
    name = "scripted"
    model = "scripted"

    def __init__(self, structure: dict, items: dict[str, list[dict]] | None = None, fail: set[str] = frozenset()):
        super().__init__()
        self.structure, self.items, self.fail = structure, items or {}, fail
        self.prompts: list[tuple[str, str]] = []

    def _complete_json(self, task, system, user, schema, context):
        self.prompts.append((task, user))
        if task == "structure":
            return self.structure, {}
        title = context["concept"]["title"]
        if title in self.fail:
            raise RuntimeError("일부러 실패")
        return {"items": self.items.get(title, [])}, {}


DOC = Document(title="테스트 자료", pages=[
    "프로세스는 실행 중인 프로그램이다. 프로그램은 디스크에 저장된 실행 파일이다.\n\n"
    "문맥 교환은 CPU가 다른 프로세스로 넘어갈 때 상태를 저장하고 복원하는 일이다. "
    "문맥 교환 중에는 실제 작업을 하지 못하므로 오버헤드가 생긴다."
])


def _item(statement, quote, chunk="c1", kind="definition", core=True):
    return {"statement": statement, "kind": kind, "core": core, "chunk_id": chunk, "quote": quote}


def test_structure_ids_invalid_refs_and_cycles():
    raw = {
        "topics": [{"key": "a", "title": "기초"}],
        "concepts": [
            {"key": "k1", "topic_key": "a", "title": "프로세스", "summary": "s", "prerequisites": ["k2"], "chunk_ids": ["c1", "c9"]},
            {"key": "k2", "topic_key": "a", "title": "문맥 교환", "summary": "s", "prerequisites": ["k1", "k2", "k7"], "chunk_ids": ["c1"]},
            {"key": "k3", "topic_key": "zz", "title": "기타 개념", "summary": "s", "prerequisites": [], "chunk_ids": []},
        ],
    }
    topics, concepts, warnings = check.normalize_structure(raw, ["c1"])
    assert [c["id"] for c in concepts] == ["n1", "n2", "n3"]
    assert concepts[0]["chunk_ids"] == ["c1"]                       # 없는 c9 제거
    # n1→n2 를 먼저 받아들였으므로, n2→n1 은 순환이라 제거. 자기 자신·없는 key 도 제거
    assert concepts[0]["prerequisites"] == ["n2"]
    assert concepts[1]["prerequisites"] == []
    assert concepts[2]["topic_id"] == "t2" and topics[1]["title"] == "기타"
    assert any("순환" in w for w in warnings)
    assert any("근거 구간 없음" in w for w in warnings)


def test_longer_cycle_is_broken():
    concepts = [
        {"id": "n1", "title": "a", "prerequisites": ["n3"]},
        {"id": "n2", "title": "b", "prerequisites": ["n1"]},
        {"id": "n3", "title": "c", "prerequisites": ["n2"]},
    ]
    check.remove_cycles(concepts)
    assert concepts[0]["prerequisites"] == ["n3"]
    assert concepts[1]["prerequisites"] == ["n1"]
    assert concepts[2]["prerequisites"] == []                       # n3→n2→n1→n3 순환을 끊는다


def test_quote_verification():
    texts = {"c1": "프로세스는  실행 중인\n프로그램이다.", "c2": "문맥 교환은 비용이 든다."}
    concept = {"id": "n1", "title": "x", "chunk_ids": ["c1"]}
    items, warnings = check.check_items(concept, [
        _item("공백이 달라도 찾는다", "“프로세스는 실행 중인 프로그램이다.”"),
        _item("다른 구간에 있으면 구간을 고친다", "문맥 교환은 비용이 든다", chunk="c1", kind="principle"),
        _item("없는 인용은 표시만 한다", "원문에 없는 문장", kind="procedure", core=False),
        _item("공백이 달라도 찾는다", "중복 문장은 버린다"),
    ], texts)
    assert [i["id"] for i in items] == ["n1.1", "n1.2", "n1.3"]
    assert [i["source"]["verified"] for i in items] == [True, True, False]
    assert items[1]["source"]["chunk_id"] == "c2"
    assert [i["required_mode"] for i in items] == ["recall", "explain", "apply"]
    assert "rubric" not in items[0]                                  # rubric 은 출제할 때 만든다
    assert any("구간 정정" in w for w in warnings)


def test_build_graph_with_scripted_llm():
    structure = {
        "topics": [{"key": "a", "title": "프로세스"}],
        "concepts": [
            {"key": "k1", "topic_key": "a", "title": "프로세스 개념", "summary": "실행 중인 프로그램", "prerequisites": [], "chunk_ids": ["c1"]},
            {"key": "k2", "topic_key": "a", "title": "문맥 교환", "summary": "상태 저장·복원", "prerequisites": ["k1"], "chunk_ids": ["c1"]},
            {"key": "k3", "topic_key": "a", "title": "실패 개념", "summary": "-", "prerequisites": [], "chunk_ids": ["c1"]},
        ],
    }
    items = {
        "프로세스 개념": [_item("프로세스는 실행 중인 프로그램이다", "프로세스는 실행 중인 프로그램이다."),
                     _item("프로그램은 디스크의 실행 파일이다", "프로그램은 디스크에 저장된 실행 파일이다")],
        "문맥 교환": [_item("문맥 교환 중에는 오버헤드가 생긴다", "실제 작업을 하지 못하므로 오버헤드가 생긴다", kind="principle")],
    }
    llm = ScriptedClient(structure, items, fail={"실패 개념"})
    graph = build_graph(DOC, llm, note_id="test-note", max_workers=2)

    st = graph["checks"]["stats"]
    assert st["concepts"] == 3 and st["items"] == 3 and st["verified_items"] == 3
    assert graph["checks"]["failed_concepts"] == ["n3"]
    assert graph["concepts"][1]["prerequisites"] == ["n1"]
    assert [i["id"] for i in graph["items"]] == ["n1.1", "n1.2", "n2.1"]      # 개념 순서대로
    # 항목 프롬프트에는 그 개념의 구간만, 구조 프롬프트에는 모든 구간이 들어간다
    structure_prompt = next(u for t, u in llm.prompts if t == "structure")
    assert '<chunk id="c1" page="1">' in structure_prompt
    assert any(w.startswith("n2 문맥 교환: 핵심 항목 1개") for w in graph["checks"]["warnings"])

    path = save_graph(graph)
    assert load_graph("test-note") == json.loads(path.read_text(encoding="utf-8"))


def test_preview_shows_concepts_only():
    llm = MockClient()
    graph = build_graph(load_file(SAMPLE), llm, note_id="mock-note")
    html = render_preview(graph)
    assert "<svg" in html and graph["concepts"][0]["title"] in html
    for it in graph["items"]:                                        # 항목 문장은 그래프 뷰에 없다
        assert it["statement"] not in html
    report = render_report(graph)
    assert graph["items"][0]["statement"] in report and "인용 못 찾음" in report


def test_prompt_placeholders_do_not_touch_braces_in_source():
    _, user = render_prompt("structure", title="T", chunks="원문에 {title} 과 {x} 가 있다")
    assert "원문에 {title} 과 {x} 가 있다" in user and user.startswith("자료 제목: T")


def test_cli_build_with_mock(isolated_data_dir, capsys):
    assert main(["build", str(SAMPLE), "--provider", "mock"]) == 0
    out = capsys.readouterr().out
    assert "완료" in out
    notes = list((isolated_data_dir / "notes").iterdir())
    assert len(notes) == 1
    assert {p.name for p in notes[0].iterdir()} == {"graph.json", "preview.html", "report.md"}
    log = (isolated_data_dir / "llm_calls.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(log) >= 2 and json.loads(log[0])["task"] == "structure"
