# Synthetic fixtures

Every person, employer, address, email address and phone number here is invented.
No real resume or job description is stored. Each resume has a neighbouring
`*.expected.json` with an asserted subset of the harness facts.

- `resumes/resume_simple.pdf` — clean one-page PDF baseline: sections, contact, 4/5 coverage, aligned experience, no findings.
- `resumes/resume_simple.docx` — clean one-page DOCX baseline with the same expected facts.
- `resumes/resume_two_column.pdf` — two-column layout; column-order warning and `columns_suspected`.
- `resumes/resume_sidebar.pdf` — sidebar layout; column order, zero coverage and informational alignment.
- `resumes/resume_text_box.docx` — text inside a drawing; `text_boxes_detected`.
- `resumes/resume_table.docx` — table cells and ruled grid; `tables_detected`.
- `resumes/resume_icon_contact.docx` — contact value preceded only by a glyph; `icon_only_contact`.
- `resumes/resume_header_contact.docx` — contact lives only in a header; `header_footer_content` and `contact_only_in_header_footer`.
- `resumes/invalid_text_named_pdf.pdf` — text named `.pdf`; signature wins over the name (`unsupported_type`).
- `resumes/invalid_pdf_header.pdf` — PDF signature with a broken body (`bad_pdf`).
- `resumes/resume_3page_ambiguous_dates.pdf` — three-page PDF proving spaced-letter headings, numeric/mixed/two-digit dates, missing-heading findings and 4/5 coverage with differing title but aligned experience.
- `resumes/resume_image_only.pdf` — image-only PDF with no selectable text (`no_extractable_text`).
- `resumes/resume_encrypted.pdf` — valid encrypted PDF with an owner password (`encrypted_pdf`).
- `resumes/resume_corrupt.docx` — corrupt ZIP/DOCX signature (`bad_docx`).
- `resumes/resume_11pages.pdf` — eleven pages, one over the limit (`too_many_pages`).
