import frappe

from wiki_pdf import pdf, tasks
from wiki_pdf.wiki_pdf.doctype.wiki_pdf_settings.wiki_pdf_settings import (
	DOCTYPE,
	get_provider,
	get_setting,
)

try:
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # Frappe 15
	from frappe.tests.utils import FrappeTestCase as TestCase


class TestWikiPDFSettings(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self._conf = {k: frappe.local.conf.get(k) for k in ("deepseek_api_key", "wiki_pdf_translation_provider")}
		frappe.local.conf.pop("deepseek_api_key", None)
		frappe.local.conf.pop("wiki_pdf_translation_provider", None)

	def tearDown(self):
		for key, value in self._conf.items():
			if value is None:
				frappe.local.conf.pop(key, None)
			else:
				frappe.local.conf[key] = value
		frappe.set_user("Administrator")

	def save(self, **values):
		doc = frappe.get_single(DOCTYPE)
		doc.update(values)
		doc.save()
		return doc

	def test_falls_back_to_site_config(self):
		self.save(wiki_pdf_translation_provider="", deepseek_api_key="")
		frappe.local.conf["wiki_pdf_translation_provider"] = "deepseek"
		frappe.local.conf["deepseek_api_key"] = "sk-from-site-config"
		self.assertEqual(get_provider(), "deepseek")
		self.assertEqual(get_setting("deepseek_api_key"), "sk-from-site-config")

	def test_settings_win_over_site_config(self):
		frappe.local.conf["deepseek_api_key"] = "sk-from-site-config"
		self.save(wiki_pdf_translation_provider="deepseek", deepseek_api_key="sk-from-settings")
		self.assertEqual(get_provider(), "deepseek")
		self.assertEqual(get_setting("deepseek_api_key"), "sk-from-settings")

	def test_key_is_stored_encrypted(self):
		self.save(deepseek_api_key="sk-secret-value")
		stored = frappe.db.sql(
			"select value from tabSingles where doctype=%s and field='deepseek_api_key'", DOCTYPE
		)
		self.assertNotIn("sk-secret-value", str(stored))
		self.assertEqual(frappe.get_single(DOCTYPE).deepseek_api_key, "*" * len("sk-secret-value"))

	def test_translator_uses_new_key_after_save(self):
		self.save(wiki_pdf_translation_provider="deepseek", deepseek_api_key="sk-first")
		self.assertEqual(pdf.get_translator()._api_key, "sk-first")
		self.save(deepseek_api_key="sk-or-second")
		translator = pdf.get_translator()
		self.assertEqual(translator._api_key, "sk-or-second")
		self.assertIn("openrouter.ai", translator._url)

	def test_missing_key_raises_clear_error(self):
		self.save(wiki_pdf_translation_provider="deepseek", deepseek_api_key="")
		with self.assertRaisesRegex(ValueError, "Wiki PDF Settings"):
			pdf.get_translator()

	def test_warns_when_selected_provider_has_no_key(self):
		frappe.clear_messages()
		self.save(wiki_pdf_translation_provider="deepseek", deepseek_api_key="")
		self.assertIn("No API key", str(frappe.message_log))

	def test_provider_and_model_change_the_fingerprint_id(self):
		self.save(wiki_pdf_translation_provider="deepseek", deepseek_model="")
		self.assertEqual(tasks._translator_id(), "deepseek:default")
		self.save(deepseek_model="deepseek-reasoner")
		self.assertEqual(tasks._translator_id(), "deepseek:deepseek-reasoner")

	def test_only_system_manager_can_open(self):
		self.assertTrue(frappe.has_permission(DOCTYPE, "read", user="Administrator"))
		self.assertFalse(frappe.has_permission(DOCTYPE, "read", user="Guest"))
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"wps-{frappe.generate_hash(length=6)}@example.com",
				"first_name": "Restricted",
				"send_welcome_email": 0,
				"roles": [{"role": "Website Manager"}],
			}
		).insert(ignore_permissions=True)
		self.assertFalse(frappe.has_permission(DOCTYPE, "read", user=user.name))
		frappe.set_user(user.name)
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(DOCTYPE).check_permission("read")
