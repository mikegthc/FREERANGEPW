"""Factory functions for creating test data."""

import random
from datetime import UTC, datetime
from typing import Any

from faker import Faker
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.models.seo import (
    Brief,
    BriefKeyword,
    BriefSection,
    CompetitorAnalysis,
    Document,
    Keyword,
    KeywordAnalysis,
    PageContent,
    PageSnapshot,
    PerformanceMetrics,
    Placement,
    SnapshotHeading,
)
from src.app.models.serp import CompetitorPage, CompetitorSnapshot, SerpEntry, SerpQuery
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.tracked_page import TrackedPage
from src.app.models.user import User

fake = Faker()


class UserFactory:
    """Factory for creating User instances."""

    @staticmethod
    async def create(
        db: AsyncSession,
        email: str | None = None,
        username: str | None = None,
        name: str | None = None,
        is_superuser: bool = False,
        is_active: bool = True,
        **kwargs,
    ) -> User:
        user = User(
            email=email or fake.email(),
            username=username or fake.user_name(),
            name=name or fake.name(),
            hashed_password="$2b$12$test_hash",
            is_superuser=is_superuser,
            is_active=is_active,
            created_at=datetime.now(),
            updated_at=datetime.now(),
            **kwargs,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


class TenantFactory:
    """Factory for creating Tenant instances."""

    @staticmethod
    async def create(
        db: AsyncSession,
        name: str | None = None,
        domain: str | None = None,
        **kwargs,
    ) -> Tenant:
        tenant = Tenant(
            name=name or fake.company(),
            domain=domain or fake.domain_name(),
            **kwargs,
        )
        db.add(tenant)
        await db.commit()
        await db.refresh(tenant)
        return tenant


class TenantUserFactory:
    """Factory for creating TenantUser instances."""

    @staticmethod
    async def create(
        db: AsyncSession, user: User, tenant: Tenant, role: str = "user", **kwargs
    ) -> TenantUser:
        tenant_user = TenantUser(
            user_id=user.id, tenant_id=tenant.id, role=role, **kwargs
        )
        db.add(tenant_user)
        await db.commit()
        await db.refresh(tenant_user)
        return tenant_user


class KeywordFactory:
    """Factory for creating Keyword instances."""

    @staticmethod
    async def create(
        db: AsyncSession,
        tenant_id: int,
        created_by_id: int,
        text: str | None = None,
        search_volume: int | None = None,
        difficulty: float | None = None,
        **kwargs,
    ) -> Keyword:
        keyword = Keyword(
            tenant_id=tenant_id,
            created_by_id=created_by_id,
            text=text or fake.words(nb=2, ext_word_list=None),
            search_volume=search_volume or random.randint(100, 10000),
            difficulty=difficulty or round(random.uniform(0.1, 1.0), 2),
            **kwargs,
        )
        db.add(keyword)
        await db.commit()
        await db.refresh(keyword)
        return keyword


class DocumentFactory:
    """Factory for creating Document instances."""

    @staticmethod
    async def create(
        db: AsyncSession,
        tenant_id: int,
        created_by_id: int,
        title: str | None = None,
        description: str | None = None,
        document_type: str = "brief",
        **kwargs,
    ) -> Document:
        document = Document(
            tenant_id=tenant_id,
            created_by_id=created_by_id,
            title=title or fake.sentence(nb_words=4),
            description=description or fake.text(max_nb_chars=200),
            document_type=document_type,
            **kwargs,
        )
        db.add(document)
        await db.commit()
        await db.refresh(document)
        return document


class KeywordAnalysisFactory:
    """Factory for creating KeywordAnalysis instances."""

    @staticmethod
    async def create(
        db: AsyncSession,
        tenant_id: int,
        created_by_id: int,
        title: str | None = None,
        description: str | None = None,
        focus_keyword: str | None = None,
        **kwargs,
    ) -> KeywordAnalysis:
        analysis = KeywordAnalysis(
            tenant_id=tenant_id,
            created_by_id=created_by_id,
            title=title or f"Keyword Analysis: {fake.words(nb=2)}",
            description=description or fake.text(max_nb_chars=200),
            focus_keyword=focus_keyword or " ".join(fake.words(nb=2)),  # Fixed: join words into string
            analysis_metadata={},
            **kwargs,
        )
        db.add(analysis)
        await db.commit()
        await db.refresh(analysis)
        return analysis


class CompetitorAnalysisFactory:
    """Factory for creating CompetitorAnalysis instances."""

    @staticmethod
    async def create(
        db: AsyncSession,
        tenant_id: int,
        created_by_id: int,
        title: str | None = None,
        description: str | None = None,
        focus_keyword: str | None = None,
        **kwargs,
    ) -> CompetitorAnalysis:
        analysis = CompetitorAnalysis(
            tenant_id=tenant_id,
            created_by_id=created_by_id,
            title=title or f"Competitor Analysis: {fake.words(nb=2)}",
            description=description or fake.text(max_nb_chars=200),
            focus_keyword=focus_keyword or " ".join(fake.words(nb=2)),  # Fixed: join words into string
            analysis_metadata={},
            **kwargs,
        )
        db.add(analysis)
        await db.commit()
        await db.refresh(analysis)
        return analysis


class BriefFactory:
    """Factory for creating Brief instances."""

    @staticmethod
    async def create(
        db: AsyncSession,
        tenant_id: int,
        created_by_id: int,
        title: str | None = None,
        description: str | None = None,
        focus_keyword: str | None = None,
        **kwargs,
    ) -> Brief:
        brief = Brief(
            tenant_id=tenant_id,
            created_by_id=created_by_id,
            title=title or f"SEO Brief: {fake.words(nb=2)}",
            description=description or fake.text(max_nb_chars=200),
            focus_keyword=focus_keyword or fake.words(nb=2),
            **kwargs,
        )
        db.add(brief)
        await db.commit()
        await db.refresh(brief)
        return brief


class TrackedPageFactory:
    """Factory for creating TrackedPage instances."""

    @staticmethod
    async def create(
        db: AsyncSession,
        tenant_id: int,
        created_by_id: int,
        url: str | None = None,
        title: str | None = None,
        **kwargs,
    ) -> TrackedPage:
        page = TrackedPage(
            tenant_id=tenant_id,
            created_by_id=created_by_id,
            url=url or fake.url(),
            title=title or fake.sentence(nb_words=4),
            **kwargs,
        )
        db.add(page)
        await db.commit()
        await db.refresh(page)
        return page


class SerpQueryFactory:
    """Factory for creating SerpQuery instances."""

    @staticmethod
    async def create(
        db: AsyncSession,
        tenant_id: int,
        created_by_id: int,
        query: str | None = None,
        country_code: str = "US",
        language_code: str = "en",
        **kwargs,
    ) -> SerpQuery:
        serp_query = SerpQuery(
            tenant_id=tenant_id,
            created_by_id=created_by_id,
            query=query or fake.words(nb=3),
            country_code=country_code,
            language_code=language_code,
            **kwargs,
        )
        db.add(serp_query)
        await db.commit()
        await db.refresh(serp_query)
        return serp_query
