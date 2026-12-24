// Keep issue dates distinct from documented covering-letter dates.
export const validRecordDate=value=>typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&Number.isFinite(Date.parse(value+'T00:00:00Z'))&&new Date(value+'T00:00:00Z').toISOString().slice(0,10)===value;
export const hasAttachmentContext=d=>d.document_type==='state_record_attachment'&&d.submission_side==='incoming_from_state_or_public_institution'&&validRecordDate(d.timeline_date)&&typeof d.timeline_date_basis==='string'&&d.timeline_date_basis.trim().length>0;
export const validDocumentIssueDate=d=>validRecordDate(d.issue_date)||(d.issue_date===null&&hasAttachmentContext(d));
export const attachmentEvidenceDate=d=>hasAttachmentContext(d)?d.timeline_date:(validRecordDate(d.issue_date)?d.issue_date:null);
