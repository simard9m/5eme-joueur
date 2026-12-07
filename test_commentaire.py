from unittest.mock import patch

from app.commentary import generate_commentary


context = {
    "game_id": 1,
    "official_state": {
        "recent_events": []
    },
    "observations": {
        "recent_transcripts": []
    }
}


with patch(
    "app.commentary.build_llm_context"
) as builder:

    result = generate_commentary(
        store=None,
        include_transcripts=False,
        context=context
    )

    builder.assert_not_called()

    assert result["silent"] is True
    assert result["total_tokens"] == 0
    assert result["reason"] == "no_recent_activity"

    assert context["game_id"] == 1


print("Conservation du contexte : PASS")
print("Protection du contexte original : PASS")
print("Détection de l'inactivité : PASS")
print("Aucun appel API : PASS")

print("\nTests réussis : 4/4")