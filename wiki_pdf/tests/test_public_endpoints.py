import importlib.util

import frappe

from wiki_pdf import pdf, tasks

try:
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # Frappe 15
	from frappe.tests.utils import FrappeTestCase as TestCase


class TestPublicEndpoints(TestCase):
	def test_translation_cache_path_rejects_traversal(self):
		for bad in ("../../site_config", "en/../x", "en\\x", "", "x" * 20):
			with self.assertRaises(frappe.ValidationError, msg=bad):
				tasks._translation_cache_path(bad)

	def test_translation_cache_path_accepts_built_languages(self):
		for code in tasks._target_codes():
			path = tasks._translation_cache_path(code)
			self.assertTrue(path.endswith(f"wiki_pdf_translation_cache_{code}.json"))

	def test_full_space_download_rejects_unknown_language(self):
		# Rejected before any page is read or sent to the translator.
		with self.assertRaisesRegex(frappe.ValidationError, "not available for language"):
			pdf.download_full_wiki_space("any-space", lang="zz")

	def test_unused_www_download_page_is_gone(self):
		# It was a guest API that built a PDF in the request from any route prefix.
		self.assertIsNone(importlib.util.find_spec("wiki_pdf.www.download_wiki_pdf"))
