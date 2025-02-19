from src.app.core.db.database import async_session
from src.app.models.seo import Brief
import asyncio

async def check_brief():
    async with async_session() as session:
        brief = await session.get(Brief, 13)
        print(f'Brief status: {brief.status}, metadata: {brief.brief_metadata}')

if __name__ == "__main__":
    asyncio.run(check_brief()) 