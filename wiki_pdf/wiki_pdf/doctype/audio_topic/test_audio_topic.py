import frappe
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

try:  # Frappe 16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # Frappe 15
	from frappe.tests.utils import FrappeTestCase as TestCase

from wiki_pdf.wiki_pdf.doctype.audio_settings.audio_settings import SUPPORTED_EXTENSIONS
from wiki_pdf.wiki_pdf.doctype.audio_topic.audio_topic import (
	get_allowed_formats,
	stream_audio,
)

AUDIO_BYTES = b"ID3" + b"\x00" * 2048


def make_file(name, is_private=1, content=None):
	# Unique bytes per file: Frappe reuses an existing file with the same content.
	content = content or AUDIO_BYTES + frappe.generate_hash().encode()
	return frappe.get_doc(
		{"doctype": "File", "file_name": name, "content": content, "is_private": is_private}
	).insert(ignore_permissions=True)


def make_topic(title, published=1, allow_download=0, files=()):
	return frappe.get_doc(
		{
			"doctype": "Audio Topic",
			"title": title,
			"published": published,
			"allow_download": allow_download,
			"audio_files": [{"audio_file": f.file_url} for f in files],
		}
	).insert()


class TestAudioTopic(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.set_request()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.request = None

	def set_request(self, headers=None):
		env = EnvironBuilder(path="/api/method/stream_audio", headers=headers or {}).get_environ()
		frappe.local.request = Request(env)
		frappe.local.request_ip = "127.0.0.1"  # the rate limiter keys guests by IP

	def stream(self, topic, row, download=0, user="Guest"):
		frappe.set_user(user)
		try:
			return stream_audio(topic=topic.name, item=row.name, download=download)
		finally:
			frappe.set_user("Administrator")

	def test_route_and_default_title(self):
		topic = make_topic("Audio Test Classroom Stories", files=[make_file("01-intro_part.mp3")])
		self.assertEqual(topic.route, "audio/audio-test-classroom-stories")
		self.assertEqual(topic.audio_files[0].title, "01 intro part")

	def test_accepts_mp4(self):
		topic = make_topic("Audio Test Mp4", files=[make_file("talk.mp4")])
		response = self.stream(topic, topic.audio_files[0])
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "video/mp4")
		response.close()

	def test_rejects_non_audio_file(self):
		with self.assertRaises(frappe.ValidationError):
			make_topic("Audio Test Bad File", files=[make_file("notes.txt", content=b"plain text")])

	def test_public_file_is_copied_not_moved(self):
		public = make_file("public-one.mp3", is_private=0)
		topic = make_topic("Audio Test Private", files=[public])
		self.assertTrue(topic.audio_files[0].audio_file.startswith("/private/files/"))
		# The original stays public, so links to it elsewhere keep working.
		self.assertEqual(frappe.db.get_value("File", public.name, ["is_private", "file_url"]), (0, public.file_url))

	def test_same_file_in_two_rows(self):
		public = make_file("twice-public.mp3", is_private=0)
		topic = make_topic("Audio Test Twice Public", files=[public, public])
		self.assertEqual(topic.audio_files[0].audio_file, topic.audio_files[1].audio_file)

		private = make_file("twice-private.mp3")
		make_topic("Audio Test Twice Private", files=[private, private])

	def test_private_file_of_another_document_is_refused(self):
		other = make_file("hr-recording.mp3")
		frappe.db.set_value("File", other.name, {"attached_to_doctype": "ToDo", "attached_to_name": "x"})
		with self.assertRaises(frappe.ValidationError):
			make_topic("Audio Test Other Doc", files=[other])

	def test_private_file_uploaded_by_someone_else_is_refused(self):
		theirs = make_file("someone-else.mp3")
		frappe.db.set_value("File", theirs.name, "owner", "Guest")
		with self.assertRaises(frappe.ValidationError):
			make_topic("Audio Test Not Mine", files=[theirs])

	def test_own_upload_is_attached_to_the_topic(self):
		mine = make_file("mine.mp3")
		topic = make_topic("Audio Test Mine", files=[mine])
		self.assertEqual(
			frappe.db.get_value("File", mine.name, ["attached_to_doctype", "attached_to_name"]),
			("Audio Topic", topic.name),
		)

	def test_file_of_another_readable_topic_is_allowed(self):
		first = make_topic("Audio Test Shared One", files=[make_file("shared.mp3")])
		second = make_topic("Audio Test Shared Two", files=[])
		second.append("audio_files", {"audio_file": first.audio_files[0].audio_file})
		second.save()

	def test_guest_can_play_published_topic(self):
		topic = make_topic("Audio Test Play", files=[make_file("play.mp3")])
		response = self.stream(topic, topic.audio_files[0])
		self.assertEqual(response.status_code, 200)
		self.assertNotIn("attachment", response.headers.get("Content-Disposition", ""))
		self.assertEqual(response.headers.get("Accept-Ranges"), "bytes")
		response.close()

	def test_range_request_for_seeking(self):
		topic = make_topic("Audio Test Range", files=[make_file("range.mp3")])
		self.set_request({"Range": "bytes=0-99"})
		response = self.stream(topic, topic.audio_files[0])
		self.assertEqual(response.status_code, 206)
		self.assertEqual(response.headers.get("Content-Length"), "100")
		response.close()

	def test_guest_blocked_from_unpublished_topic(self):
		topic = make_topic("Audio Test Draft", published=0, files=[make_file("draft.mp3")])
		with self.assertRaises(frappe.DoesNotExistError):
			self.stream(topic, topic.audio_files[0])
		# Staff with read access can preview it.
		response = self.stream(topic, topic.audio_files[0], user="Administrator")
		self.assertEqual(response.status_code, 200)
		response.close()

	def test_download_follows_topic_setting(self):
		blocked = make_topic("Audio Test No Download", files=[make_file("nodl.mp3")])
		with self.assertRaises(frappe.PermissionError):
			self.stream(blocked, blocked.audio_files[0], download=1)

		allowed = make_topic("Audio Test Download", allow_download=1, files=[make_file("dl.mp3")])
		response = self.stream(allowed, allowed.audio_files[0], download=1)
		self.assertIn("attachment", response.headers.get("Content-Disposition", ""))
		response.close()

	def test_item_must_belong_to_topic(self):
		one = make_topic("Audio Test One", files=[make_file("one.mp3")])
		two = make_topic("Audio Test Two", published=0, files=[make_file("two.mp3")])
		# Asking for topic two's (unpublished) audio through topic one fails.
		with self.assertRaises(frappe.DoesNotExistError):
			self.stream(one, two.audio_files[0])

	def test_page_hides_download_when_not_allowed(self):
		topic = make_topic("Audio Test Page", files=[make_file("page.mp3")])
		frappe.set_user("Guest")
		html = self.render(topic.route)
		self.assertIn("Audio Test Page", html)
		self.assertIn("btn-copy-link", html)
		self.assertIn("audio-track-duration", html)
		self.assertIn("nodownload", html)
		self.assertNotIn("download=1", html)

		topic.allow_download = 1
		frappe.set_user("Administrator")
		topic.save()
		frappe.set_user("Guest")
		html = self.render(topic.route)
		self.assertIn("download=1", html)

	def render(self, route):
		from frappe.website.serve import get_response_without_exception_handling
		from frappe.website.utils import clear_cache

		# Guest pages are cached in redis, which outlives the test rollback.
		clear_cache(route)
		response = get_response_without_exception_handling(route)
		self.assertEqual(response.status_code, 200)
		return response.get_data(as_text=True)

	def set_formats(self, **ticks):
		settings = frappe.get_single("Audio Settings")
		for ext in SUPPORTED_EXTENSIONS:
			settings.set(f"allow_{ext}", ticks.get(ext, 1))
		settings.save()

	def test_settings_control_new_uploads_only(self):
		self.set_formats(mp4=0)
		try:
			self.assertNotIn("mp4", get_allowed_formats())
			with self.assertRaises(frappe.ValidationError):
				make_topic("Audio Test Mp4 Off", files=[make_file("off.mp4")])
			make_topic("Audio Test Mp3 Still On", files=[make_file("on.mp3")])
		finally:
			self.set_formats()

	def test_existing_files_keep_saving_after_format_unticked(self):
		topic = make_topic("Audio Test Keep Mp4", files=[make_file("keep.mp4")])
		self.set_formats(mp4=0)
		try:
			topic.reload()
			topic.description = "edited later"
			topic.save()  # the old mp4 row doesn't block the save
		finally:
			self.set_formats()

	def test_settings_need_one_format(self):
		with self.assertRaises(frappe.ValidationError):
			self.set_formats(**{ext: 0 for ext in SUPPORTED_EXTENSIONS})

	def test_allowed_formats_need_topic_permission(self):
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				get_allowed_formats()
		finally:
			frappe.set_user("Administrator")

	def test_duration_kept_only_when_well_formed(self):
		files = [make_file("d1.mp3"), make_file("d2.mp3"), make_file("d3.mp3")]
		topic = frappe.get_doc(
			{
				"doctype": "Audio Topic",
				"title": "Audio Test Duration",
				"published": 1,
				"audio_files": [
					{"audio_file": files[0].file_url, "duration": "3:42"},
					{"audio_file": files[1].file_url, "duration": "1:05:10"},
					{"audio_file": files[2].file_url, "duration": "<b>3 min</b>"},
				],
			}
		).insert()
		self.assertEqual([r.duration for r in topic.audio_files], ["3:42", "1:05:10", ""])
		frappe.set_user("Guest")
		html = self.render(topic.route)
		self.assertIn(">3:42</span>", html)
		self.assertNotIn("3 min", html)
