import asyncio
from io import BytesIO
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.knowledge.extract import KnowledgeError, chunks
from backend.knowledge.service import Knowledge
from backend.knowledge.store import KnowledgeStore


def test_persistent_notes_and_versioned_document(tmp_path):
    store = KnowledgeStore(tmp_path)
    store.note("remember", "Delivery on Friday")
    for word in (b"azalea", b"magnolia"):
        store.ingest("garden.txt", word, chunks("garden.txt", word))
    reopened = KnowledgeStore(tmp_path)
    assert reopened.note("notes") == [{"id": 1, "text": "Delivery on Friday"}]
    assert len(reopened.documents()) == 2
    assert reopened.search('"azalea" OR *')[0]["text"] == "azalea"
    reopened.remove(reopened.search("magnolia")[0]["document_id"])
    assert reopened.search("magnolia") == []
    assert reopened.search("azalea")


def test_bounded_extraction():
    with pytest.raises(KnowledgeError, match="filename"):
        chunks("../example.txt", b"example")
    with pytest.raises(KnowledgeError, match="UTF"):
        chunks("example.txt", b"\x81")
    assert chunks("example.txt", "été".encode("utf-16")) == [("part 1", "été")]


def test_semantic_retrieval_matches_embedding_model(tmp_path):
    store = KnowledgeStore(tmp_path)
    for name, model, vector in (("match.txt", "first", [1, 0]), ("other.txt", "second", [1, 0])):
        content = b"The observatory code is Marigold."
        store.ingest(name, content, chunks(name, content), (model, [vector]))
    assert store.search("stargazing passphrase") == []
    assert [row["name"] for row in store.search("stargazing passphrase", ("first", [1, 0]))] == ["match.txt"]


def test_docx_and_pdf():
    docx = pytest.importorskip("docx")
    pdf = pytest.importorskip("pypdf")
    doc = docx.Document()
    doc.add_paragraph("A field note.")
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "Bird count"
    output = BytesIO()
    doc.save(output)
    assert chunks("field.docx", output.getvalue()) == [("part 1", "A field note. Bird count")]

    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = pdf.PdfWriter()
    page = writer.add_blank_page(200, 200)
    font = DictionaryObject({NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 10 Td (Page evidence) Tj ET")
    page.replace_contents(stream)
    output = BytesIO()
    writer.write(output)
    assert chunks("field.pdf", output.getvalue()) == [("page 1, part 1", "Page evidence")]


@pytest.mark.parametrize("citations", [["S1"], ["S99"]])
def test_citation_validation(tmp_path, citations):
    model = SimpleNamespace(answer=AsyncMock(return_value=(json.dumps({
        "answer": "The answer is 42 [S99]", "citations": citations,
    }), {})))
    knowledge = Knowledge(tmp_path, model)
    rows = [{"document_id": 1, "name": "example.txt", "location": "part 1", "text": "Total: 42."}]
    wording, data = asyncio.run(knowledge.answer("What is the total?", rows))
    assert data["sources"][0]["reference"] == "S1"
    assert "S99" not in wording
    if citations == ["S1"]:
        assert wording == "The answer is 42 [S1]"
    else:
        assert "unavailable" in wording
