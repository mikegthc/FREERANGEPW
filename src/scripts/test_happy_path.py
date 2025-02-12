async def create_keyword(client: AsyncClient, token: str, keyword_data: dict) -> dict:
    """Create a keyword."""
    response = await client.post(
        f"{BASE_URL}/seo/keywords/",
        headers={"Authorization": f"Bearer {token}"},
        json=keyword_data,
        follow_redirects=True
    )
    response.raise_for_status()
    keyword = response.json()
    
    # Verify keyword was created
    if not await verify_entity(client, token, "seo/keywords", keyword["id"]):
        raise RuntimeError(f"Failed to verify keyword {keyword['id']}")
    
    return keyword