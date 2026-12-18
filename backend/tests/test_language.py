from app.language import detect_language, find_city, strip_wake_word


def test_detects_pure_languages():
    assert detect_language("What is the weather in Chennai?") == "en"
    assert detect_language("இன்று சென்னையில் வானிலை எப்படி?") == "ta"


def test_detects_mixed_script():
    assert detect_language("VEGA, இன்று Chennai weather எப்படி இருக்கு?") == "mixed"
    assert detect_language("Tomorrow என்ன tasks இருக்குனு சொல்லு") == "mixed"


def test_detects_tanglish():
    assert detect_language("naalai enna tasks irukku sollu") in {"ta", "mixed"}


def test_strips_wake_word():
    assert strip_wake_word("VEGA, plan my day").lower() == "plan my day"
    assert strip_wake_word("Hey VEGA what's the weather?") == "what's the weather?"
    assert strip_wake_word("வேகா, வானிலை சொல்லு") == "வானிலை சொல்லு"


def test_finds_tamil_city_names():
    assert find_city("சென்னையில் வானிலை எப்படி?") == "Chennai"
    assert find_city("weather in Coimbatore tomorrow") == "Coimbatore"
    assert find_city("what's the weather?") == "Chennai"
