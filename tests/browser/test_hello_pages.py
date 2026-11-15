"""The hello pages in a real browser: night theme, the footer, the banner, no outside requests, and no serious axe violations."""

import pytest

from rca.core.constants import FOOTER_TEXT

PAGES = [("world", "world_url", "The world"), ("investigator", "investigator_url", "The investigator")]

LUMINANCE_JS = """
(selector) => {
  const canvas = document.createElement('canvas'); canvas.width = canvas.height = 1;
  const ctx = canvas.getContext('2d', {willReadFrequently: true});
  ctx.fillStyle = getComputedStyle(document.querySelector(selector)).backgroundColor;
  ctx.fillRect(0, 0, 1, 1);
  const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
  return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
}
"""


@pytest.mark.parametrize("program,url_name,heading", PAGES)
def test_the_hello_page_is_dark_with_the_footer_and_passes_axe(app_server, page, run_axe, program, url_name, heading):
    page.goto(getattr(app_server, url_name) + "/")
    assert page.locator("h1").inner_text() == heading
    assert page.locator("html").get_attribute("data-theme") == "night"
    assert page.evaluate(LUMINANCE_JS, "body") < 0.25, "the page is not dark"
    footer = page.locator("footer")
    assert footer.inner_text() == FOOTER_TEXT and footer.is_visible()
    run_axe(page)


@pytest.mark.parametrize("program,url_name,heading", PAGES)
def test_the_footer_sits_at_the_bottom_of_a_short_page(app_server, page, program, url_name, heading):
    page.goto(getattr(app_server, url_name) + "/")
    box = page.locator("footer").bounding_box()
    assert abs((box["y"] + box["height"]) - 900) < 2  # the viewport is 900 px tall


@pytest.mark.parametrize("program,url_name,heading", PAGES)
def test_the_page_asks_for_nothing_outside_the_machine(app_server, page, program, url_name, heading):
    base = getattr(app_server, url_name)
    asked = []
    page.on("request", lambda request: asked.append(request.url))
    page.goto(base + "/")
    page.wait_for_load_state("networkidle")
    outside = [url for url in asked if not url.startswith(base)]
    assert asked and not outside, f"outside requests: {outside}"


def test_the_investigator_shows_the_no_model_banner_and_it_is_accessible(app_server, page, run_axe):
    page.goto(app_server.investigator_url + "/")
    banner = page.locator("#banner")
    assert banner.is_visible() and "No AI explanation available" in banner.inner_text()
    assert banner.get_attribute("role") == "status"
    run_axe(page)  # includes the banner's colour contrast


def test_the_world_page_has_no_ai_model_banner(app_server, page):
    """The "No AI explanation available" banner belongs to the investigator. (The world page may say the catalog is missing.)"""
    page.goto(app_server.world_url + "/")
    banner = page.locator("#banner")
    assert banner.count() == 0 or "No AI explanation" not in banner.inner_text()


def test_the_skip_link_is_the_first_thing_a_keyboard_reaches(app_server, page):
    page.goto(app_server.world_url + "/")
    page.keyboard.press("Tab")
    focused = page.evaluate("document.activeElement.textContent.trim()")
    assert focused == "Skip to content"


TEXT_LEFT_JS = """
(selector) => {
  const range = document.createRange();
  range.selectNodeContents(document.querySelector(selector));
  return range.getBoundingClientRect().left;
}
"""


def test_the_banner_text_lines_up_with_the_content_column(app_server, page):
    page.goto(app_server.investigator_url + "/")
    banner_left = page.evaluate(TEXT_LEFT_JS, "#banner > div")
    heading_left = page.evaluate(TEXT_LEFT_JS, "h1")
    assert abs(banner_left - heading_left) <= 1, f"banner text at {banner_left}px, content at {heading_left}px"
