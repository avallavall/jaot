"""What every outgoing email must be true of.

Two things went wrong here and neither had a test. Four links answered 404 —
one of them the unsubscribe in EVERY footer — and the two emails a new account
sees first had no template at all, so they rendered as Times New Roman on white.

The onboarding sequence these tests also covered was removed with ADR-010; the
invariants that were about it alone (its Reply-To, its day-14 wording) went
with it.
"""

from __future__ import annotations

import html as html_lib
import re

import pytest

from app.services import email_layout
from app.services.email_translations import EMAIL_TRANSLATIONS

pytestmark = pytest.mark.contract

#: Every in-app path an email is allowed to link to. Each was checked against
#: the frontend router. Adding one here without adding the page is the mistake
#: this list exists to stop.
_KNOWN_PATHS = frozenset(
    {
        "",
        "/",
        "/docs",
        "/workspace/models",
        "/workspace/settings",
        # The destinations the transactional pair exists to deliver.
        "/verify-email",
        "/reset-password",
        # Where the "your address is being changed" notice sends someone who
        # did not ask for it.
        "/forgot-password",
    }
)

_LOCALES = ("en", "es", "ca", "fr", "de")


def _all_emails(locale: str) -> list[tuple[str, tuple[str, ...], str]]:
    """(name, translation groups, html) for every email the platform sends to a person."""
    review = {"model_id": "mp_1", "model_name": "Rutas", "rating": 4}
    activated = {"model_id": "mp_1", "model_name": "Rutas"}
    return [
        (
            "verify",
            ("verify_email", "footer"),
            email_layout.verify_email("https://jaot.io/verify-email?t=x", locale)[1],
        ),
        (
            "reset",
            ("reset_password", "footer"),
            email_layout.reset_password("https://jaot.io/reset-password?t=x", locale)[1],
        ),
        (
            "account_invite",
            ("account_invite", "footer"),
            email_layout.account_invite("https://jaot.io/reset-password?t=x", locale)[1],
        ),
        (
            "email_change_confirm",
            ("email_change_confirm", "footer"),
            email_layout.email_change_confirm("https://jaot.io/verify-email?t=x", locale)[1],
        ),
        (
            "email_change_notice",
            ("email_change_notice", "footer"),
            email_layout.email_change_notice(
                "new@example.com", "https://jaot.io/forgot-password", locale
            )[1],
        ),
        (
            "new_review",
            ("notification_new_review", "footer"),
            email_layout.notification(
                "new_review", review, "New review", "stored", "/workspace/models", locale
            )[1],
        ),
        (
            "model_activated",
            ("notification_model_activated", "footer"),
            email_layout.notification(
                "model_activated", activated, "Model added", "stored", "/workspace/models", locale
            )[1],
        ),
    ]


def _jaot_paths(html: str) -> set[str]:
    return {m.group(1) for m in re.finditer(r"https://jaot\.io([^\"'\s<)]*)", html)}


# CONTRACT-TEST: no email links to a page that does not exist.
@pytest.mark.parametrize("locale", _LOCALES)
def test_every_link_points_at_a_real_page(locale: str) -> None:
    for name, _, html in _all_emails(locale):
        for path in _jaot_paths(html):
            bare = path.split("?")[0].rstrip("/") or "/"
            assert bare in _KNOWN_PATHS or path in _KNOWN_PATHS, (
                f"{name} ({locale}) links to https://jaot.io{path}, which is not a known page"
            )


# CONTRACT-TEST: the routes that were 404 stay dead.
@pytest.mark.parametrize("locale", _LOCALES)
def test_the_routes_that_never_existed_are_not_linked_again(locale: str) -> None:
    gone = ("/settings/notifications", "/feedback", '/docs/getting-started"', "/docs/api/reference")
    for name, _, html in _all_emails(locale):
        for path in gone:
            assert f"https://jaot.io{path}" not in html, f"{name} ({locale}) links {path} again"


# CONTRACT-TEST: every email carries the platform's brand, not a palette of its own.
@pytest.mark.parametrize("locale", _LOCALES)
def test_every_email_wears_the_platform_brand(locale: str) -> None:
    for name, _, html in _all_emails(locale):
        assert email_layout.BG in html, f"{name} ({locale}) is missing the brand background"
        assert email_layout.PRIMARY in html, f"{name} ({locale}) is missing the brand colour"
        assert ">JAOT</span>" in html, f"{name} ({locale}) has no masthead"
        # The blue the emails used to be built in.
        assert "#2563eb" not in html.lower(), f"{name} ({locale}) still carries the old blue"


# CONTRACT-TEST: the transactional pair is wrapped, and offers no unsubscribe.
#
# They used to be raw `<h2>`/`<p>`/`<a>`. They are also not marketing: offering
# to unsubscribe from "confirm your address" would be a lie.
@pytest.mark.parametrize("locale", _LOCALES)
def test_the_transactional_pair_is_wrapped_and_never_offers_unsubscribe(locale: str) -> None:
    for build, url in (
        (email_layout.verify_email, "https://jaot.io/verify-email?t=x"),
        (email_layout.reset_password, "https://jaot.io/reset-password?t=x"),
    ):
        subject, html = build(url, locale)
        assert subject, "no subject"
        assert html.startswith("<!DOCTYPE html>")
        assert url in html, "the link it exists to deliver is missing"
        assert email_layout.NOTIFICATION_SETTINGS not in html, "offered to unsubscribe"


# CONTRACT-TEST: no English leaks into a translated email.
#
# The onboarding sequence linked to the API keys page under the literal word
# "Settings", in every language. Checked now on every email that remains: no
# English string of its own groups appears where the language has its own.
@pytest.mark.parametrize("locale", ("es", "ca", "fr", "de"))
def test_no_english_label_leaks_into_a_translated_email(locale: str) -> None:
    for name, groups, html in _all_emails(locale):
        text = html_lib.unescape(html)
        for group in groups:
            for key, strings in EMAIL_TRANSLATIONS[group].items():
                english = strings.get("en", "")
                if "{" in english or english == strings.get(locale, english):
                    continue  # a template, or the language uses the same word
                assert english not in text, f"{name} ({locale}) carries English {group}.{key}"


# CONTRACT-TEST: a reader asks for help at the address the platform actually uses.
@pytest.mark.parametrize("locale", _LOCALES)
def test_every_email_points_readers_at_the_support_address(locale: str) -> None:
    for name, _, html in _all_emails(locale):
        assert f"mailto:{email_layout.SUPPORT_EMAIL}" in html, f"{name} ({locale})"
        assert "founders@jaot.io" not in html, f"{name} ({locale}) names founders@"


# CONTRACT-TEST: a name somebody chose cannot become markup in somebody's inbox.
#
# A notification about an execution names the model, and a model is named by
# whoever made it. The helpers took that straight into the HTML.
def test_the_layout_escapes_what_it_is_given() -> None:
    nasty = '<img src=x onerror="alert(1)">'
    for built in (email_layout.heading(nasty), email_layout.paragraph(nasty)):
        assert "<img" not in built, "markup survived into the email"
        assert "&lt;img" in built

    labelled = email_layout.button("https://jaot.io/workspace/models", nasty)
    assert "<img" not in labelled
    assert "&lt;img" in labelled


# CONTRACT-TEST: a button never points at a scheme a reader should not click.
def test_a_button_refuses_anything_but_http_https_and_mailto() -> None:
    for href in ("javascript:alert(1)", "data:text/html,<script>alert(1)</script>", "//evil.test"):
        assert email_layout.button(href, "Open") == "", f"{href} rendered a button"
        assert "<a" not in email_layout.link(href, "Open"), f"{href} rendered a link"

    # A path is resolved against the site; the real schemes go through.
    assert email_layout.SITE + "/workspace/models" in email_layout.button("/workspace/models", "Go")
    assert "mailto:support@jaot.io" in email_layout.button("mailto:support@jaot.io", "Write")
