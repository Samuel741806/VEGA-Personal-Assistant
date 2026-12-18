from app import memory


def test_profile_extraction(database):
    update = memory.apply_memory("My name is Karthik and I want to become an AI Engineer")
    assert update.profile_updates["name"] == "Karthik"
    assert update.profile_updates["goal"] == "AI Engineer"

    profile = memory.get_profile()
    assert profile["name"] == "Karthik"
    assert profile["goal"] == "AI Engineer"


def test_tamil_profile_extraction(database):
    update = memory.apply_memory("என் பேர் கார்த்திக்")
    assert update.profile_updates["name"] == "கார்த்திக்"


def test_explicit_memory(database):
    update = memory.apply_memory("Remember that I prefer studying in the morning")
    assert update.facts_added
    facts = memory.list_facts()
    assert any("morning" in fact["text"] for fact in facts)


def test_memory_search(database):
    memory.add_fact("I am preparing for AI placements in 2027")
    memory.add_fact("My favourite editor is VS Code")

    results = memory.search_facts("When are my AI placements?")
    assert results
    assert "placements" in results[0]["text"]
