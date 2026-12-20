// Audio Topic form: upload several audio files at once; each becomes a row.
// Allowed formats come from Audio Settings, fetched each time the dialog opens.
// Durations are measured in the browser (the server has no audio library).
const STREAM_METHOD = "/api/method/wiki_pdf.wiki_pdf.doctype.audio_topic.audio_topic.stream_audio";

function format_duration(seconds) {
	const s = Math.floor(seconds);
	const h = Math.floor(s / 3600);
	const m = Math.floor((s % 3600) / 60);
	const ss = String(s % 60).padStart(2, "0");
	return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

function measure_duration(url) {
	return new Promise((resolve) => {
		const audio = new Audio();
		const done = (value) => {
			clearTimeout(timer);
			audio.removeAttribute("src");
			audio.load();
			resolve(value);
		};
		const timer = setTimeout(() => done(null), 20000);
		audio.preload = "metadata";
		audio.onloadedmetadata = () =>
			done(isFinite(audio.duration) && audio.duration > 0 ? format_duration(audio.duration) : null);
		audio.onerror = () => done(null);
		audio.src = url;
	});
}

// Saved rows load through stream_audio, which supports seeking, so the browser
// reads only the file's metadata. Rows added in this session use the file URL.
function audio_url(frm, row) {
	if (!frm.is_new() && !row.__islocal) {
		return `${STREAM_METHOD}?topic=${encodeURIComponent(frm.doc.name)}&item=${encodeURIComponent(row.name)}`;
	}
	return row.audio_file;
}

async function fill_duration(frm, row, { mark_dirty }) {
	frm._measuring = frm._measuring || new Set();
	if (!row.audio_file || frm._measuring.has(row.name)) return;
	frm._measuring.add(row.name);
	try {
		const value = await measure_duration(audio_url(frm, row));
		if (!value || row.duration === value) return;
		if (mark_dirty) {
			frappe.model.set_value(row.doctype, row.name, "duration", value);
		} else {
			// Older rows: show it now; it is stored with the next save.
			row.duration = value;
			frm.refresh_field("audio_files");
		}
	} finally {
		frm._measuring.delete(row.name);
	}
}

frappe.ui.form.on("Audio Topic", {
	refresh(frm) {
		frm.add_custom_button(__("Upload Audio Files"), async () => {
			const { message: formats } = await frappe.call({
				method: "wiki_pdf.wiki_pdf.doctype.audio_topic.audio_topic.get_allowed_formats",
				type: "GET",
			});
			new frappe.ui.FileUploader({
				// A new topic has no name yet, so its uploads stay unattached.
				doctype: frm.is_new() ? null : frm.doctype,
				docname: frm.is_new() ? null : frm.docname,
				allow_multiple: true,
				make_attachments_public: false,
				allow_toggle_private: false,
				restrictions: { allowed_file_types: (formats || []).map((ext) => "." + ext) },
				on_success(file) {
					const row = frm.add_child("audio_files", {
						audio_file: file.file_url,
						title: (file.file_name || "").replace(/\.[^.]+$/, "").replace(/[-_]+/g, " ").trim(),
					});
					frm.refresh_field("audio_files");
					frm.dirty();
					fill_duration(frm, row, { mark_dirty: true });
					return row;
				},
			});
		});

		(frm.doc.audio_files || [])
			.filter((row) => !row.duration)
			.forEach((row) => fill_duration(frm, row, { mark_dirty: false }));

		if (frappe.model.can_read("Audio Settings")) {
			frm.page.add_menu_item(__("Audio Settings"), () => frappe.set_route("Form", "Audio Settings"));
		}

		// Copy the public page link to share it. The route is set on first publish.
		if (!frm.is_new() && frm.doc.route) {
			frm.add_custom_button(__("Copy Page Link"), () => {
				frappe.utils.copy_to_clipboard(frappe.urllib.get_full_url("/" + frm.doc.route));
				if (!frm.doc.published) {
					frappe.show_alert({
						indicator: "orange",
						message: __("Not published yet: visitors will see Page Not Found until you tick Published and save."),
					}, 8);
				}
			});
		}
	},
});
