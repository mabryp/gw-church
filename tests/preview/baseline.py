"""Print candidate expectations for manual review after intentional schedule changes."""
import hashlib, html, json, pathlib, re

plans = {}
for path in sorted(pathlib.Path('site/embeds').glob('*.html')):
    source = path.read_text()
    if 'class="reading-plan"' not in source:
        continue
    rows = []
    for attrs, body in re.findall(r'<article class="week"([^>]*)>(.*?)</article>', source, re.S):
        def field(pattern):
            return html.unescape(re.search(pattern, body)[1].strip())
        quiz = re.search(r'data-quiz-url="([^"]*)"', attrs)
        days = []
        for day, reading in re.findall(r'class="day"><strong>(.*?)</strong><span>(.*?)</span>', body):
            link = re.search(r'href="([^"]+)"', reading)
            days.append([day, html.unescape(re.sub('<[^>]+>', '', reading)),
                         html.unescape(link[1]) if link else ''])
        assert len(days) == 5
        rows.append(dict(number=field(r'week-number">Week <span>(\d+)'),
                         date=field(r'class="date">([^<]+)'), days=days,
                         quiz=html.unescape(quiz[1]) if quiz else ''))
    assert rows
    data = json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode()
    plans[path.stem] = [len(rows), hashlib.sha256(data).hexdigest()]
print(json.dumps(plans, indent=2))
