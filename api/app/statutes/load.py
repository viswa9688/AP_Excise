"""Load a checked statute folder. Draft files are never read."""

import sys
from pathlib import Path

from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.permissions import ensure_role
from app.database import SessionLocal
from app.errors import APIError
from app.models import StatuteAct, StatuteCorpus, StatuteProvision, User
from app.statutes.parse import read_folder


def load_corpus(db: Session, user: User, folder: Path) -> dict:
    ensure_role(user, "admin")
    acts, warnings = read_folder(folder)
    corpus = StatuteCorpus(loaded_by=user.id, source_dir=str(folder), warnings=warnings)
    db.add(corpus)
    db.flush()
    provision_count = 0
    synonym_count = 0
    for act in acts:
        row = StatuteAct(
            corpus_id=corpus.id,
            slug=act["slug"],
            name=act["name"],
            short_name=act["short_name"],
            source=act["source"],
            as_of=act["as_of"],
            commencement=act["commencement"],
            repeal=act["repeal"],
            notes=act["notes"],
            language=act["language"],
            synonyms=act["synonyms"],
        )
        db.add(row)
        db.flush()
        synonym_count += len(act["synonyms"])
        for provision in act["provisions"]:
            db.add(
                StatuteProvision(
                    act_id=row.id,
                    section=provision["section"],
                    subsection=provision["subsection"],
                    heading=provision["heading"],
                    body=provision["body"],
                    source_file=provision["source_file"],
                    page=provision["page"],
                )
            )
            provision_count += 1
    record(
        db,
        actor_user_id=user.id,
        action="statutes.load",
        entity_type="statute_corpus",
        entity_id=corpus.id,
        detail={
            "corpus_id": str(corpus.id),
            "act_count": len(acts),
            "provision_count": provision_count,
            "synonym_count": synonym_count,
            "warning_count": len(warnings),
        },
    )
    db.commit()
    return {
        "corpus_id": str(corpus.id),
        "act_count": len(acts),
        "provision_count": provision_count,
        "synonym_count": synonym_count,
        "warnings": warnings,
    }


def list_corpora(db: Session, user: User) -> dict:
    ensure_role(user, "admin")
    corpora = db.query(StatuteCorpus).order_by(StatuteCorpus.loaded_at.desc()).all()
    payload = []
    for corpus in corpora:
        acts = db.query(StatuteAct).filter(StatuteAct.corpus_id == corpus.id).all()
        act_rows = []
        for act in acts:
            count = (
                db.query(StatuteProvision)
                .filter(StatuteProvision.act_id == act.id, StatuteProvision.subsection == "")
                .count()
            )
            act_rows.append(
                {
                    "short_name": act.short_name,
                    "name": act.name,
                    "as_of": act.as_of.isoformat(),
                    "commencement": act.commencement.isoformat(),
                    "repeal": None if act.repeal is None else act.repeal.isoformat(),
                    "source": act.source,
                    "provision_count": count,
                    "synonym_count": len(act.synonyms or []),
                }
            )
        payload.append(
            {
                "id": str(corpus.id),
                "loaded_at": corpus.loaded_at,
                "source_dir": corpus.source_dir,
                "warnings": corpus.warnings or [],
                "acts": act_rows,
            }
        )
    return {"corpora": payload}


def main() -> None:
    args = sys.argv[1:]
    folder = None
    actor = None
    index = 0
    while index < len(args):
        if args[index] == "--actor" and index + 1 < len(args):
            actor = args[index + 1]
            index += 2
            continue
        folder = args[index]
        index += 1
    if folder is None or actor is None:
        print("Usage: python -m app.statutes.load statutes/ --actor admin@example.com")
        raise SystemExit(2)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == actor, User.is_active.is_(True)).one_or_none()
        if user is None:
            print("That admin account was not found.")
            raise SystemExit(1)
        try:
            report = load_corpus(db, user, Path(folder))
        except APIError as exc:
            print(exc.message)
            raise SystemExit(1) from exc
    finally:
        db.close()
    print(f"Corpus {report['corpus_id']}")
    print(f"Acts {report['act_count']}. Provisions {report['provision_count']}.")
    print(f"Synonyms {report['synonym_count']}.")
    for warning in report["warnings"]:
        print(f"Warning: {warning}")


if __name__ == "__main__":
    main()
