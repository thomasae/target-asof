import json
import urllib.error

from target_asof import registry


def study(nct):
    return {"protocolSection": {"identificationModule": {"nctId": nct}}, "hasResults": False}


def test_batch_then_single_then_resume(tmp_path):
    calls = []

    def get(url):  # Stands in for the registry. NCT3 is missing from batches, NCT4 does not exist.
        calls.append(url)
        if "filter.ids" in url:
            return {"studies": [study("NCT00000001"), study("NCT00000002"), study("NCT09999999")]}
        if url.split("?")[0].endswith("NCT00000003"):
            return study("NCT00000003")
        raise urllib.error.HTTPError(url, 404, "not found", None, None)

    out = tmp_path / "r.jsonl"
    ids = ["nct00000001", "NCT00000002", "NCT00000003", "NCT00000004"]
    summary = registry.fetch_all(ids, out, pause=0, get=get, log=lambda _: None)
    assert summary == {"wanted": 4, "fetched": 4, "not_in_registry": 1}
    records = registry.load(out)
    assert sorted(records) == ["NCT00000001", "NCT00000002", "NCT00000003"]  # the stray NCT09999999 is not kept
    assert registry.saved_ids(out) == {"NCT00000001", "NCT00000002", "NCT00000003", "NCT00000004"}

    calls.clear()
    again = registry.fetch_all(ids, out, pause=0, get=get, log=lambda _: None)
    assert again["fetched"] == 0 and calls == []
    assert len(out.read_text().splitlines()) == 4


def test_results_section_is_never_requested():
    assert "resultsSection" not in registry.FIELDS
    seen = []
    registry.fetch_batch(["NCT00000001"], get=lambda url: seen.append(url) or {"studies": []})
    assert "resultsSection" not in seen[0] and "fields=protocolSection" in seen[0]
