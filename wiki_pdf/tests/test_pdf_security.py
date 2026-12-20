import base64
import io
import os

import frappe

from wiki_pdf import pdf

try:
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # Frappe 15
	from frappe.tests.utils import FrappeTestCase as TestCase

PNG = base64.b64decode(
	"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def pdf_streams(out):
	"""All decompressed stream data in a PDF (attachments are compressed, so
	a plain byte search would miss them)."""
	from pypdf import PdfReader
	from pypdf.generic import StreamObject

	reader = PdfReader(io.BytesIO(out))
	data = []
	for num in range(1, int(reader.trailer["/Size"])):
		try:
			obj = reader.get_object(num)
		except Exception:
			continue
		if isinstance(obj, StreamObject):
			data.append(obj.get_data())
	return b"\n".join(data)


def make_image(is_private):
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"pdf-security-{frappe.generate_hash(length=8)}.png",
			"content": PNG,
			"is_private": is_private,
		}
	).insert(ignore_permissions=True)
	return file


class TestPdfUrlFetcher(TestCase):
	def assertBlocked(self, url):
		with self.assertRaises(ValueError, msg=url):
			pdf._allowed_pdf_url(url)
		with self.assertRaises(ValueError, msg=url):
			self.fetch(url)

	@staticmethod
	def fetch(url):
		fetcher = pdf._pdf_url_fetcher()
		return fetcher.fetch(url) if hasattr(fetcher, "fetch") else fetcher(url)

	def test_blocks_server_files(self):
		site = os.path.realpath(frappe.get_site_path())
		self.assertBlocked(f"file://{site}/site_config.json")
		self.assertBlocked(f"file://{site}/../common_site_config.json")
		self.assertBlocked(f"file://{site}/public/files/../../site_config.json")
		self.assertBlocked("file:///etc/passwd")

	def test_blocks_private_files(self):
		private = make_image(is_private=1)
		self.assertBlocked(f"file://{os.path.realpath(private.get_full_path())}")

	def test_blocks_internal_and_other_web_addresses(self):
		for url in (
			"http://127.0.0.1:8000/api/method/frappe.auth.get_logged_user",
			"http://169.254.169.254/latest/meta-data/",
			"http://localhost/private/files/x.png",
			"https://example.com/a.png",
			"http://fonts.googleapis.com/css2?family=Inter",  # fonts over https only
			"ftp://example.com/a.png",
		):
			self.assertBlocked(url)

	def test_allows_public_files_and_data(self):
		public = make_image(is_private=0)
		result = self.fetch(f"file://{os.path.realpath(public.get_full_path())}")
		self.assertEqual(self._body(result), PNG)
		result = self.fetch("data:image/png;base64," + base64.b64encode(PNG).decode())
		self.assertEqual(self._body(result), PNG)

	@staticmethod
	def _body(result):
		# dict (older WeasyPrint) or URLFetcherResponse (69+)
		if isinstance(result, dict):
			return result.get("string") or result["file_obj"].read()
		return result.read()

	def test_rendered_pdf_never_embeds_server_files(self):
		site = os.path.realpath(frappe.get_site_path())
		marker = "PDF-SECURITY-MARKER-" + frappe.generate_hash(length=8)
		secret = os.path.join(site, "pdf_security_test_secret.txt")
		with open(secret, "w") as f:
			f.write(marker)
		try:
			html = pdf._wrap(
				f'<p>Hello</p><img src="file://{site}/site_config.json">'
				f'<img src="pdf_security_test_secret.txt">'
				f'<a rel="attachment" href="file://{secret}">x</a>'
				'<a rel="attachment" href="site_config.json">y</a>'
				f'<link rel="stylesheet" href="file://{secret}">'
			)
			out = pdf._render_pdf(html)
		finally:
			os.remove(secret)
		self.assertTrue(out.startswith(b"%PDF"))
		content = out + pdf_streams(out)
		# assertFalse, not assertNotIn: a failure must not print the file's
		# contents (site_config.json holds secrets) into the test log.
		self.assertFalse(marker.encode() in content, "a server file was embedded in the PDF")
		self.assertFalse(b"db_name" in content, "site_config.json was embedded in the PDF")


class TestInlineImages(TestCase):
	def test_private_image_left_out(self):
		private = make_image(is_private=1)
		html = pdf._inline_images(f'<p>a</p><img src="{private.file_url}"><p>b</p>')
		self.assertNotIn("<img", html)
		self.assertIn("<p>b</p>", html)

	def test_private_image_by_full_url_left_out(self):
		private = make_image(is_private=1)
		html = pdf._inline_images(f'<img src="{frappe.utils.get_url()}{private.file_url}">')
		self.assertNotIn("<img", html)

	def test_public_image_inlined(self):
		public = make_image(is_private=0)
		html = pdf._inline_images(f'<img src="{public.file_url}">')
		self.assertIn(f'src="file://{os.path.realpath(public.get_full_path())}"', html)

	def test_relative_path_cannot_leave_public_files(self):
		html = pdf._inline_images('<img src="../site_config.json">')
		self.assertNotIn("file://", html)

	def test_public_image_drawn_in_pdf(self):
		public = make_image(is_private=0)
		out = pdf._render_pdf(pdf._wrap(pdf._inline_images(f'<img src="{public.file_url}">')))
		self.assertIn(b"/Subtype /Image", out)


class TestRenderVersionInFingerprint(TestCase):
	def test_render_version_changes_fingerprint(self):
		from wiki_pdf import tasks

		before = tasks._fingerprint([], {})
		original = pdf.PDF_RENDER_VERSION
		pdf.PDF_RENDER_VERSION = original + 1
		try:
			after = tasks._fingerprint([], {})
		finally:
			pdf.PDF_RENDER_VERSION = original
		self.assertNotEqual(before, after)
		self.assertEqual(before, tasks._fingerprint([], {}))
