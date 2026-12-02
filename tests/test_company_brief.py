from agent.company_brief import grounded_brief


def test_grounded_headcount_keeps_qualifier_and_funding_uses_deal_date():
    employees = "Airwallex had over 2,300 employees globally as of 2026-06-25."
    funding = "Airwallex raised USD 320 million in Series H on 2026-06-25."
    url = "https://example.com/coverage"
    result = grounded_brief({"candidates": [{
        "content": {"parts": [{"text": f"Employees: {employees}\nFunding: {funding}"}]},
        "groundingMetadata": {
            "groundingChunks": [{"web": {"uri": url}}],
            "groundingSupports": [
                {"segment": {"text": line}, "groundingChunkIndices": [0]} for line in (employees, funding)
            ],
        },
    }]})
    assert result["details"]["employee_count"]["value"] == "over 2,300"
    assert result["details"]["funding_stage"]["event_date"] == "2026-06-25"
    assert result["details"]["funding_stage"]["url"] == url


def test_brief_requires_grounding_and_does_not_substitute_annual_revenue():
    founded = "Example was founded in 2012."
    products = "Example sells accounting software."
    employees = "Example has 800 employees."
    revenue = "Example reported annual revenue of USD 30 million."
    data = {"candidates": [{
        "content": {"parts": [{"text": "\n".join((
            f"Founded: {founded}", f"Products: {products}", f"Employees: {employees}", f"ARR: {revenue}",
        ))}]},
        "groundingMetadata": {
            "groundingChunks": [{"web": {"uri": "https://example.com/about"}}],
            "groundingSupports": [
                {"segment": {"text": claim}, "groundingChunkIndices": [0]}
                for claim in (founded, products, revenue)
            ],
        },
    }]}
    assert grounded_brief(data) == {
        "text": f"{founded} {products} No sourced ARR figure was found.",
        "sources": [{"url": "https://example.com/about", "label": "Founded · Products"}],
    }
