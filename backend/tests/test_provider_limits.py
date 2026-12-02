import httpx

from app.services.agents.core import ContextItem, fit_budget
from app.services.llm.providers import _retry_after


def test_context_budget_trims_and_counts():
    items = [ContextItem("kb_chunk", f"SOURCE {i}", "word " * 2000) for i in range(20)]
    kept, dropped = fit_budget(items, 6000)
    assert 0 < len(kept) < 20 and dropped == 20 - len(kept)
    assert sum(len(k.text) + len(k.label) for k in kept) <= 6000
    assert kept[0].label == "SOURCE 0"  # priority order preserved
    assert fit_budget(items, 0) == (items, 0)  # 0 = unlimited


def test_retry_after_headers():
    r = httpx.Response(429, headers={"x-ratelimit-reset-tokens": "7.66s", "x-ratelimit-reset-requests": "1m26.4s"})
    assert 8 <= _retry_after(r, 2) <= 9
    assert _retry_after(httpx.Response(429, headers={"retry-after": "3"}), 2) == 3.5
    assert _retry_after(httpx.Response(429, headers={"retry-after": "500"}), 2) == 65  # capped
    assert _retry_after(httpx.Response(429), 4) == 4.5


def test_online_first_year_and_compound_surnames_are_not_mismatches():
    from app.services.scholarly.clients import AuthorRec, PubRecord
    from app.services.scholarly.service import compare_metadata

    rec = PubRecord(title="Innovative entrepreneurship in emerging economies", source_db="crossref", year=2022, year_candidates=[2021, 2022],
                    authors=[AuthorRec(name="Ali Amini Sedeh", family="Amini Sedeh")])
    ok = compare_metadata({"title": "Innovative entrepreneurship in emerging economies", "year": 2021, "authors": ["Ali Sedeh"]}, rec)
    assert ok["issues"] == []
    near = compare_metadata({"title": rec.title, "year": 2023, "authors": ["Sedeh"]}, rec)
    assert near["issues"] == [] and near["notes"][0]["note"] == "online and print years differ"
    bad = compare_metadata({"title": rec.title, "year": 2015, "authors": ["Smith"]}, rec)
    assert {i["field"] for i in bad["issues"]} == {"year", "first_author"}


def test_short_quoted_terms_are_low_severity():
    from app.services.citations import audit_text

    rep = audit_text([{"id": "1", "key": "intro", "heading": "Intro", "content":
        'Firms use “network bricolage” here. Scholars argue that “informal ties substitute for weak formal institutions in many markets” today.'}], [])
    sev = {f["type"]: f["severity"] for f in rep["findings"]}
    assert sev == {"quoted_term": "low", "quotation_needs_page": "high"}
