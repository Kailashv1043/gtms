from gtms.cli import seed
from gtms.web.nav import SECTIONS


def test_every_sidebar_page_renders(signed_in):
    for section in SECTIONS:
        response = signed_in.get(section.path)
        assert response.status_code == 200, section.path
        assert section.label in response.text


def test_unknown_section_is_404(signed_in):
    assert signed_in.get("/admin/not-a-module").status_code == 404


def test_settings_marks_missing_facts_as_tbc(signed_in):
    seed()
    html = signed_in.get("/admin/settings").text
    assert "Laxman &amp; Co" in html
    # Nothing beyond the display name is known, so registrations stay [TBC].
    assert html.count("[TBC]") >= 5
    assert "FOB" in html


def test_admin_pages_are_not_cached(signed_in):
    response = signed_in.get("/admin")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-frame-options"] == "DENY"


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
