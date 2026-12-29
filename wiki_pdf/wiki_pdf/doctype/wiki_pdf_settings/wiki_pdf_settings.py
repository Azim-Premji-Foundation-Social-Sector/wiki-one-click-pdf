"""Wiki PDF Settings: translation provider, API keys and models.

Every field has the same name as the site config key it replaces. A value
set here wins; an empty field falls back to site config, so sites that
still keep keys in site_config.json keep working.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils.password import get_decrypted_password

DOCTYPE = "Wiki PDF Settings"

PROVIDERS = ("google", "deepseek", "gemini", "claude", "groq")

# Provider -> its API key field (and site config key).
API_KEY_FIELDS = {
	"google": "google_translate_api_key",
	"deepseek": "deepseek_api_key",
	"gemini": "gemini_api_key",
	"claude": "anthropic_api_key",
	"groq": "groq_api_key",
}


class WikiPDFSettings(Document):
	def on_update(self):
		provider = get_provider()
		if not get_setting(API_KEY_FIELDS[provider]):
			frappe.msgprint(
				_("No API key is set for the {0} provider, so PDF translation will fail.").format(provider),
				title=_("API Key Missing"),
				indicator="orange",
			)


def get_setting(key: str, default=None):
	"""A value from Wiki PDF Settings, else site config, else `default`."""
	value = None
	try:
		if key in API_KEY_FIELDS.values():
			value = get_decrypted_password(DOCTYPE, DOCTYPE, key, raise_exception=False)
		else:
			value = frappe.db.get_single_value(DOCTYPE, key)
	except frappe.DoesNotExistError:
		pass  # DocType not installed yet (before migrate)
	return value or frappe.conf.get(key) or default


def get_provider() -> str:
	"""The translation provider in use (default "google")."""
	return str(get_setting("wiki_pdf_translation_provider", "google")).strip().lower()


def get_settings_version():
	"""When the settings were last saved (None if never), to tell when a
	cached translator is stale."""
	try:
		return frappe.db.get_single_value(DOCTYPE, "modified")
	except frappe.DoesNotExistError:
		return None
