"""Shared test helpers for the research platform."""

import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from research_platform.models import (
    DocumentPage,
    DocumentPassage,
    LibraryItem,
    Paper,
    ResearchDocument,
    ResearchProject,
)

User = get_user_model()


def make_user(email="researcher@example.com", password="StrongPass123!"):
    user = User.objects.create_user(
        username=email, email=email, password=password, is_active=True
    )
    token = Token.objects.create(user=user)
    return user, token


def auth_client(token):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return client


def anon_client():
    return APIClient()


def make_project(owner, title="Test research project", **kwargs):
    return ResearchProject.objects.create(owner=owner, title=title, **kwargs)


class PlatformTestCaseMixin:
    """Eager jobs and a private temp media root for every test class."""

    @classmethod
    def setUpClass(cls):
        cls._media_root = tempfile.mkdtemp(prefix="recommendica-test-")
        cls._settings_override = override_settings(
            MEDIA_ROOT=cls._media_root,
            PLATFORM_EAGER_JOBS=True,
            PLATFORM_EMBEDDING_PROVIDER="none",
            PLATFORM_REQUIRE_EMAIL_VERIFICATION=False,
            EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        )
        cls._settings_override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._settings_override.disable()
        shutil.rmtree(cls._media_root, ignore_errors=True)


TEXT_DOCUMENT = """Retrieval Augmented Generation for Scientific Question Answering

Abstract
Retrieval augmented generation combines dense retrieval with language model
generation. This study evaluates hybrid retrieval on a benchmark of scientific
questions and reports improvements in answer accuracy.

1 Introduction
Retrieval augmented generation has become a common approach for grounding
language models in external evidence.

2 Methods
We used a hybrid retrieval design combining BM25 and dense embeddings over a
corpus of research papers. The experiment included 120 questions and a
controlled comparison with dense-only retrieval.

3 Results
We find that retrieval augmentation improves accuracy in all experiments, with
the largest gains on multi-hop questions. The reported difference was
statistically significant (p = 0.01).

4 Discussion
A limitation of this study is the small sample of expert annotators. Future
work should evaluate the approach on additional scientific domains.

5 Conclusion
Hybrid retrieval improves grounded question answering in this benchmark.

References
[1] Smith, J. (2020). Retrieval methods. doi:10.1234/example.2020
"""


def make_document(project, user, text=TEXT_DOCUMENT, filename="paper.txt"):
    upload = SimpleUploadedFile(filename, text.encode("utf-8"), content_type="text/plain")
    return ResearchDocument.objects.create(
        project=project,
        uploaded_by=user,
        file=upload,
        original_filename=filename,
        file_hash="0" * 64,
        mime_type="text/plain",
        file_size=len(text.encode("utf-8")),
    )


def make_indexed_document(project, user, text=TEXT_DOCUMENT, filename="paper.txt"):
    """Create a document with pages and paragraph-level passages."""
    import re

    document = make_document(project, user, text, filename)
    page = DocumentPage.objects.create(
        document=document, page_number=1, text=text, char_offset=0
    )
    offset = 0
    section = ""
    for paragraph in re.split(r"(\n\s*\n)", text):
        if not paragraph.strip():
            offset += len(paragraph)
            continue
        stripped = paragraph.strip()
        if re.match(r"^(abstract|\d+\s+\w+|\w+)$", stripped, re.I) and len(stripped) < 40:
            section = stripped
        else:
            start = text.find(stripped, offset)
            DocumentPassage.objects.create(
                document=document,
                page=page,
                page_number=1,
                section=section,
                text=stripped,
                char_start=start,
                char_end=start + len(stripped),
            )
        offset += len(paragraph)
    document.page_count = 1
    document.processing_status = ResearchDocument.STATUS_COMPLETED
    document.save(update_fields=["page_count", "processing_status"])
    return document


def make_paper(title="Retrieval Augmented Generation", doi="10.1234/test", **kwargs):
    return Paper.objects.create(
        canonical_title=title,
        doi=doi,
        publication_year=kwargs.pop("publication_year", 2024),
        **kwargs,
    )