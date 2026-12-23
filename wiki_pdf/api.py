import frappe
from frappe.rate_limiter import rate_limit

from wiki_pdf.tasks import get_pdf_state


# Public: the Download PDF button is shown to guests on the published wiki.
# The button polls every 10s; the limit leaves room for many readers behind
# one shared IP while stopping scripted floods. `lang` is allowlisted by
# resolve_lang() inside get_pdf_state().
@frappe.whitelist(allow_guest=True)
@rate_limit(limit=300, seconds=60)
def get_pdf(lang: str = "en"):
    """Used by the Download PDF button. Returns the language's PDF status and,
    if one exists, the URL of the latest published PDF. Queues an update when
    the PDF is older than the current wiki content (deduplicated, safe to poll).

    status: "Up to Date" | "Queued" | "Updating" | "Failed"
    """
    return get_pdf_state(lang)


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=300, seconds=60)
def get_build_progress(lang: str = "en"):
    """Read-only progress of a running build (for the Wiki PDF Build form):
    {done, total, to_translate, translated, phase, eta_seconds}, or None."""
    from wiki_pdf.tasks import get_build_progress as _progress, resolve_lang

    return _progress(resolve_lang(lang))
