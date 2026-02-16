"""Factory for TrackedPage model."""

import factory
from faker import Faker

from src.app.models.enums import LanguageEnum, PageStatus, PageType
from src.app.models.tracked_page import TrackedPage
from tests.factories.base import BaseFactory
from tests.factories.user import TenantFactory

fake = Faker()


class TrackedPageFactory(BaseFactory):
    """Factory for creating TrackedPage instances."""

    class Meta:
        model = TrackedPage

    tenant = factory.SubFactory(TenantFactory)
    document = factory.SubFactory("tests.factories.seo.BriefFactory")
    main_url = factory.LazyFunction(fake.url)
    language = LanguageEnum.DE
    page_type = PageType.ARTICLE
    status = PageStatus.ACTIVE
    title = factory.LazyFunction(lambda: fake.sentence(nb_words=6))
    description = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=2))
