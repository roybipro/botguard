import io

import pytest
from pypdf import PdfWriter
from sqlalchemy import select

from botguard.documents.chunk import split_text
from botguard.documents.extract import check_filename, extract_text
from botguard.errors import UserError
from botguard.models import Chunk
from botguard.text import locate_quote


def make_pdf(text: str) -> bytes:
    """A minimal one-page PDF that contains text."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    output = io.BytesIO()
    output.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(output.tell())
        output.write(b"%d 0 obj%s\nendobj\n" % (number, body))
    start = output.tell()
    output.write(b"xref\n0 6\n0000000000 65535 f \n")
    output.writelines(b"%010d 00000 n \n" % offset for offset in offsets)
    output.write(b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % start)
    return output.getvalue()


def blank_pdf(password: str = "") -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    if password:
        writer.encrypt(password, algorithm="RC4-128")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_passages_are_exact_slices_that_cover_the_text() -> None:
    text = "# One\n\nFirst rule.\n\n# Two\n\n" + "A long sentence here. " * 100 + "x" * 2000
    passages = split_text(text)
    assert passages[0] == "# One\n\nFirst rule."
    assert all(passage in text and len(passage) <= 900 for passage in passages)
    assert "".join("".join(passages).split()) == "".join(text.split())


def test_text_types_are_read() -> None:
    assert extract_text("a.txt", "\ufeffHi\x00 there".encode()) == "Hi there"
    assert "Refunds take 7 days" in extract_text("a.pdf", make_pdf("Refunds take 7 days"))


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("a.txt", b"  \n", "empty_file"),
        ("a.md", b"\xff\xfe\x00", "unreadable_file"),
        ("a.pdf", b"not a pdf", "unreadable_file"),
        ("scan.pdf", blank_pdf(), "empty_file"),
        ("locked.pdf", blank_pdf("pw"), "locked_file"),
    ],
)
def test_unreadable_files_are_explained(name: str, content: bytes, code: str) -> None:
    with pytest.raises(UserError) as caught:
        extract_text(name, content)
    assert caught.value.code == code


def test_file_names_lose_their_path() -> None:
    assert check_filename("../../etc/policy.MD") == "policy.MD"
    assert check_filename("C:\\docs\\policy.txt") == "policy.txt"
    for bad in ("run.exe", "", "pdf"):
        with pytest.raises(UserError):
            check_filename(bad)


def test_quotes_must_really_be_in_the_source() -> None:
    source = "Refunds take\n7 days. (See below.)"
    assert locate_quote("refunds take 7 days", source) == "Refunds take\n7 days"
    assert locate_quote("(See below.)", source) == "(See below.)"
    assert locate_quote("Refunds take 30 days", source) is None
    assert locate_quote("", source) is None


def upload(client, bot, name: str, content: bytes):
    return client.post(f"/bots/{bot.id}/documents", files={"file": (name, content)})


def test_an_uploaded_document_becomes_searchable(client, sample, session) -> None:
    content = b"# Parking\n\nVisitors can park behind the showroom for two hours."
    response = upload(client, sample, "parking.md", content)
    assert response.status_code == 202
    documents = client.get(f"/bots/{sample.id}/documents").json()
    assert documents[-1]["status"] == "ready"
    hits = client.get(f"/bots/{sample.id}/search", params={"q": "where to park?"}).json()
    assert hits[0]["document"] == "parking.md"

    assert client.delete(f"/documents/{documents[-1]['id']}").status_code == 204
    assert not session.scalars(select(Chunk).where(Chunk.text.contains("showroom"))).all()


def test_a_bad_document_shows_why_it_failed(client, sample) -> None:
    upload(client, sample, "broken.pdf", b"nope")
    document = client.get(f"/bots/{sample.id}/documents").json()[-1]
    assert (document["status"], "damaged" in document["error"]) == ("failed", True)


def test_upload_limits(client, sample) -> None:
    ten_megabytes = 10 * 1024 * 1024
    too_big = upload(client, sample, "big.txt", b"a" * (ten_megabytes + 1))
    assert (too_big.status_code, too_big.json()["error"]["code"]) == (413, "file_too_large")
    huge = upload(client, sample, "huge.txt", b"a" * (ten_megabytes + 200_000))
    assert huge.status_code == 413
    assert upload(client, sample, "run.exe", b"a").json()["error"]["code"] == "unsupported_file"


def test_search_survives_odd_input(client, sample) -> None:
    for query in ("???", "the of and", "'; DROP TABLE bots; --", "a & | ! ( )", "\x00", "x" * 1000):
        response = client.get(f"/bots/{sample.id}/search", params={"q": query})
        assert response.status_code == 200, query


@pytest.mark.slow
def test_a_ten_megabyte_file_is_indexed(client, sample) -> None:
    filler = b"Prices and dates on this page can change at any time.\n" * 97_000
    content = filler + b"\nThe showroom car park closes at nine.\n\n" + filler
    content = content[: 10 * 1024 * 1024]
    assert upload(client, sample, "long.txt", content).status_code == 202
    assert client.get(f"/bots/{sample.id}/documents").json()[-1]["status"] == "ready"
    query = {"q": "When does the car park close?"}
    hits = client.get(f"/bots/{sample.id}/search", params=query).json()
    assert any("car park closes at nine" in hit["text"] for hit in hits)
