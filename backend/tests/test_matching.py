from app.matching import similarity, token_similarity


def test_similarity_normalizes_punctuation_and_case():
    assert similarity("Broken Road!", "broken road") == 1


def test_similarity_for_unrelated_reports_is_low():
    assert similarity("Broken street light", "Garbage collection delayed") < 0.35


def test_token_similarity_handles_long_report_descriptions():
    sentence = "The road has a pothole near the school"
    assert token_similarity(sentence * 100, sentence * 100) == 1
