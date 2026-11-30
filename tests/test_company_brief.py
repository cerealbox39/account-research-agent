from agent.company_brief import grounded_brief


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
