from bs4 import BeautifulSoup
from app.core.content_analyzer import ContentAnalyzer

with open('tests/core/test_page.html', 'r') as f:
    html_content = f.read()
test_url = "https://www.allianz.de/angebot/auto/kfz-versicherung/"
analyzer = ContentAnalyzer(html_content, test_url)


def test_analyze_structured_data():
    structured_data = analyzer.analyze_structured_data()
    assert structured_data
    assert isinstance(structured_data, dict)
    print(structured_data.keys())


def test_image_count():
    assert len(analyzer.soup.find_all('img')) > 0