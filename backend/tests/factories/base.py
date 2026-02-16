"""Base factory classes and mixins for test data generation."""

from datetime import UTC, datetime

import factory
from factory.alchemy import SQLAlchemyModelFactory


class BaseFactory(SQLAlchemyModelFactory):
    """Base factory class for SQLAlchemy models.

    Usage:
        # Build without database (unit tests)
        user = UserFactory.build()

        # Create with database (integration tests)
        user = UserFactory.build()
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        # Create multiple
        users = [UserFactory.build() for _ in range(5)]
    """

    class Meta:
        abstract = True

    created_at = factory.LazyFunction(lambda: datetime.now(UTC))
    updated_at = factory.LazyFunction(lambda: datetime.now(UTC))
    is_deleted = False


class UserTrackedBaseFactory(BaseFactory):
    """Base factory for models inheriting from UserTrackedBase."""

    class Meta:
        abstract = True

    created_by = factory.SubFactory("tests.factories.user.UserFactory")
    updated_by = factory.SubFactory("tests.factories.user.UserFactory")
