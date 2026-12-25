from unittest import TestCase
from urllib.parse import quote

from tools import inline_svg_style as I,offline_react as R


def icon(xml):
    return I.PREFIX+quote(xml,safe="' ,/=:+.-")


SIMPLE='<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12"><path fill="#fff" d="M6 8L1 3h10z"/></svg>'


class InertCssIcons(TestCase):
    def test_passes_original_tiny_vector_without_rewriting(self):
        value=icon(SIMPLE.replace('"',"'"))
        style='a{background-image: url("'+value+'"); color: red;}'
        self.assertTrue(I.inert_data_svg(value))
        self.assertIn(value.encode('ascii').replace(b'"',b'\\"'),R._css(style.encode('ascii')))
        self.assertIn('none',I.mask_verified_icons_for_static_check(style))
        line='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><line x1="2" y1="2" x2="4" y2="9" stroke="white"/></svg>'
        self.assertTrue(I.inert_data_svg(icon(line)))
        self.assertFalse(I.inert_data_svg(icon(SIMPLE.replace('width="12"','width="600"'))))

    def test_blocks_other_svg_data_and_remote_references(self):
        odd=[
            SIMPLE.replace('<path','<path onclick="unused"'),
            SIMPLE.replace('fill="#fff"','fill="url(external)"'),
            SIMPLE.replace('<path','<image href="https://example.invalid/icon"'),
            SIMPLE.replace('<path','<path style="fill:red"'),
            SIMPLE.replace('<path','<use href="https://example.invalid/icon"'),
            SIMPLE.replace('M6 8L1 3h10z','M10000 1'),
            SIMPLE.replace('/></svg>','/>not graphic</svg>'),
            SIMPLE.replace('http://www.w3.org/2000/svg','https://example.invalid/ns'),
            '<!DOCTYPE svg>'+SIMPLE,
        ]
        for item in odd:
            with self.subTest(item=item):
                value=icon(item)
                self.assertFalse(I.inert_data_svg(value))
                with self.assertRaises(R.Unsupported):R._css(('a {background: url("'+value+'")}').encode('ascii'))
        for other in ('url("https://example.invalid/foo")','url("icon.svg")','url("data:image/png;base64,AA")',
                      'u\\72l("https://example.invalid/foo")','url("data:image/svg+xml,%ZZ")'):
            with self.subTest(other=other),self.assertRaises(R.Unsupported):
                R._css(('a {background: '+other+'}').encode('ascii'))
