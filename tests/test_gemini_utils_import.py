from services.gemini_utils import clean_json_response


def test_clean_json_response_strips_code_fences():
    sample = "`json\n{\"hello\": \"world\"}\n`"
    assert clean_json_response(sample) == '{"hello": "world"}'
