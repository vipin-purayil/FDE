from collections.abc import Sequence
from datetime import date

from sqlmodel import Session, func, select

from app.models.hr import Holiday, Policy


class HRRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_policies(
        self,
        country_code: str,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Policy], int]:
        statement = (
            select(Policy)
            .where((Policy.country_code.is_(None)) | (Policy.country_code == country_code))
            .where(
                (Policy.effective_from <= date.today())
                & ((Policy.effective_to.is_(None)) | (Policy.effective_to >= date.today()))
            )
            .order_by(Policy.country_code.desc(), Policy.code)
            .offset(offset)
            .limit(limit)
        )
        items = self.session.exec(statement).all()
        count_statement = (
            select(func.count())
            .select_from(Policy)
            .where((Policy.country_code.is_(None)) | (Policy.country_code == country_code))
            .where(
                (Policy.effective_from <= date.today())
                & ((Policy.effective_to.is_(None)) | (Policy.effective_to >= date.today()))
            )
        )
        total = int(self.session.exec(count_statement).one())
        return items, total

    def list_holidays(
        self,
        country_code: str,
        limit: int,
        offset: int,
        year: int | None,
    ) -> tuple[Sequence[Holiday], int]:
        statement = select(Holiday).where(Holiday.country_code == country_code)
        if year is not None:
            statement = statement.where(
                (Holiday.holiday_date >= date(year, 1, 1))
                & (Holiday.holiday_date <= date(year, 12, 31))
            )
        statement = statement.order_by(Holiday.holiday_date).offset(offset).limit(limit)
        items = self.session.exec(statement).all()
        count_statement = (
            select(func.count()).select_from(Holiday).where(Holiday.country_code == country_code)
        )
        if year is not None:
            count_statement = count_statement.where(
                (Holiday.holiday_date >= date(year, 1, 1))
                & (Holiday.holiday_date <= date(year, 12, 31))
            )
        total = int(self.session.exec(count_statement).one())
        return items, total
