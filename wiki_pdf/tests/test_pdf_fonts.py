import io

from wiki_pdf import pdf

try:
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # Frappe 15
	from frappe.tests.utils import FrappeTestCase as TestCase


def page_fonts(out):
	from pypdf import PdfReader

	names = set()
	for page in PdfReader(io.BytesIO(out)).pages:
		for font in (page["/Resources"].get("/Font") or {}).values():
			names.add(str(font.get_object()["/BaseFont"]))
	return names


class TestLatinFont(TestCase):
	def test_latin_font_comes_before_script_fonts(self):
		for latin in ("Tahoma", None):
			order = [f.strip() for f in pdf._font_family_for("en", latin).split(",")]
			self.assertLess(order.index(pdf.LATIN_FONT), order.index("'Noto Sans Tamil'"))
		order = [f.strip() for f in pdf._font_family_for("ta", "Tahoma").split(",")]
		self.assertEqual(order[0], "'Noto Sans Tamil'")
		self.assertLess(order.index(pdf.LATIN_FONT), order.index("'Noto Sans Devanagari'"))

	def test_latin_font_is_embedded(self):
		css = pdf._embedded_font_face_css()
		for style in ("normal", "italic"):
			self.assertIn(f"font-family: 'Noto Sans'; font-weight: bold; font-style: {style};", css)

	def test_english_text_never_uses_a_script_font(self):
		# A style font the server doesn't have (Tahoma) used to let the Tamil
		# font draw the spaces, which breaks justification in Chrome.
		text = "<p>" + "The creche guidelines provide a common reference, for planning. " * 12 + "</p>"
		html = (
			f"<html><head><meta charset='UTF-8'><style>{pdf._embedded_font_face_css()}\n{pdf.PDF_CSS}\n"
			f"body {{ font-family: {pdf._font_family_for('en', 'Tahoma')}; }}</style></head>"
			f"<body>{text}<p><b>Bold</b> <i>italic</i></p></body></html>"
		)
		fonts = page_fonts(pdf._render_pdf(html))
		self.assertTrue(any("Noto-Sans" in f for f in fonts), fonts)
		self.assertFalse([f for f in fonts if "Tamil" in f or "Devanagari" in f], fonts)
