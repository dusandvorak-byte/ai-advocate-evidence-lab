-- Staging public metadata only. Immutable, attached to exact verified publication.
CREATE TABLE native_document_metadata (
 document_id TEXT PRIMARY KEY REFERENCES publications(id),
 public_sha256 TEXT NOT NULL CHECK(length(public_sha256)=64 AND public_sha256 NOT GLOB '*[^0-9a-f]*'),
 document_type TEXT NOT NULL CHECK(document_type IN ('user_submission','state_record','other')),
 submission_side TEXT NOT NULL CHECK(submission_side IN ('outgoing_from_user_or_alliance','incoming_from_state_or_public_institution','unclassified')),
 institution_id TEXT NOT NULL CHECK(length(institution_id)>0),
 reference TEXT NOT NULL,
 archive_number INTEGER UNIQUE CHECK(archive_number IS NULL OR archive_number>165),
 CHECK(archive_number IS NULL OR submission_side='outgoing_from_user_or_alliance')
);
CREATE TABLE native_filing_recipients (
 document_id TEXT NOT NULL REFERENCES native_document_metadata(document_id),
 recipient_id TEXT NOT NULL,
 recipient_order INTEGER NOT NULL CHECK(recipient_order>=0),
 recipient_cs TEXT NOT NULL CHECK(length(trim(recipient_cs))>0),
 recipient_en TEXT NOT NULL CHECK(length(trim(recipient_en))>0),
 role TEXT NOT NULL CHECK(role IN ('primary','copy')),
 reference TEXT NOT NULL,
 PRIMARY KEY(document_id,recipient_id),
 UNIQUE(document_id,recipient_order)
);
CREATE TRIGGER native_metadata_identity BEFORE INSERT ON native_document_metadata
WHEN NOT EXISTS(SELECT 1 FROM publications WHERE id=NEW.document_id AND sha256=NEW.public_sha256)
BEGIN SELECT RAISE(ABORT,'exact published identity required'); END;
CREATE TRIGGER native_recipient_identity BEFORE INSERT ON native_filing_recipients
WHEN NOT EXISTS(SELECT 1 FROM native_document_metadata WHERE document_id=NEW.document_id AND archive_number IS NOT NULL)
BEGIN SELECT RAISE(ABORT,'outgoing filing metadata required'); END;
CREATE TRIGGER native_metadata_immutable BEFORE UPDATE ON native_document_metadata BEGIN SELECT RAISE(ABORT,'append-only metadata'); END;
CREATE TRIGGER native_metadata_no_delete BEFORE DELETE ON native_document_metadata BEGIN SELECT RAISE(ABORT,'retain metadata'); END;
CREATE TRIGGER native_recipient_immutable BEFORE UPDATE ON native_filing_recipients BEGIN SELECT RAISE(ABORT,'append-only recipient'); END;
CREATE TRIGGER native_recipient_no_delete BEFORE DELETE ON native_filing_recipients BEGIN SELECT RAISE(ABORT,'retain recipient'); END;
