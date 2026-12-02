from app.ingest import Document, chunk_document, load_file

from .conftest import SAMPLE


def test_paragraph_boundaries_and_max_length():
    paras = [("가" * 250) + "." for _ in range(6)]
    doc = Document(title="t", pages=["\n\n".join(paras)])
    chunks = chunk_document(doc, min_len=300, max_len=800)
    assert all(len(c.text) <= 800 for c in chunks)
    # 문단은 쪼개지지 않는다: 각 구간은 온전한 문단들로 이루어진다
    for c in chunks:
        for part in c.text.split("\n\n"):
            assert part in paras
    assert "".join(c.text.replace("\n\n", "") for c in chunks) == "".join(paras)


def test_long_paragraph_split_at_sentence():
    sentence = "프로세스는 실행 중인 프로그램이다. "
    text = sentence * 60                       # 한 문단, 약 1200자
    chunks = chunk_document(Document(title="t", pages=[text]), max_len=400)
    assert len(chunks) >= 3
    assert all(len(c.text) <= 400 for c in chunks)
    assert all(c.text.endswith("다.") for c in chunks)


def test_chunks_do_not_cross_pages_and_keep_page_numbers():
    doc = Document(title="t", pages=["첫 쪽 내용입니다.", "둘째 쪽 내용입니다."], source_type="pdf")
    chunks = chunk_document(doc)
    assert [(c.id, c.page) for c in chunks] == [("c1", 1), ("c2", 2)]


def test_heading_starts_new_chunk_when_current_is_long_enough():
    body = "내용 문장입니다. " * 40                  # 약 400자
    text = f"# 가\n{body}\n\n# 나\n{body}"
    chunks = chunk_document(Document(title="t", pages=[text]), min_len=300, max_len=1000)
    assert len(chunks) == 2
    assert chunks[1].text.startswith("# 나")


def test_sample_file_loads():
    doc = load_file(SAMPLE)
    chunks = chunk_document(doc)
    assert len(chunks) >= 2
    assert chunks[0].text.startswith("# 운영체제")
