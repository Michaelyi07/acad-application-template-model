# VERIFICATION — acad-application-template-model

All commands below were actually executed against PostgreSQL 16.9 (127.0.0.1:5433, database acad_application_test); outputs are raw captures, local paths masked with <repo>.

## Environment

- OS: Windows x64, Python 3.13.12
- Packages: sqlalchemy 2.1.8 / alembic 1.20.1 / psycopg 3.3.9 / pytest 9.1.1
- Captured: 2026-11-28 11:22:05 (UTC+8)

## 1. AC-3: upgrade / zero-drift / downgrade round trip

$ alembic downgrade base
(exit code 0)

$ alembic upgrade head
(exit code 0)

$ alembic check
No new upgrade operations detected.
(exit code 0)

## 2. Schema evidence (psql, after upgrade head)

$ psql -c "\d acad_bootcamp_application" (excerpt)
      "uq_acad_app_contact_session_active" UNIQUE, btree (session_id, applicant_contact_id) WHERE status::text <> 'withdrawn'::text AND applicant_contact_id IS NOT NULL
      "ck_acad_app_attachments_max" CHECK (jsonb_array_length(attachment_file_ids) <= 5)
      "ck_acad_app_completeness" CHECK (completeness >= 0 AND completeness <= 100)
      "ck_acad_app_decision_note_len" CHECK (char_length(decision_note) <= 300 OR decision_note IS NULL)
      "ck_acad_app_status" CHECK (status::text = ANY (ARRAY['draft'::character varying, 'submitted'::character varying, 'screening'::character varying, 'interview'::character varying, 'accepted'::character varying, 'rejected'::character varying, 'withdrawn'::character varying]::text[]))
      "fk_acad_bootcamp_application_template_id_acad_applicati_d2e4" FOREIGN KEY (template_id) REFERENCES acad_application_template(id) ON DELETE RESTRICT

$ psql trigger check
   trg_acad_app_template_immutable
  

## 3. AC-1/AC-2 + constraints: pytest (last — its teardown downgrades)

$ python -m pytest -v
tests/test_constraints.py::test_attachment_file_ids_max_five PASSED      [  6%]
tests/test_constraints.py::test_completeness_must_be_0_to_100 PASSED     [ 12%]
tests/test_constraints.py::test_status_must_be_one_of_seven_values PASSED [ 18%]
tests/test_constraints.py::test_decision_note_max_300_chars PASSED       [ 25%]
tests/test_constraints.py::test_application_requires_existing_template PASSED [ 31%]
tests/test_constraints.py::test_database_url_is_postgres PASSED          [ 37%]
tests/test_partial_unique.py::test_second_active_application_for_same_contact_session_fails PASSED [ 43%]
tests/test_partial_unique.py::test_withdrawn_frees_the_slot PASSED       [ 50%]
tests/test_partial_unique.py::test_different_sessions_are_independent PASSED [ 56%]
tests/test_partial_unique.py::test_different_contacts_same_session_ok PASSED [ 62%]
tests/test_partial_unique.py::test_null_contact_non_member_applications_not_blocked PASSED [ 68%]
tests/test_template_immutable.py::test_revise_published_creates_version_plus_one PASSED [ 75%]
tests/test_template_immutable.py::test_old_application_still_points_to_old_version PASSED [ 81%]
tests/test_template_immutable.py::test_db_trigger_blocks_update_on_published_row PASSED [ 87%]
tests/test_template_immutable.py::test_published_row_can_be_soft_deleted PASSED [ 93%]
tests/test_template_immutable.py::test_draft_row_still_editable PASSED   [100%]
============================= 16 passed in 8.58s ==============================
