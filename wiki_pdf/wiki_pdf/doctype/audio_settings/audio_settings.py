"""Audio Settings: which file formats can be uploaded to an Audio Topic.

Formats are tick boxes over a fixed list of audio types, never free text:
files are served from this site, so allowing e.g. .html or .svg would let an
upload run scripts on the site.
"""

import frappe
from frappe import _
from frappe.model.document import Document

DOCTYPE = "Audio Settings"

# Every format that can be turned on, in display order.
SUPPORTED_EXTENSIONS = ("mp3", "m4a", "mp4", "aac", "wav", "ogg", "oga", "opus", "flac", "webm")


class AudioSettings(Document):
	def validate(self):
		if not any(self.get(f"allow_{ext}") for ext in SUPPORTED_EXTENSIONS):
			frappe.throw(_("Tick at least one file format."), title=_("No Formats Allowed"))


def get_allowed_extensions() -> list[str]:
	"""Formats ticked in Audio Settings. Until the settings are first saved,
	every supported format is allowed (the form's defaults)."""
	values = frappe.db.get_singles_dict(DOCTYPE)
	if not any(f"allow_{ext}" in values for ext in SUPPORTED_EXTENSIONS):
		return list(SUPPORTED_EXTENSIONS)
	return [ext for ext in SUPPORTED_EXTENSIONS if frappe.utils.cint(values.get(f"allow_{ext}"))]
