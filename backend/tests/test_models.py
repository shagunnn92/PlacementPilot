from app.models import EvidenceChunk, EvidenceDocument, JobAnalysis, Requirement, User


def test_initial_models_have_expected_tables_and_vector_size():
    assert {User.__tablename__, EvidenceDocument.__tablename__, EvidenceChunk.__tablename__, JobAnalysis.__tablename__, Requirement.__tablename__} == {
        "users",
        "evidence_documents",
        "evidence_chunks",
        "job_analyses",
        "requirements",
    }
    assert EvidenceChunk.__table__.c.embedding.type.dim == 384
