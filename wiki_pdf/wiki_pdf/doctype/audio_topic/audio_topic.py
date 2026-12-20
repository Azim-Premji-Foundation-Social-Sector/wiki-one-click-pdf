"""Audio Topic: a topic with several audio files and a public page.

Each published topic is served at /audio/<topic> (a website generator page),
where visitors can play its audio. Audio files are kept private and are only
served through `stream_audio`, which checks that the topic is published and,
for downloads, that the topic allows them. So "Allow Download" off is enforced
on the server, not only by hiding the button.
"""

import mimetypes
import os
import re
from urllib.parse import quote

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint
from frappe.website.website_generator import WebsiteGenerator

from wiki_pdf.wiki_pdf.doctype.audio_settings.audio_settings import (
	SUPPORTED_EXTENSIONS,
	get_allowed_extensions,
)

# Duration as Desk measures it in the browser: m:ss or h:mm:ss.
DURATION_PATTERN = re.compile(r"^(\d{1,3}:)?\d{1,2}:\d{2}$")
STREAM_METHOD = "/api/method/wiki_pdf.wiki_pdf.doctype.audio_topic.audio_topic.stream_audio"


class AudioTopic(WebsiteGenerator):
	def validate(self):
		super().validate()
		# Only files new in this save are checked against Audio Settings, so
		# unticking a format later doesn't block saving older topics.
		before = self.get_doc_before_save()
		existing = {r.audio_file for r in before.audio_files} if before else set()
		allowed = get_allowed_extensions()
		for row in self.audio_files:
			self.validate_audio_file(row, allowed if row.audio_file not in existing else SUPPORTED_EXTENSIONS)

	def validate_audio_file(self, row, allowed):
		file_url = (row.audio_file or "").strip()
		file_name = file_url.rsplit("/", 1)[-1]
		ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""

		if not file_url.startswith(("/files/", "/private/files/")):
			frappe.throw(
				_("Row {0}: upload the audio file instead of linking to it.").format(row.idx),
				title=_("Invalid Audio File"),
			)
		if ext not in allowed:
			frappe.throw(
				_("Row {0}: {1} is not an allowed file format. Allowed: {2}. Change this in Audio Settings.").format(
					row.idx, frappe.bold(file_name), ", ".join(allowed)
				),
				title=_("Invalid Audio File"),
			)

		if file_url.startswith("/files/"):
			row.audio_file = make_file_private(file_url, row.idx)

		# Sent by the browser, so keep only a well-formed time.
		row.duration = (row.duration or "").strip()
		if not DURATION_PATTERN.match(row.duration):
			row.duration = ""

		if not row.title:
			row.title = os.path.splitext(file_name)[0].replace("_", " ").replace("-", " ").strip()

	def get_context(self, context):
		context.title = self.title
		context.no_breadcrumbs = True
		context.allow_download = cint(self.allow_download)
		context.tracks = [
			frappe._dict(
				title=row.title,
				duration=row.duration or "",
				stream_url=f"{STREAM_METHOD}?topic={quote(self.name, safe='')}&item={row.name}",
				file_name=row.audio_file.rsplit("/", 1)[-1],
			)
			for row in self.audio_files
		]
		return context


def make_file_private(file_url: str, idx: int) -> str:
	"""Move a public upload to private files, so it is only reachable through
	stream_audio. Returns the new file URL."""
	files = frappe.get_all(
		"File",
		filters={"file_url": file_url, "is_private": 0},
		fields=["name", "attached_to_doctype"],
	)
	if not files:
		frappe.throw(_("Row {0}: file {1} was not found.").format(idx, file_url))

	# A file also attached to another document would break there if moved.
	if any(f.attached_to_doctype not in (None, "", "Audio Topic") for f in files):
		frappe.throw(
			_("Row {0}: this file is used elsewhere. Please upload the audio again.").format(idx),
			title=_("Invalid Audio File"),
		)

	new_url = file_url
	for f in files:
		file_doc = frappe.get_doc("File", f.name)
		file_doc.is_private = 1
		# System action: the editor may not own the File, but audio must be
		# private so downloads go through the topic's download setting.
		file_doc.save(ignore_permissions=True)
		new_url = file_doc.file_url
	return new_url


@frappe.whitelist(methods=["GET"])
def get_allowed_formats() -> list[str]:
	"""Formats the upload dialog accepts (from Audio Settings)."""
	if not (frappe.has_permission("Audio Topic", "create") or frappe.has_permission("Audio Topic", "write")):
		raise frappe.PermissionError
	return get_allowed_extensions()


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=600, seconds=60)
def stream_audio(topic: str, item: str, download: int = 0):
	"""Serve one audio file of a topic. Public for published topics; supports
	Range requests so the player can seek. download=1 only when allowed."""
	if not isinstance(topic, str) or not isinstance(item, str) or not topic or not item:
		raise frappe.DoesNotExistError

	topic_doc = frappe.db.get_value(
		"Audio Topic", topic, ["name", "published", "allow_download"], as_dict=True
	)
	if not topic_doc:
		raise frappe.DoesNotExistError

	# Staff who can read the topic may preview audio before it is published.
	if not topic_doc.published and not frappe.has_permission("Audio Topic", "read", topic_doc.name):
		raise frappe.DoesNotExistError

	download = cint(download)
	if download and not topic_doc.allow_download:
		raise frappe.PermissionError(_("Download is not allowed for this audio."))

	file_url = frappe.db.get_value(
		"Audio Topic Item",
		{"name": item, "parent": topic_doc.name, "parenttype": "Audio Topic", "parentfield": "audio_files"},
		"audio_file",
	)
	if not file_url:
		raise frappe.DoesNotExistError

	file_name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not file_name:
		raise frappe.DoesNotExistError
	path = frappe.get_doc("File", file_name).get_full_path()
	if not os.path.isfile(path) or path.rsplit(".", 1)[-1].lower() not in SUPPORTED_EXTENSIONS:
		raise frappe.DoesNotExistError

	from werkzeug.utils import send_file

	response = send_file(
		path,
		environ=frappe.request.environ,
		mimetype=mimetypes.guess_type(path)[0] or "application/octet-stream",
		as_attachment=bool(download),
		download_name=os.path.basename(path),
		conditional=True,
	)
	# Tell players they can seek (werkzeug only adds this on Range replies).
	response.headers["Accept-Ranges"] = "bytes"
	response.headers["Cache-Control"] = "private, max-age=3600"
	response.headers["X-Content-Type-Options"] = "nosniff"
	return response
