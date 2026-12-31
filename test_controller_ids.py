from html.parser import HTMLParser
from pathlib import Path
import unittest


class ControllerTests(unittest.TestCase):
    def test_feature_button_is_separate_from_preview_list(self):
        elements = {}
        class Controls(HTMLParser):
            def handle_starttag(self, tag, attrs):
                key = dict(attrs).get('id')
                if key:
                    elements.setdefault(key, []).append(tag)
        page = Path(__file__).with_name('index.html').read_text(encoding='utf8')
        Controls().feed(page)
        self.assertEqual([k for k,v in elements.items() if len(v)>1], [])
        self.assertEqual(elements['loadEditions'], ['button'])
        self.assertEqual(elements['library'], ['div'])
        self.assertIn("$('loadEditions').onclick", page)
        self.assertIn("const list=$('library')", page)
