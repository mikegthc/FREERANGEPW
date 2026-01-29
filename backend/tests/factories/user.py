"""Factories for User, Tenant, and TenantUser models."""

from datetime import UTC, datetime

import factory
from faker import Faker

from src.app.models.enums import UserRole
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.user import User
from tests.factories.base import BaseFactory

fake = Faker()


class UserFactory(BaseFactory):
    """Factory for creating User instances."""

    class Meta:
        model = User

    email = factory.Sequence(lambda n: f"user{n}@example.com")
    username = factory.Sequence(lambda n: f"user{n}")
    name = factory.LazyFunction(fake.name)
    hashed_password = factory.LazyFunction(lambda: fake.sha256())
    first_name = factory.LazyFunction(fake.first_name)
    last_name = factory.LazyFunction(fake.last_name)
    is_active = True
    is_superuser = False
    role = UserRole.VIEWER


class TenantFactory(BaseFactory):
    """Factory for creating Tenant instances."""

    class Meta:
        model = Tenant

    name = factory.LazyFunction(fake.company)
    description = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=2))
    domain = factory.LazyFunction(fake.domain_name)


class TenantUserFactory(BaseFactory):
    """Factory for creating TenantUser instances."""

    class Meta:
        model = TenantUser

    user = factory.SubFactory(UserFactory)
    tenant = factory.SubFactory(TenantFactory)
    role = "member"
    created_at = factory.LazyFunction(lambda: datetime.now(UTC))
    updated_at = factory.LazyFunction(lambda: datetime.now(UTC))
