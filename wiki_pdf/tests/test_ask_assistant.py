import unittest

import frappe

from wiki_pdf.wiki_pdf.doctype.wiki_style_settings import wiki_style_settings as wss

try:
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # Frappe 15
	from frappe.tests.utils import FrappeTestCase as TestCase

HAS_FLOW = bool(frappe.db.exists("DocType", "Flow Agent"))
AGENT = "Wiki Ask Test Agent"


def make_agent(**values):
	"""A Public, tool-less Flow Agent, as the Ask button needs. Frappe 16 only."""
	if not frappe.db.exists("Flow Provider", "openrouter"):
		frappe.get_doc(
			{"doctype": "Flow Provider", "provider": "openrouter", "enabled": 0}
		).insert()
	if not frappe.db.exists("Flow Model", "Wiki Ask Test Model"):
		frappe.get_doc(
			{
				"doctype": "Flow Model",
				"title": "Wiki Ask Test Model",
				"model_id": "openrouter/deepseek/deepseek-chat",
				"provider": "openrouter",
			}
		).insert()
	doc = {
		"doctype": "Flow Agent",
		"title": AGENT,
		"enabled": 1,
		"public": 1,
		"model": "Wiki Ask Test Model",
		"instructions": "Answer only from the knowledge base.",
	}
	doc.update(values)
	return frappe.get_doc(doc).insert()


def head_html():
	return wss.build_head_html(frappe.get_single("Wiki Style Settings"))


class TestAskAssistant(TestCase):
	def setUp(self):
		# Flow commits when an agent is saved, so the per-test rollback can't undo it
		if HAS_FLOW:
			for child in ("Flow Agent Tool", "Flow Agent Sub Agent", "Flow Agent Knowledge Base"):
				frappe.db.delete(child, {"parent": AGENT})
			frappe.db.delete("Flow Agent", {"name": AGENT})

	def test_needs_an_agent(self):
		self.assertIn("Set the Flow Agent", wss.ask_agent_problem(""))

	@unittest.skipIf(HAS_FLOW, "Frappe 16 has Flow")
	def test_without_flow_the_button_is_refused(self):
		self.assertIn("Frappe 16", wss.ask_agent_problem(AGENT))
		s = frappe.get_single("Wiki Style Settings")
		s.enable_ask, s.ask_agent = 1, AGENT
		self.assertRaises(frappe.ValidationError, s.save)

	@unittest.skipUnless(HAS_FLOW, "needs Flow (Frappe 16)")
	def test_public_agent_without_tools_is_accepted(self):
		make_agent()
		self.assertIsNone(wss.ask_agent_problem(AGENT))
		self.assertIn("doesn't exist", wss.ask_agent_problem("No Such Agent"))

	@unittest.skipUnless(HAS_FLOW, "needs Flow (Frappe 16)")
	def test_private_or_disabled_agent_is_refused(self):
		make_agent()
		frappe.db.set_value("Flow Agent", AGENT, "public", 0)
		self.assertIn("Public", wss.ask_agent_problem(AGENT))
		frappe.db.set_value("Flow Agent", AGENT, {"public": 1, "enabled": 0})
		self.assertIn("disabled", wss.ask_agent_problem(AGENT))

	@unittest.skipUnless(HAS_FLOW, "needs Flow (Frappe 16)")
	def test_agent_with_other_tools_is_refused(self):
		make_agent()
		other = frappe.db.get_value(
			"Flow Tool", {"name": ("!=", wss.KNOWLEDGE_SEARCH_TOOL)}
		)
		if not other:
			self.skipTest("no Flow Tool on this site")
		frappe.get_doc(
			{
				"doctype": "Flow Agent Tool",
				"parent": AGENT,
				"parenttype": "Flow Agent",
				"parentfield": "tools",
				"tool": other,
			}
		).db_insert()
		self.assertIn("tools", wss.ask_agent_problem(AGENT))

	@unittest.skipUnless(HAS_FLOW, "needs Flow (Frappe 16)")
	def test_knowledge_search_tool_is_allowed(self):
		if not frappe.db.exists("Flow Tool", wss.KNOWLEDGE_SEARCH_TOOL):
			self.skipTest("Flow's knowledge search tool is missing")
		make_agent()
		frappe.get_doc(
			{
				"doctype": "Flow Agent Tool",
				"parent": AGENT,
				"parenttype": "Flow Agent",
				"parentfield": "tools",
				"tool": wss.KNOWLEDGE_SEARCH_TOOL,
			}
		).db_insert()
		self.assertIsNone(wss.ask_agent_problem(AGENT))

	@unittest.skipUnless(HAS_FLOW, "needs Flow (Frappe 16)")
	def test_page_marker_follows_the_agent(self):
		make_agent()
		s = frappe.get_single("Wiki Style Settings")
		s.enable_ask, s.ask_agent = 1, AGENT
		s.save()
		self.assertIn(f'<meta name="wiki-ask-agent" content="{AGENT}">', head_html())
		# made private after saving: the button goes away
		frappe.db.set_value("Flow Agent", AGENT, "public", 0)
		self.assertNotIn("wiki-ask-agent", head_html())
		s.reload()
		s.enable_ask = 0
		s.save()
		self.assertNotIn("wiki-ask-agent", head_html())

	@unittest.skipUnless(HAS_FLOW, "needs Flow (Frappe 16)")
	def test_settings_refuse_an_unfit_agent(self):
		make_agent(public=0)
		s = frappe.get_single("Wiki Style Settings")
		s.enable_ask, s.ask_agent = 1, AGENT
		self.assertRaises(frappe.ValidationError, s.save)
