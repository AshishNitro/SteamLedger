from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.schemas import ReviewIn
from app.db.models import AnalysisRun, DeviationRow, Review, User

# Deviations to investigate first, then items to watch. Largest excess steam first in both.
RANKING = (DeviationRow.level == "watch", DeviationRow.excess_steam_t.desc(), DeviationRow.index)


def ranked_deviations(db: Session, run: AnalysisRun) -> list[DeviationRow]:
    return list(
        db.scalars(
            select(DeviationRow)
            .where(DeviationRow.run_id == run.id)
            .order_by(*RANKING)
            .options(selectinload(DeviationRow.reviews).joinedload(Review.reviewed_by))
        )
    )


def ranked_ids(db: Session, run: AnalysisRun) -> list[UUID]:
    return list(db.scalars(select(DeviationRow.id).where(DeviationRow.run_id == run.id).order_by(*RANKING)))


def save_review(db: Session, deviation: DeviationRow, user: User, body: ReviewIn) -> None:
    """Add a conclusion. Earlier conclusions stay in the database as history."""
    db.add(Review(deviation_id=deviation.id, reviewed_by_id=user.id, **body.model_dump()))
    db.commit()
    db.refresh(deviation, ["reviews"])
